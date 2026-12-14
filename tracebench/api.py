"""Local, single-user FastAPI service."""

from functools import lru_cache
from typing import Literal

from fastapi import FastAPI, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .agent_api import routes
from .answer import LOCAL_MODEL, ask
from .device import replay
from .embeddings import load_encoder
from .evaluate import measure
from .library import MAX_BYTES, Library, split_document
from .search import ROOT, Index


class Query(BaseModel):
    question: str = Field(min_length=1, max_length=320)
    doc: str = "device"
    mode: Literal["auto", "bm25", "bge", "hybrid"] = "auto"
    generate: bool = False


class Log(BaseModel):
    text: str = Field(min_length=1, max_length=26000)


def create_app(library=None, encoder=None):
    app = FastAPI(title="TraceBench", version="2.0.0", docs_url=None, redoc_url=None)
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver", "[::1]"]
    )
    library = library or Library()

    @lru_cache(maxsize=4)
    def get_index(key):
        return Index(library.get(key), encoder)

    app.include_router(routes(library, lambda: get_index("device")))

    @app.middleware("http")
    async def same_origin(request: Request, call_next):
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            return JSONResponse({"detail": "仅允许同源请求"}, status_code=403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(ValueError)
    async def bad_input(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @app.get("/api/info")
    def info():
        return {
            "bge": encoder is not None,
            "generator": LOCAL_MODEL or None,
            "documents": library.list(),
            "serial": (ROOT / "samples/serial.txt").read_text("utf-8"),
        }

    @app.post("/api/ask")
    def query(data: Query):
        return ask(
            get_index(data.doc), data.question, data.mode, data.doc == "device", data.generate
        )

    @app.post("/api/replay")
    def run(data: Log):
        return replay(data.text)

    @app.get("/api/evaluate")
    def evaluate(split: Literal["dev", "test", "all"] = "all"):
        return measure(get_index("device"), split)

    @app.get("/api/notes/{key}")
    def notes(key: str):
        return library.get(key)

    @app.post("/api/upload")
    def upload(file: UploadFile):
        name, chunks = split_document(file.filename or "", file.file.read(MAX_BYTES + 1))
        return {"id": library.add(name, chunks)}

    @app.delete("/api/notes/{key}")
    def remove(key: str):
        library.remove(key)
        get_index.cache_clear()
        return {"ok": True}

    @app.get("/")
    def home():
        return FileResponse(ROOT / "static/index.html")

    app.mount("/static", StaticFiles(directory=ROOT / "static"))
    return app


def start():
    return create_app(encoder=load_encoder())

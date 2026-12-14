import json
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from .agent import Agent
from .cases import CaseStore
from .planner import LocalModel
from .search import ROOT


class Message(BaseModel):
    question: str = Field(min_length=1, max_length=320)
    use_model: bool = True


class Confirmation(BaseModel):
    decision: Literal["submit", "cancel"]


class Update(BaseModel):
    state: Literal["open", "resolved"]


def routes(library, index):
    store = CaseStore(library)
    model = LocalModel.configured()
    agent = Agent(store, index, model)
    router = APIRouter(prefix="/api/agent")

    @router.get("/report")
    def report():
        return json.loads((ROOT / "reports/agent.json").read_text("utf-8"))

    @router.get("/info")
    def config():
        return {"model": model.name if model else None, "incidents": store.incidents()}

    @router.post("/chats")
    def new_chat():
        return {"id": store.start()}

    @router.get("/chats/{sid}")
    def history(sid: str):
        return store.history(sid)

    @router.post("/chats/{sid}/ask")
    def ask(sid: str, msg: Message):
        return agent.respond(sid, msg.question, msg.use_model)

    @router.post("/chats/{sid}/drafts/{did}")
    def confirm(sid: str, did: str, body: Confirmation):
        return {"id": store.confirm(sid, did, body.decision)}

    @router.patch("/chats/{sid}/tickets/{tid}")
    def update(sid: str, tid: str, body: Update):
        store.change(sid, tid, body.state)
        return {"ok": True}

    return router

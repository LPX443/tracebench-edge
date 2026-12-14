"""Single-user storage. Keep extracted passages, never the uploaded binary."""

import os
import re
import sqlite3
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from .search import NOTES, ROOT

HOME = Path(os.getenv("TRACE_HOME", str(ROOT / ".local")))
MAX_BYTES = 3 * 1024 * 1024
MAX_CHARS = 36_000


def split_document(name: str, content: bytes):
    """Split page by page. Overlap helps when an answer crosses a hard wrap."""
    name = name.replace("\\", "/").rsplit("/", 1)[-1].strip()[:100]
    if not name or not 0 < len(content) <= MAX_BYTES:
        raise ValueError("文件为空或大于 3 MB")
    kind = Path(name).suffix.lower()
    if kind == ".pdf":
        from pypdf import PdfReader

        try:
            pdf = PdfReader(BytesIO(content))
            if pdf.is_encrypted or len(pdf.pages) > 40:
                raise ValueError
            pages = []
            for page in pdf.pages:
                pages.append(page.extract_text() or "")
                if sum(map(len, pages)) > MAX_CHARS:
                    break
        except Exception as exc:
            raise ValueError("请使用未加密、40 页以内的文本型 PDF") from exc
    elif kind in (".md", ".txt"):
        try:
            pages = [content.decode("utf-8-sig")]
        except UnicodeDecodeError as exc:
            raise ValueError("请把文本另存为 UTF-8 格式") from exc
    else:
        raise ValueError("仅支持 TXT、Markdown 和文本型 PDF")
    if sum(map(len, pages)) > MAX_CHARS:
        raise ValueError("单份文档最多 36,000 个字符")
    chunks = []
    for i, raw in enumerate(pages, 1):
        text = re.sub(r"\s+", " ", raw.replace("\0", " ")).strip()
        start = 0
        while start < len(text):
            end = start + 340
            if end < len(text):
                boundary = max(text.rfind(c, start + 180, end) for c in "。！？.!?")
                if boundary >= 0:
                    end = boundary + 1
            chunks.append(
                {
                    "id": f"P{len(chunks) + 1}",
                    "section": f"第 {i} 页"
                    if kind == ".pdf"
                    else f"字符 {start + 1}–{min(end, len(text))}",
                    "title": name,
                    "text": text[start:end],
                }
            )
            if end >= len(text):
                break
            start = end - 36
    if not chunks:
        raise ValueError("没有提取到可检索文字，请先对扫描件进行 OCR")
    return name, chunks


class Library:
    def __init__(self, home=HOME):
        home.mkdir(parents=True, exist_ok=True)
        self.path = home / "library.sqlite3"
        with self.connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, n INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS passages (
                doc TEXT REFERENCES documents(id) ON DELETE CASCADE,
                pos INTEGER, section TEXT, content TEXT, PRIMARY KEY(doc,pos)
            );
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path)
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def add(self, name, chunks):
        key = uuid4().hex
        with self.connect() as db:
            db.execute("INSERT INTO documents VALUES (?,?,?)", (key, name, len(chunks)))
            db.executemany(
                "INSERT INTO passages VALUES (?,?,?,?)",
                ((key, i, c["section"], c["text"]) for i, c in enumerate(chunks, 1)),
            )
        return key

    def list(self):
        with self.connect() as db:
            rows = db.execute("SELECT id,name,n FROM documents ORDER BY rowid DESC").fetchall()
        return [{"id": "device", "name": "环境监测设备手册", "n": len(NOTES)}] + [
            {"id": key, "name": name, "n": n} for key, name, n in rows
        ]

    def get(self, key):
        if key == "device":
            return NOTES
        with self.connect() as db:
            rows = db.execute(
                """SELECT pos,section,name,content FROM passages
                              JOIN documents ON id=doc WHERE doc=? ORDER BY pos""",
                (key,),
            ).fetchall()
        if not rows:
            raise ValueError("找不到所选文档")
        return [{"id": f"P{i}", "section": s, "title": t, "text": c} for i, s, t, c in rows]

    def remove(self, key):
        with self.connect() as db:
            if not db.execute("DELETE FROM documents WHERE id=?", (key,)).rowcount:
                raise ValueError("无法移除该文档")

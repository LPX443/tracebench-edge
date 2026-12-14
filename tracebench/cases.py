"""Keep conversations and confirmation-gated work orders in SQLite."""

import json
from datetime import UTC, datetime
from uuid import uuid4

from .search import ROOT


def now():
    return datetime.now(UTC).isoformat(timespec="seconds")


def dump(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


class CaseStore:
    def __init__(self, library):
        self.connect = library.connect
        incidents = json.loads((ROOT / "data/incidents.json").read_text("utf-8"))
        with self.connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS incidents(
                id TEXT PRIMARY KEY, device TEXT, title TEXT, commands TEXT
            );
            CREATE TABLE IF NOT EXISTS chats(
                sid TEXT PRIMARY KEY, version INTEGER NOT NULL, context TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS turns(
                sid TEXT, step INTEGER, data TEXT NOT NULL,
                PRIMARY KEY(sid,step), FOREIGN KEY(sid) REFERENCES chats(sid)
            );
            CREATE TABLE IF NOT EXISTS drafts(
                id TEXT PRIMARY KEY, sid TEXT, body TEXT, state TEXT, created TEXT,
                FOREIGN KEY(sid) REFERENCES chats(sid)
            );
            CREATE TABLE IF NOT EXISTS tickets(
                id TEXT PRIMARY KEY, draft TEXT UNIQUE REFERENCES drafts(id),
                sid TEXT NOT NULL, state TEXT, created TEXT, updated TEXT
            );
            """)
            db.executemany(
                "INSERT OR IGNORE INTO incidents VALUES(?,?,?,?)",
                [
                    (x["id"], x["device"], x["title"], dump(x["commands"]))
                    for x in incidents
                ],
            )

    def incidents(self):
        with self.connect() as db:
            return [
                {"id": k, "device": d, "title": t}
                for k, d, t in db.execute(
                    "SELECT id,device,title FROM incidents ORDER BY id"
                )
            ]

    def event(self, key):
        with self.connect() as db:
            data = db.execute(
                "SELECT device,title,commands FROM incidents WHERE id=?", (key,)
            ).fetchone()
        if not data:
            return None
        return {
            "id": key,
            "device": data[0],
            "title": data[1],
            "commands": json.loads(data[2]),
        }

    def start(self):
        sid = uuid4().hex
        with self.connect() as db:
            db.execute("INSERT INTO chats VALUES(?,0,'{}')", (sid,))
        return sid

    def context(self, sid):
        with self.connect() as db:
            data = db.execute(
                "SELECT version,context FROM chats WHERE sid=?", (sid,)
            ).fetchone()
        if data is None:
            raise ValueError("会话不存在，请新建对话")
        return data[0], json.loads(data[1])

    def append(self, sid, version, context, turn, draft=None):
        with self.connect() as db:
            result = db.execute(
                "UPDATE chats SET version=version+1,context=? WHERE sid=? AND version=?",
                (dump(context), sid, version),
            )
            if result.rowcount != 1:
                raise ValueError("会话已更新，请刷新后重试")
            # Only the most recent diagnosis can have an actionable pending draft.
            db.execute(
                "UPDATE drafts SET state='expired' WHERE sid=? AND state='pending'",
                (sid,),
            )
            if draft:
                did = uuid4().hex
                db.execute(
                    "INSERT INTO drafts VALUES(?,?,?,'pending',?)",
                    (did, sid, dump(draft), now()),
                )
                turn["draft_id"] = did
            db.execute(
                "INSERT INTO turns VALUES(?,?,?)", (sid, version + 1, dump(turn))
            )

    def history(self, sid):
        self.context(sid)
        with self.connect() as db:
            rows = db.execute(
                "SELECT data FROM turns WHERE sid=? ORDER BY step DESC LIMIT 30", (sid,)
            ).fetchall()
            drafts = db.execute(
                "SELECT id,body FROM drafts WHERE sid=? AND state='pending'", (sid,)
            ).fetchall()
        return {
            "turns": [json.loads(r[0]) for r in reversed(rows)],
            "pending": [{"id": k, **json.loads(b)} for k, b in drafts],
            "tickets": self.list_tickets(sid),
        }

    def confirm(self, sid, did, decision):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT state FROM drafts WHERE sid=? AND id=?", (sid, did)
            ).fetchone()
            if not row:
                raise ValueError("找不到本会话的草稿")
            if row[0] == "submitted" and decision == "submit":
                return db.execute(
                    "SELECT id FROM tickets WHERE draft=?", (did,)
                ).fetchone()[0]
            if row[0] != "pending":
                raise ValueError("草稿已处理或过期，请重新生成")
            if decision == "cancel":
                db.execute("UPDATE drafts SET state='cancelled' WHERE id=?", (did,))
                return None
            if decision != "submit":
                raise ValueError("请明确选择确认或取消")
            tid = "TB-" + uuid4().hex[:10].upper()
            stamp = now()
            db.execute(
                "INSERT INTO tickets VALUES(?,?,?,'open',?,?)",
                (tid, did, sid, stamp, stamp),
            )
            db.execute("UPDATE drafts SET state='submitted' WHERE id=?", (did,))
            return tid

    def list_tickets(self, sid):
        with self.connect() as db:
            result = db.execute(
                """SELECT t.id,t.state,t.created,t.updated,d.body
                FROM tickets t JOIN drafts d ON d.id=t.draft WHERE t.sid=? ORDER BY t.rowid DESC""",
                (sid,),
            )
            return [
                {"id": k, "state": s, "created": c, "updated": u, **json.loads(b)}
                for k, s, c, u, b in result
            ]

    def change(self, sid, tid, state):
        if state not in {"open", "resolved"}:
            raise ValueError("工单状态不正确")
        with self.connect() as db:
            if not db.execute(
                "UPDATE tickets SET state=?,updated=? WHERE id=? AND sid=?",
                (state, now(), tid, sid),
            ).rowcount:
                raise ValueError("工单不存在")

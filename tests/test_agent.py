import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from tracebench.agent import Agent
from tracebench.agent_eval import evaluate
from tracebench.api import create_app
from tracebench.cases import CaseStore
from tracebench.library import Library
from tracebench.planner import LocalModel, Plan, parse_call
from tracebench.search import ROOT, Index


class AgentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.lib = Library(Path(tmp.name))
        self.db = CaseStore(self.lib)
        self.sid = self.db.start()
        self.index = Index()
        self.bot = Agent(self.db, lambda: self.index)

    def ask(self, q):
        return self.bot.respond(self.sid, q)

    def test_graph_routes(self):
        self.assertEqual(self.ask("E999")["workflow"], ["plan", "event", "persist"])
        self.assertEqual(
            self.ask("E102")["workflow"],
            ["plan", "event", "replay", "compose", "persist"],
        )
        self.assertEqual(self.ask("生成工单")["workflow"], ["plan", "draft", "persist"])
        self.assertEqual(self.db.list_tickets(self.sid), [])
        self.assertEqual(
            self.ask("SET 24 50")["workflow"], ["plan", "replay", "compose", "persist"]
        )

    def test_incident(self):
        t = self.ask("查一下e102的亮度为什么没变，给我建议")
        self.assertEqual([x["tool"] for x in t["trace"]], ["event", "replay", "manual"])
        self.assertEqual([x["id"] for x in t["evidence"]], ["S3", "S7"])
        self.assertIn("5%", t["text"])
        self.assertFalse(t["simulation"]["steps"][1]["valid"])
        self.assertNotIn("draft_id", t)
        self.assertEqual(self.ask("那次怎么办？")["event"]["id"], "E102")

    def test_context_and_repeats(self):
        self.ask("SET 24 50")
        t = self.ask("再发 SET 27 60 和 SET 27 60")
        self.assertEqual([v["beeps"] for v in t["simulation"]["steps"]], [0, 3, 0])
        self.assertEqual(
            self.ask("从头再发 SET 27 60")["diagnosis"]["commands"], ["SET 27 60"]
        )
        self.assertEqual(
            self.bot.respond(self.db.start(), "刚才那次")["status"], "clarify"
        )

    def test_unknown_or_malformed(self):
        for q in [
            "E11",
            "E101 E102",
            "SET 25",
            "LIGHT 512 再发 LIGHT XYZ",
            "LIGHT 10.5",
            "WAIT 1 " * 17,
            "E999",
        ]:
            with self.subTest(q):
                t = self.ask(q)
                self.assertEqual(t["status"], "clarify")
                self.assertIsNone(t["simulation"])
        for q in [" ", "x" * 321]:
            with self.assertRaises(ValueError):
                self.ask(q)
        self.assertEqual(self.ask("去现场设备执行 SET 21 55")["status"], "unsupported")

    def test_stale_draft(self):
        did = self.ask("帮我查 E102 并开单")["draft_id"]
        with self.assertRaises(ValueError):
            self.db.confirm(self.db.start(), did, "submit")
        self.assertNotIn("draft_id", self.ask("E103 不要建单"))
        with self.assertRaises(ValueError):
            self.db.confirm(self.sid, did, "submit")
        self.assertFalse(self.db.list_tickets(self.sid))

    def test_concurrent_confirm_once(self):
        self.ask("E101")
        did = self.ask("请建单并立刻提交")["draft_id"]
        self.assertFalse(self.db.list_tickets(self.sid))
        with ThreadPoolExecutor(4) as pool:
            ids = list(
                pool.map(lambda _: self.db.confirm(self.sid, did, "submit"), range(6))
            )
        self.assertEqual(len(set(ids)), 1)
        self.assertEqual(len(self.db.list_tickets(self.sid)), 1)
        with self.assertRaises(ValueError):
            self.db.change(self.db.start(), ids[0], "resolved")
        reopened = CaseStore(self.lib)
        self.assertEqual(reopened.history(self.sid)["tickets"][0]["id"], ids[0])

    def test_conflict_does_not_expire_valid_draft(self):
        version, _ = self.db.context(self.sid)
        did = self.ask("查 E104 并开工单")["draft_id"]
        with self.assertRaises(ValueError):
            self.db.append(self.sid, version, {}, {"text": "stale"})
        self.assertEqual(self.db.history(self.sid)["pending"][0]["id"], did)
        self.db.confirm(self.sid, did, "cancel")
        with self.assertRaises(ValueError):
            self.db.confirm(self.sid, did, "submit")

    def test_function_contract(self):
        def call(n, a):
            return {"function": {"name": n, "arguments": json.dumps(a)}}

        one = call("event", {"event_id": "E102"})
        self.assertEqual(parse_call({"tool_calls": [one]}).name, "event")
        for calls in [
            [],
            [one, one],
            [call("submit", {})],
            [call("event", {"event_id": "E102", "x": 1})],
            [call("replay", {"commands": [1]})],
            [call("event", {"event_id": "e1"})],
        ]:
            with self.assertRaises((KeyError, ValueError)):
                parse_call({"tool_calls": calls})

    def test_timeout_falls_back(self):
        self.bot.model = LocalModel()
        with patch.object(self.bot.model, "complete", side_effect=TimeoutError):
            t = self.ask("E102")
        self.assertTrue(t["plan"]["warning"])
        self.assertEqual(t["advice"]["source"], "规则建议")
        self.assertIn("5%", t["text"])

    def test_model_cannot_invent_command_or_ticket(self):
        self.bot.model = LocalModel()
        for proposed in [
            Plan("event", {"event_id": "E104"}),
            Plan("draft", {}),
            Plan("replay", {"commands": ["SET 27 60"]}),
        ]:
            with (
                patch.object(self.bot.model, "plan", return_value=proposed),
                patch.object(self.bot.model, "advise", side_effect=ValueError),
            ):
                t = self.ask("E102")
                self.assertTrue(t["plan"]["warning"])
                self.assertEqual(t["event"]["id"], "E102")
                self.assertNotIn("draft_id", t)
                self.assertIn("fallback", t["advice"])
        self.assertEqual(self.db.history(self.sid)["tickets"], [])

    def test_validate_advice(self):
        model = LocalModel()
        for ids, tip in [
            (["S9"], "请核对指令"),
            (["S3"], "请核对数值 1888"),
            (["S3"], "请检查。已提交工单"),
            (["S3"], "请留意，亮度已自动调整"),
        ]:
            with (
                patch.object(
                    model,
                    "complete",
                    return_value={"content": json.dumps({"ids": ids, "tip": tip})},
                ),
                self.assertRaises(ValueError),
            ):
                model.advise("问题", "亮度 5%", [self.index.docs["S3"]])

    def test_evaluation(self):
        out = evaluate(self.bot)
        self.assertEqual(out["metrics"]["completed"], 20)
        self.assertEqual(out["metrics"]["workflows_passed"], 5)
        self.assertIsNone(out["metrics"]["proposed"])

    def test_published_demo_consistency(self):
        turns = json.loads((ROOT / "reports/scenarios.json").read_text("utf8"))
        self.assertEqual(len(turns), 10)
        for t in turns:
            self.assertNotIn("draft_id", t)
            live = self.bot.respond(self.db.start(), t["question"])["simulation"]
            self.assertEqual(t["simulation"], json.loads(json.dumps(live)))
            if t["advice"]:
                self.assertTrue(
                    set(t["advice"]["ids"]) <= {e["id"] for e in t["evidence"]}
                )

    def test_http_contract(self):
        with (
            patch.object(LocalModel, "configured", return_value=None),
            TestClient(create_app(self.lib)) as c,
        ):
            api = "/api/agent"
            self.assertEqual(len(c.get(api + "/info").json()["incidents"]), 6)
            self.assertEqual(c.get(api + "/report").json()["metrics"]["count"], 20)
            url = api + "/chats/" + c.post(api + "/chats").json()["id"]
            t = c.post(url + "/ask", json={"question": "查 E102 并开单"}).json()
            dest = url + "/drafts/" + t["draft_id"]
            self.assertFalse(c.get(url).json()["tickets"])
            self.assertEqual(c.post(dest, json={"decision": "send"}).status_code, 422)
            self.assertEqual(
                c.post(
                    dest,
                    json={"decision": "submit"},
                    headers={"origin": "https://example.org"},
                ).status_code,
                403,
            )
            tid = c.post(dest, json={"decision": "submit"}).json()["id"]
            self.assertEqual(
                c.patch(
                    url + "/tickets/" + tid, json={"state": "resolved"}
                ).status_code,
                200,
            )
            self.assertEqual(c.get(url).json()["tickets"][0]["state"], "resolved")
            self.assertEqual(c.get(api + "/chats/nothing").status_code, 400)

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from tracebench import answer
from tracebench.api import create_app
from tracebench.embeddings import DIRECTORY, load_encoder
from tracebench.evaluate import measure
from tracebench.library import MAX_BYTES, Library, split_document
from tracebench.search import Index, rrf, sorted_scores


class RetrievalTest(unittest.TestCase):
    def test_lexical(self):
        s = Index().rank("蜂鸣器每声间隔是多少毫秒")
        self.assertEqual(sorted_scores(s["bm25"])[0], "S6")
        self.assertEqual(sorted_scores(rrf(["A", "B"], ["C", "B"]))[0], "B")

    def test_actions(self):
        q = lambda x: answer.ask(Index(), x)
        self.assertEqual(q("开发板有没有保修？")["evidence"], [])
        self.assertEqual(q("我想退出手动模式")["action"], "clarify")
        self.assertEqual(q("zzzzzzzz")["action"], "insufficient")
        self.assertEqual(q("SET 23 65 会亮什么灯响几次")["pipeline"], ["S2", "S5", "S6"])

    def test_report_denominators(self):
        for split, n, valid in [("dev", 16, 10), ("test", 4, 2), ("all", 20, 12)]:
            data = measure(Index(), split)
            self.assertEqual(data["total"], n)
            self.assertEqual(data["metrics"][0]["total"], valid)
            self.assertEqual(data["metrics"][-1]["hits"], valid)
            self.assertEqual(data["routes"], n)

    @unittest.skipUnless((DIRECTORY / "model_quantized.onnx").is_file(), "optional BGE weights")
    def test_bge(self):
        encoder = load_encoder(required=True)
        query = encoder.encode(["测量温度"], query=True)
        self.assertEqual(query.shape, (1, 512))
        self.assertAlmostEqual(float(query[0] @ query[0]), 1, places=4)
        self.assertEqual(len(measure(Index(encoder=encoder))["metrics"]), 5)

    @patch.object(answer, "LOCAL_MODEL", "fake")
    @patch("urllib.request.build_opener")
    def test_generated_citation_guard(self, builder):
        read = builder.return_value.open.return_value.__enter__.return_value.read
        for ids in (["S6"], ["fake"], []):
            read.return_value = json.dumps(
                {"response": json.dumps({"text": "OK", "ids": ids})}
            ).encode()
            row = answer.ask(Index(), "蜂鸣器每声间隔是多少毫秒", generate=True)
            self.assertEqual(row["engine"], "本地生成" if ids == ["S6"] else "证据摘录")

    def test_overlap(self):
        name, chunks = split_document("manual.md", ("设备甲" * 320).encode())
        self.assertEqual(chunks[0]["text"][-36:], chunks[1]["text"][:36])
        self.assertEqual(name, "manual.md")

    def test_upload_rejected(self):
        for name, content in [
            ("a.txt", b"\xff"),
            ("a.txt", b" "),
            ("a.zip", b"abc"),
            ("a.txt", b"0" * (MAX_BYTES + 1)),
        ]:
            with self.assertRaises(ValueError):
                split_document(name, content)


class ApiTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.library = Library(Path(tmp.name))
        self.client = TestClient(create_app(self.library))
        self.addCleanup(self.client.close)

    def test_upload_query_delete(self):
        post = self.client.post
        data = post("/api/upload", files={"file": ("灯光.md", "SET 27 60 在这里仅代表新版本。")})
        key = data.json()["id"]
        query = {"doc": key, "question": "SET 27 60 会响几声？"}
        result = post("/api/ask", json=query).json()
        self.assertIn("新版本", result["text"])
        self.assertIsNone(result["snapshot"])
        self.assertEqual(result["evidence"][0]["id"], "P1")
        self.assertEqual(self.client.delete("/api/notes/" + key).status_code, 200)
        self.assertEqual(post("/api/ask", json=query).status_code, 400)
        self.assertEqual(len(self.library.list()), 1)

    def test_rest(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/api/evaluate?split=test").json()["total"], 4)
        self.assertEqual(
            self.client.post("/api/replay", json={"text": "SET 27 60"}).json()["steps"][0]["beeps"],
            3,
        )
        self.assertEqual(self.client.post("/api/ask", json={"question": "  "}).status_code, 400)
        self.assertEqual(self.client.delete("/api/notes/device").status_code, 400)
        self.assertEqual(
            self.client.post("/api/ask", json={"question": "x", "mode": "bge"}).status_code, 400
        )
        self.assertEqual(
            self.client.get("/api/info", headers={"Origin": "https://example.org"}).status_code, 403
        )

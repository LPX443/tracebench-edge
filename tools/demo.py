"""Freeze a small set of actual answers and traces into a network-free HTML viewer."""

import json

from tracebench.answer import ask
from tracebench.device import replay
from tracebench.embeddings import load_encoder
from tracebench.evaluate import measure
from tracebench.search import NOTES, ROOT, Index


def build():
    static = ROOT / "static"
    read = lambda name: (static / name).read_text("utf-8")
    js = read("app.js")
    choices = json.loads(js.split("const choices = ", 1)[1].split(";", 1)[0])
    index = Index(encoder=load_encoder(required=True))
    serial = (ROOT / "samples/serial.txt").read_text("utf-8")
    values = {
        "info": {
            "documents": [
                {"id": "device", "name": "环境监测设备手册", "n": len(NOTES)}
            ],
            "bge": True,
            "generator": None,
            "serial": serial,
        },
        "scenarios": json.loads((ROOT / "reports/scenarios.json").read_text("utf8")),
        "agentReport": json.loads((ROOT / "reports/agent.json").read_text("utf8")),
        "notes": NOTES,
        "weights": {term: index.bm25(term) for term in sorted(index.idf)},
        "replay": replay(serial),
        "reports": {split: measure(index, split) for split in ("dev", "test", "all")},
        "answers": [ask(index, q) for _, q in choices],
    }
    safe = json.dumps(values, ensure_ascii=False, separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    html = read("index.html").replace(
        '<link rel="stylesheet" href="/static/app.css">',
        "<style>" + read("app.css") + "</style>",
    )
    html = html.replace(
        '<script src="/static/app.js"></script>',
        f"<script>window.TRACE_DEMO={safe};</script><script>{read('preview.js')}</script><script>{js}</script>",
    )
    html = html.replace(
        '<script src="/static/views.js"></script>',
        "<script>" + read("views.js") + "</script>",
    )
    html = html.replace(
        '<link rel="stylesheet" href="/static/agent.css">',
        "<style>" + read("agent.css") + "</style>",
    ).replace(
        '<script src="/static/agent.js"></script>',
        "<script>" + read("agent.js") + "</script>",
    )
    (ROOT / "docs/demo.html").write_text(html, "utf-8")


if __name__ == "__main__":
    build()

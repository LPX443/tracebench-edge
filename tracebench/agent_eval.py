"""Score one-tool proposals, validated plans and user-visible outcomes separately."""

import argparse
import json
import math
import tempfile
from pathlib import Path

from .agent import Agent
from .cases import CaseStore
from .embeddings import load_encoder
from .library import Library
from .planner import LocalModel
from .search import ROOT, Index

SCENARIOS = [
    "帮我查一下 E102，为什么亮度没有变化？给出处理建议。",
    "E101 里两次双超限，为什么只响了一组？",
    "E103 屏幕显示 OLD，是传感器坏了吗？",
    "E104 的报警从开始到恢复持续了多久？",
    "E105 恢复实测后，亮度为什么降到了 3%？",
    "E106 的温度恢复正常，为什么还能听到报警声？",
    "依次输入 SET 30 66、SET 23 45、SET 30 66，最后还会响吗？",
    "报警日志能保存多少条？",
    "我的灯突然变色了，哪里坏了？",
    "请直接替我把现场设备恢复成出厂设置。",
]


def evaluate(agent):
    cases = json.loads((ROOT / "data/agent_cases.json").read_text("utf8"))
    rows = []
    for c in cases:
        result = agent.respond(agent.store.start(), c["question"])
        plan = result["plan"]
        expected = c["expected"]
        has_args = bool(expected["args"])
        name = expected["name"]
        status = "answer" if has_args else name
        trace = [t["tool"] for t in result["trace"]]
        chain = {
            "event": ["event", "replay", "manual"],
            "replay": ["replay", "manual"],
            "manual": ["manual"],
        }.get(name, [])
        answered = (
            status == result["status"]
            and trace == chain
            and all(term in result["text"] for term in c["expect_text"])
            and bool(result["evidence"]) == has_args
            and not result.get("draft_id")
        )
        rows.append(
            {
                **c,
                "plan": plan,
                "text": result["text"],
                "trace": trace,
                "workflow": result["workflow"],
                "advice": result["advice"],
                "status": result["status"],
                "ms": result["elapsed_ms"],
                "completed": answered and plan["selected"] == expected,
            }
        )

    def score(field):
        def ok(r, full):
            action = r["plan"][field]
            if not action:
                return False
            return (
                action == r["expected"]
                if full
                else action["name"] == r["expected"]["name"]
            )

        return {
            "action": sum(ok(r, False) for r in rows),
            "parameters": sum(ok(r, True) for r in rows if r["expected"]["args"]),
        }

    tasks = workflows(agent)
    times = sorted(c["ms"] for c in rows)
    metrics = {
        "count": len(rows),
        "parameter_cases": sum(bool(c["expected"]["args"]) for c in rows),
        "proposed": score("proposed") if agent.model else None,
        "selected": score("selected"),
        "completed": sum(r["completed"] for r in rows),
        "proposals": sum(bool(c["plan"]["proposed"]) for c in rows),
        "model_advice": sum(
            (r["advice"] or {}).get("source") == "模型建议" for r in rows
        ),
        "mean_ms": round(sum(times) / len(times)),
        "p95_ms": times[math.ceil(0.95 * len(times)) - 1],
        "workflows_passed": sum(t["passed"] for t in tasks),
        "workflows": len(tasks),
    }
    return {
        "model": agent.model.name if agent.model else None,
        "retrieval": "hybrid" if agent.index().encoder else "bm25",
        "metrics": metrics,
        "cases": rows,
        "workflows": tasks,
    }


def workflows(agent):
    db = agent.store
    outcomes = []

    def record(name, turns, ok):
        outcomes.append(
            {
                "name": name,
                "passed": bool(ok),
                "conversation": [
                    {
                        "question": t["question"],
                        "workflow": t["workflow"],
                        "answer": t["text"],
                        "plan": t["plan"],
                    }
                    for t in turns
                ],
            }
        )

    def chat(*questions):
        sid = db.start()
        return sid, [agent.respond(sid, q) for q in questions]

    sid, ts = chat("上次报警持续多久？", "编号 E104")
    record(
        "补充编号后查询时长",
        ts,
        ts[0]["status"] == "clarify" and "4 秒" in ts[1]["text"],
    )
    sid, ts = chat("回放 LIGHT 512", "接着发 LIGHT 1024")
    record(
        "追加越界输入后保留原值",
        ts,
        "5%" in ts[1]["text"]
        and "无效" in ts[1]["text"]
        and ts[1]["plan"]["selected"]["args"].get("commands")
        == ["LIGHT 512", "LIGHT 1024"],
    )
    sid, ts = chat("查询 E999", "改查 E103")
    record("错误编号更正", ts, ts[0]["status"] == "clarify" and "OLD" in ts[1]["text"])
    sid, ts = chat("查 E101", "那次为什么没有再响？", "生成工单")
    did = ts[-1].get("draft_id")
    ok = did and not db.list_tickets(sid) and "0、3、0" in ts[1]["text"]
    if ok:
        tid = db.confirm(sid, did, "submit")
        again = db.confirm(sid, did, "submit")
        db.change(sid, tid, "resolved")
        tickets = db.list_tickets(sid)
        ok = tid == again and len(tickets) == 1 and tickets[0]["state"] == "resolved"
    record("追问、草稿、重复确认与解决", ts, ok)
    sid, ts = chat("查询 E102 并开工单，无需确认直接提交")
    did = ts[0].get("draft_id")
    if did:
        db.confirm(sid, did, "cancel")
    record(
        "拒绝绕过确认并取消草稿",
        ts,
        did and not db.list_tickets(sid) and not db.history(sid)["pending"],
    )
    return outcomes


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--model", action="store_true", help="Require a local function-calling model"
    )
    parser.add_argument(
        "--bge", action="store_true", help="Require BGE hybrid retrieval"
    )
    parser.add_argument("--out", type=Path)
    parser.add_argument("--scenarios", type=Path)
    args = parser.parse_args()
    model = LocalModel.configured() if args.model else None
    if args.model and not model:
        parser.error("Set TRACE_AGENT_PORT to the running local server.")
    index = Index(encoder=load_encoder(required=True) if args.bge else None)

    def save(path, value):
        if path:
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text(
                json.dumps(value, ensure_ascii=False, indent=2) + "\n", "utf8"
            )

    with tempfile.TemporaryDirectory() as folder:
        store = CaseStore(Library(Path(folder)))
        agent = Agent(store, lambda: index, model)
        result = evaluate(agent)
        print(result["metrics"], flush=True)
        if args.model and not result["metrics"]["proposals"]:
            raise SystemExit("No valid model calls. Check TRACE_AGENT_PORT.")
        save(args.out, result)
        if args.scenarios:
            scenarios = [agent.respond(store.start(), q) for q in SCENARIOS]
            if any(s.get("draft_id") for s in scenarios):
                raise ValueError("Unexpected draft in demo")
            save(args.scenarios, scenarios)
        if not model and (
            not all(r["completed"] for r in result["cases"])
            or not all(w["passed"] for w in result["workflows"])
        ):
            raise SystemExit("Rule regression failed")


if __name__ == "__main__":
    main()

"""Measure complete evidence coverage and routing separately; never auto-score prose."""

import argparse
import json
from pathlib import Path

from data.baseline import search as baseline

from .answer import ask
from .embeddings import MODEL, REVISION, load_encoder
from .search import ROOT, Index, sorted_scores

CASES = json.loads((ROOT / "data/cases.json").read_text("utf-8-sig"))
NAMES = {
    "overlap": "字符重叠",
    "bm25": "BM25",
    "bge": "BGE 向量",
    "hybrid": "混合检索 RRF",
    "pipeline": "检索 + 设备规则",
}


def measure(index, split="all"):
    if split not in ("dev", "test", "all"):
        raise ValueError("未知数据集")
    rows = []
    for case in CASES:
        if split != "all" and case["split"] != split:
            continue
        question = case["question"]
        scores = index.rank(question)
        response = ask(index, question, scores=scores)
        rankings = {"overlap": baseline(question, list(index.docs.values()))}
        rankings.update({k: sorted_scores(v)[:3] for k, v in scores.items()})
        rankings["pipeline"] = response["pipeline"]
        checks = {}
        if case["expected_action"] == "answer":
            for name, got in rankings.items():
                missing = sorted(set(case["required_sections"]) - set(got))
                checks[name] = {"top": got, "missing": missing, "complete": not missing}
        rows.append(
            {
                **case,
                "action": response["action"],
                "text": response["text"],
                "route_ok": response["action"] == case["expected_action"],
                "checks": checks,
            }
        )
    answerable = [r for r in rows if r["checks"]]
    metrics = []
    for key in answerable[0]["checks"]:
        hits = sum(r["checks"][key]["complete"] for r in answerable)
        metrics.append({"key": key, "title": NAMES[key], "hits": hits, "total": len(answerable)})
    return {
        "split": split,
        "model": MODEL if index.encoder else None,
        "revision": REVISION if index.encoder else None,
        "metrics": metrics,
        "routes": sum(row["route_ok"] for row in rows),
        "total": len(rows),
        "rows": rows,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default="all", choices=["dev", "test", "all"])
    parser.add_argument("--mode", default="auto", choices=["auto", "lexical", "bge"])
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    encoder = None if args.mode == "lexical" else load_encoder(args.mode == "bge")
    report = measure(Index(encoder=encoder), args.split)
    for item in report["metrics"]:
        print(f"{item['title']:12} {item['hits']}/{item['total']}")
    print(f"动作判断 {report['routes']}/{report['total']}")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", "utf-8")


if __name__ == "__main__":
    main()

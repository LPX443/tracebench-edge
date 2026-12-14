"""纯 Python 的检索对照实验。只打分检索结果，不调用模型，也不评判回答质量。"""

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def load(filename):
    return json.loads((ROOT / filename).read_text(encoding="utf-8-sig"))


def tokens(s):
    text = "".join(re.findall(r"[a-z0-9\u4e00-\u9fff]", s.lower()))
    return {text[i : i + 2] for i in range(len(text) - 1)}


def search(q, passages):
    query = tokens(q)
    scores = []
    for p in passages:
        overlap = query & tokens(p["title"] + " " + p["text"])
        if overlap:
            scores.append((len(overlap), p["id"]))
    return [pid for _, pid in sorted(scores, key=lambda x: (-x[0], x[1]))[:3]]


def run(split):
    docs, questions = load("passages.json"), load("cases.json")
    rows = []
    for ex in questions:
        if ex["split"] != split or ex["expected_action"] != "answer":
            continue
        got = search(ex["question"], docs)
        missing = sorted(set(ex["required_sections"]) - set(got))
        rows.append({"id": ex["id"], "top3": got, "missing": missing})
        print(
            ex["id"],
            "检索",
            ", ".join(got) or "空",
            "仍缺 " + ", ".join(missing) if missing else "证据已齐",
        )
    hits = sum(not row["missing"] for row in rows)
    print(f"{split} 可回答题的前三段证据齐全数 {hits}/{len(rows)}")
    print("此处不含需要追问或缺资料的题，也没有测试模型生成的答案。")
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test"], default="dev")
    run(ap.parse_args().split)

"""Character BM25, BGE and reciprocal rank fusion. No evaluation data in this module."""

import json
import math
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTES = json.loads((ROOT / "data/passages.json").read_text("utf-8-sig"))


def terms(text):
    parts = re.findall(r"[a-z][a-z_0-9]*|\d+(?:\.\d+)?|[\u4e00-\u9fff]+", text.lower())
    for word in parts:
        if not "\u4e00" <= word[0] <= "\u9fff":
            yield word
        else:
            yield from (word[i : i + 2] for i in range(len(word) - 1))


def sorted_scores(scores):
    return sorted(scores, key=lambda pid: (-scores[pid], pid))


def rrf(*rankings, k=10):
    # With only nine demo documents, large k would flatten nearly all ranks.
    scores = Counter()
    for ranking in rankings:
        for position, pid in enumerate(ranking[:20], 1):
            scores[pid] += 1 / (k + position)
    return scores


class Index:
    def __init__(self, notes=NOTES, encoder=None):
        if not notes:
            raise ValueError("文档没有可用文本")
        self.docs = {item["id"]: item for item in notes}
        self.encoder = encoder
        texts = [x["title"] + " " + x["text"] for x in notes]
        self.tf = {pid: Counter(terms(t)) for pid, t in zip(self.docs, texts)}
        df = Counter(term for counts in self.tf.values() for term in counts)
        self.idf = {t: math.log(1 + (len(notes) - n + 0.5) / (n + 0.5)) for t, n in df.items()}
        self.avg = max(1, sum(sum(c.values()) for c in self.tf.values()) / len(notes))
        self.matrix = encoder.encode(texts) if encoder else None

    def bm25(self, q):
        query = set(terms(q))
        scores = {}
        for pid, counts in self.tf.items():
            norm = 1.35 * (0.25 + 0.75 * sum(counts.values()) / self.avg)
            score = sum(
                self.idf[t] * counts[t] * 2.35 / (counts[t] + norm)
                for t in sorted(query.intersection(counts))
            )
            if score:
                scores[pid] = score
        return scores

    def rank(self, q):
        sparse = self.bm25(q)
        scores = {"bm25": sparse}
        if self.encoder:
            vector = self.encoder.encode([q], query=True)[0]
            dense = {pid: float(score) for pid, score in zip(self.docs, self.matrix @ vector)}
            scores["bge"] = dense
            scores["hybrid"] = rrf(sorted_scores(sparse), sorted_scores(dense))
        return scores

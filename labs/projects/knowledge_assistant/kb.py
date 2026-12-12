"""Knowledge base: load documents, chunk by heading, retrieve with BM25, pack within a token budget.

Retrieval is plain keyword BM25 (standard library only) so the lab runs anywhere. In production you would use
embeddings or a search service; the context-budget and citation logic below stays the same.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

DOCS_DIR = Path(__file__).with_name("docs")
STOP = set("a an and are as at be by can do does for from how i in is it my of on or our the to what when "
           "where which who will with you your much many get".split())


@dataclass
class Chunk:
    id: str                 # e.g. travel-policy-v3#hotels
    doc: str
    title: str
    heading: str
    text: str
    meta: dict

    def tokens_estimate(self) -> int:
        return len(self.text) // 4 + 20          # rough; use client.messages.count_tokens for exact numbers


def _front_matter(raw: str) -> tuple[dict, str]:
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", raw, re.S)
    meta = dict(line.split(": ", 1) for line in m.group(1).splitlines())
    return meta, m.group(2)


def load_chunks(docs_dir: Path = DOCS_DIR) -> list[Chunk]:
    chunks = []
    for path in sorted(docs_dir.glob("*.md")):
        meta, body = _front_matter(path.read_text(encoding="utf-8"))
        for section in re.split(r"(?m)^## ", body)[1:]:
            heading, text = section.split("\n", 1)
            slug = re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-")
            chunks.append(Chunk(f"{path.stem}#{slug}", path.stem, meta["title"], heading.strip(), text.strip(), meta))
    return chunks


def _terms(s: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9$]+", s.lower()) if t not in STOP]


class Retriever:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75):
        self.chunks, self.k1, self.b = chunks, k1, b
        self.tf = [Counter(_terms(c.heading + " " + c.heading + " " + c.text)) for c in chunks]
        self.avg = sum(sum(t.values()) for t in self.tf) / len(chunks)
        df = Counter(t for tf in self.tf for t in tf)
        self.idf = {t: math.log(1 + (len(chunks) - n + 0.5) / (n + 0.5)) for t, n in df.items()}

    def search(self, query: str, k: int = 6) -> list[tuple[float, Chunk]]:
        q = _terms(query)
        scored = []
        for c, tf in zip(self.chunks, self.tf):
            n = sum(tf.values())
            s = sum(self.idf.get(t, 0) * tf[t] * (self.k1 + 1) / (tf[t] + self.k1 * (1 - self.b + self.b * n / self.avg))
                    for t in q if t in tf)
            if s > 0:
                scored.append((s, c))
        return sorted(scored, key=lambda x: -x[0])[:k]


def pack_context(hits: list[tuple[float, Chunk]], budget_tokens: int,
                 min_relevance: float = 0.3) -> tuple[list[Chunk], list[str]]:
    """Choose chunks for the prompt within a token budget.
    1. Drop weak matches (score below min_relevance x best score): they add noise, not evidence.
    2. Order: current official docs first, then unofficial, then superseded (kept so conflicts can be explained).
    Returns (chunks, notes) where notes say what was left out and why."""
    rank = {"current": 0, "unofficial": 1, "superseded": 2}
    best = max((s for s, _ in hits), default=0)
    notes = [f"left out {c.id} (weak match)" for s, c in hits if s < min_relevance * best]
    hits = [(s, c) for s, c in hits if s >= min_relevance * best]
    ordered = sorted(hits, key=lambda h: (rank.get(h[1].meta["status"], 3), -h[0]))
    chosen, used = [], 0
    for score, c in ordered:
        cost = c.tokens_estimate()
        if used + cost > budget_tokens:
            notes.append(f"left out {c.id} (budget)")
            continue
        chosen.append(c)
        used += cost
    return chosen, notes


def render_context(chunks: list[Chunk]) -> str:
    """Each chunk carries the metadata the model needs to judge it: status, version, effective date, owner."""
    return "\n".join(
        f'<chunk id="{c.id}" title="{c.title}" section="{c.heading}" status="{c.meta["status"]}" '
        f'version="{c.meta["version"]}" effective="{c.meta["effective"]}" owner="{c.meta["owner"]}">\n{c.text}\n</chunk>'
        for c in chunks)

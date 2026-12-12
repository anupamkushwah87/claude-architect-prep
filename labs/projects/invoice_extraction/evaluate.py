"""Project 5 — evaluate extraction accuracy by segment and calibrate confidence (lesson 38).

Run:  python evaluate.py [labelled.jsonl]

labelled.jsonl is SYNTHETIC (generated for teaching): each record has a doc_type and, per field,
whether the extraction matched the human-verified value and the model's stated confidence.
Replace it with your own reviewed sample (stratified by doc_type) before making decisions.
"""
import json
import sys
from collections import defaultdict
from pathlib import Path


def load(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def accuracy(rows: list[dict], by: str) -> dict[str, tuple[float, int]]:
    stats = defaultdict(lambda: [0, 0])
    for r in rows:
        for f, v in r["fields"].items():
            key = r["doc_type"] if by == "doc_type" else f
            stats[key][0] += v["correct"]
            stats[key][1] += 1
    return {k: (c / n, n) for k, (c, n) in sorted(stats.items())}


def calibration(rows: list[dict], doc_type: str | None = None) -> dict[str, tuple[float, int]]:
    stats = defaultdict(lambda: [0, 0])
    for r in rows:
        if doc_type and r["doc_type"] != doc_type:
            continue
        for v in r["fields"].values():
            stats[v["confidence"]][0] += v["correct"]
            stats[v["confidence"]][1] += 1
    return {k: (c / n, n) for k, (c, n) in stats.items()}


def report(rows: list[dict]) -> None:
    total = sum(v["correct"] for r in rows for v in r["fields"].values())
    n = sum(len(r["fields"]) for r in rows)
    print(f"OVERALL field accuracy: {total / n:.1%} over {n} fields  <- looks great, but...\n")
    print("By document type:")
    for k, (a, m) in accuracy(rows, "doc_type").items():
        print(f"  {k:22s} {a:6.1%}  (n={m})")
    print("By field:")
    for k, (a, m) in accuracy(rows, "field").items():
        print(f"  {k:22s} {a:6.1%}  (n={m})")
    print("Calibration (accuracy when the model said...):")
    for seg in (None, "handwritten_receipt"):
        cal = calibration(rows, seg)
        print(f"  [{seg or 'all types'}] " + ", ".join(f"{lvl}: {cal[lvl][0]:.1%} (n={cal[lvl][1]})"
                                                       for lvl in ("high", "medium", "low") if lvl in cal))


if __name__ == "__main__":
    report(load(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "labelled.jsonl"))

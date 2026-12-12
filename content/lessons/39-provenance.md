---
slug: provenance
title: Information provenance and synthesis with uncertainty
day: 13
domain: 5
objectives: ["5.6"]
subtopics: ["Claim-source mappings", "Preserving provenance through summarisation", "Conflicting sources", "Temporal differences", "Rendering by content type"]
minutes: 30
last_reviewed: 2026-12-12
docs: ["https://docs.claude.com/en/docs/build-with-claude/citations", "https://docs.claude.com/en/docs/test-and-evaluate/strengthen-guardrails/reduce-hallucinations"]
---
## Simple explanation

A good journalist never writes "sales grew 40%" without knowing **who said it, where, and when**. If two sources disagree, they write "Source A says 40%, Source B says 25%" instead of quietly picking one.

Multi-agent research systems must do the same: keep a **claim → source → date** link for every fact, all the way to the final report, and show disagreements openly.

## Learn

### Where provenance gets lost

Each summarisation step compresses text. If subagents return prose summaries ("the market is growing fast"), the synthesis agent has no idea which source said what, so the final report can't cite anything and conflicts silently disappear.

### Structured claim mappings

Subagents should return structured findings:

```json
{"claim": "EU heat-pump sales fell 5% in 2024", "source_url": "https://...", "source_title": "...",
 "published": "2025-02-11", "quote": "...", "confidence": "high"}
```

The synthesis agent merges these, **keeping** the mappings, and the report cites them.

### Conflicts and time

| Situation | Correct handling |
|---|---|
| Two credible sources disagree | Report both with attribution; annotate the conflict; don't silently average or pick |
| Sources differ because of date (2022 vs 2025 data) | Include publication/collection dates so the difference is explained as temporal, not a contradiction |
| Single weak source | Mark lower confidence; say so |
| Claim with no source | Drop it or label it as an inference |

### Render by content type

Financial figures → tables with source columns; news/events → chronological lists; technical findings → prose with inline citations. Don't force everything into one uniform format that loses meaning.

The API's **citations** feature (documents with `citations: {"enabled": true}`) returns cited spans automatically for documents you provide.

## Real-world example

**Multi-agent research assistant — market brief.** Two subagents found "EV share of new sales: 18%" (agency report, 2024 data) and "22%" (trade association, 2025 H1 data). The synthesis agent's report shows a table with both values, sources and periods, and notes: "Difference likely reflects time period (2024 full year vs 2025 H1)." The reviewer can check each figure in seconds.

## Architecture

```
 search subagent ─▶ [{claim, source, date, quote}]  ┐
 doc subagent    ─▶ [{claim, source, date, quote}]  ┼─▶ synthesis: group by topic,
 news subagent   ─▶ [{claim, source, date, quote}]  ┘     detect conflicts, keep mappings
                                                           │
                                       report: tables (numbers) + timeline (events)
                                       + prose with [n] citations + "Conflicts" section
```

## Python code

```python
from collections import defaultdict
from dataclasses import dataclass

@dataclass(frozen=True)
class Finding:
    topic: str          # normalised key, e.g. "ev_share_new_sales"
    claim: str
    value: str | None   # numeric/categorical value if any
    source: str
    published: str      # ISO date
    quote: str

def synthesise(findings: list[Finding]) -> dict:
    by_topic = defaultdict(list)
    for f in findings:
        by_topic[f.topic].append(f)
    report = {"agreed": [], "conflicts": []}
    for topic, items in by_topic.items():
        values = {f.value for f in items if f.value is not None}
        entry = {
            "topic": topic,
            "claims": [{"claim": f.claim, "source": f.source, "published": f.published} for f in items],
        }
        if len(values) > 1:
            dates = sorted({f.published for f in items})
            entry["note"] = (f"Sources disagree ({', '.join(sorted(values))}); "
                             f"publication dates range {dates[0]}..{dates[-1]} — check whether the difference is temporal.")
            report["conflicts"].append(entry)        # surfaced, not resolved silently
        else:
            report["agreed"].append(entry)
    return report
```

## Hands-on exercise

Run Project 2 (`labs/projects/research_assistant`) offline. Inspect `report.md`: every numeric claim must have a source and date, and the conflict section must list the disagreeing figures. Then, in `corpus.py`, change the `as_of` date in one FACT line of S2 and re-run: watch how the Conflicts section and its assessment change. Finally find the coordinator line showing that the citation guard removed `C99` (the offline synthesis cites a non-existent claim on purpose).

## Common mistakes

- Subagents returning prose summaries without sources.
- Silently picking one of two conflicting values (or averaging them).
- Dropping dates, so temporal differences look like contradictions.
- Forcing all content into one bullet-list format.

## Exam tips

- "Final report has claims nobody can trace" → require structured claim-source mappings from subagents and preserve them in synthesis.
- "Two sources disagree" → report both with attribution and annotate; don't pick arbitrarily.
- Include dates to explain temporal differences.

## Summary

Keep claim→source→date mappings from subagent to final report, surface conflicts with attribution instead of resolving them silently, use dates to explain temporal differences, and render each content type appropriately.

**Knowledge check:** Two credible sources report different figures. What should the synthesis do? (Present both with sources and dates and annotate the conflict.)

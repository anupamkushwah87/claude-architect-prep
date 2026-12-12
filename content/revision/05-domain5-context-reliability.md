# Domain 5 summary — Context management & reliability (15%)

*Last reviewed 2026-12-12. Instructor summary, not official text.*

## 5.1 Long conversations
- Case-facts block for exact values; trim tool outputs; lost-in-the-middle → place key info prominently.
- Compaction/context editing exist (beta); append full `response.content`.

## 5.2 Escalation & ambiguity
- Escalate: explicit human request, policy gap, authority limit, no progress. Not: sentiment alone, raw self-confidence.
- Ambiguous matches → ask for another identifier. Criteria + few-shot examples for consistency.

## 5.3 Error propagation
- Local recovery for transient errors; structured errors with partial results upward; coordinator decides; report gaps.
- Anti-patterns: silent empty results, whole-workflow termination.

## 5.4 Large codebase context
- Scratchpad files with file:line evidence, Explore subagents, phase summaries, `/compact` with focus, `/clear` between unrelated tasks, state manifests.

## 5.5 Human review & calibration
- Aggregate accuracy hides weak segments → stratified sampling, per-type and per-field accuracy.
- Calibrate confidence on labelled data; route low-confidence/failed items; random audits; feed corrections back.

## 5.6 Provenance
- Claim–source–date–quote mappings from subagents through synthesis; annotate conflicts; dates explain temporal differences; render by content type; label inferences.

# Domain 4 summary — Prompt engineering & structured output (20%)

*Last reviewed 2026-12-12. Instructor summary, not official text.*

## 4.1 Explicit criteria
- Replace "be accurate / important / obvious" with defined categories, exclusions, evidence requirements and severity rubrics.
- Explain *why*; say what to do (positive framing); separate data in tags; allow "I don't know".

## 4.2 Few-shot
- 3–5 diverse examples in `<example>` tags covering edge cases and borderline decisions; vary surface details; review generated examples; place in the cacheable prefix.

## 4.3 Structured output
- `output_config.format` JSON schema or `messages.parse()`; strict tools for inputs.
- Schemas: `additionalProperties: false`, all fields required, nullable for absent values, enums with `other`, field descriptions.
- Check `stop_reason` (`refusal`, `max_tokens`) before parsing. Shape ≠ truth.

## 4.4 Validation & retry
- Validate business rules in code; retry with specific feedback; bound retries; route to humans.
- Missing information can't be retried into existence — don't force fabrication. Surface source conflicts.

## 4.5 Batches
- ~50% cheaper, up to 24 h, `custom_id` matching, any-order results, 29-day retention, independent requests (no tool loop).
- Pilot first, persist batch IDs, idempotent processing, resubmit only failures.

## 4.6 Multi-pass review
- Independent instances avoid self-confirmation; per-file + integration passes; specialised passes; consolidate/dedupe; verification pass requiring evidence; disagreement = uncertainty.

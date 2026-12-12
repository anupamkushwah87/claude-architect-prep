"""Honest readiness assessment.

We never convert a raw percentage into Anthropic's 720/1000 scaled score: the official scaling is not
published. Instead we report raw, domain-weighted accuracy, demand minimum evidence, and explain caveats.
"""

def domain_quotas(weights: dict[int, float], total: int) -> dict[int, int]:
    """Largest-remainder apportionment so quotas sum to `total`."""
    s = sum(weights.values())
    raw = {d: total * w / s for d, w in weights.items()}
    quotas = {d: int(v) for d, v in raw.items()}
    for d in sorted(raw, key=lambda d: raw[d] - quotas[d], reverse=True)[: total - sum(quotas.values())]:
        quotas[d] += 1
    return quotas


def readiness_label(weighted_pct: float | None, evidence: int, mocks_taken: int, best_two_mock_avg: float | None,
                    weakest_domain_pct: float | None) -> dict:
    if weighted_pct is None or evidence < 60:
        return {"level": "insufficient", "label": "Not enough data yet",
                "message": f"Answer at least 60 questions across all five domains (you have {evidence}). "
                           "Readiness estimates from small samples are misleading."}
    caveat = ("This is a preparation signal, not a prediction. Your raw percentage is NOT converted to the "
              "official 720/1000 scaled score, because Anthropic does not publish that conversion.")
    if mocks_taken >= 2 and best_two_mock_avg is not None and best_two_mock_avg >= 0.80 and \
            (weakest_domain_pct or 0) >= 0.65:
        return {"level": "strong", "label": "Consistently strong", "message":
                "Two or more full mocks at 80%+ with no domain below 65%. Keep revising weak objectives. " + caveat}
    if weighted_pct >= 0.75 and (weakest_domain_pct or 0) >= 0.6:
        msg = "Good accuracy across domains." + (
            " Take at least two full timed mocks to confirm under exam conditions." if mocks_taken < 2 else "")
        return {"level": "approaching", "label": "Approaching readiness", "message": msg + " " + caveat}
    if weighted_pct >= 0.6:
        return {"level": "developing", "label": "Developing", "message":
                "You understand the basics but have gaps. Focus on the weak objectives listed below. " + caveat}
    return {"level": "early", "label": "Early stage", "message":
            "Keep following the 14-day plan; revisit lessons for the domains below 60%. " + caveat}

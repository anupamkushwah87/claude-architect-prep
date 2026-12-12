"""A small local document collection standing in for web search and internal reports.

Everything here is FICTIONAL (Norland is not a real country), so the lab teaches the
mechanics of provenance and conflict handling without spreading invented real-world facts.
Lines starting with "FACT:" are what a careful reader would extract; the offline scripted
subagent reads them, a real model reads the prose.
"""
DOCS = {
    "S1": {"title": "Norland Energy Agency — Smart Meter Rollout Report 2025", "publisher": "Norland Energy Agency",
           "published": "2025-03-14", "type": "government report", "text": """
The national rollout continued through 2024. By 31 December 2024, 42% of households had a smart meter installed.
FACT: metric=adoption_rate | value=42% of households | as_of=2024-12-31 | statement=42% of Norland households had a smart meter at end of 2024
Installation capacity, not demand, was the main constraint in rural regions.
FACT: metric=barrier_rural | value=installer capacity | as_of=2024-12-31 | statement=Installer capacity limited rural rollout in 2024
"""},
    "S2": {"title": "GridTech Association — Market Update H1 2026", "publisher": "GridTech Association (industry body)",
           "published": "2026-06-30", "type": "industry report", "text": """
Members reported strong growth. We estimate 51% of households had a smart meter by the end of 2025.
FACT: metric=adoption_rate | value=51% of households | as_of=2025-12-31 | statement=51% of Norland households had a smart meter at end of 2025 (industry estimate)
"""},
    "S3": {"title": "Norland Daily — 'Are smart meters worth it?'", "publisher": "Norland Daily (newspaper)",
           "published": "2026-08-02", "type": "news", "text": """
Fewer than half of homes — 42%, according to official figures — have a smart meter.
FACT: metric=adoption_rate | value=42% of households | as_of=2024-12-31 | statement=42% of households have a smart meter (newspaper citing the 2025 agency report)
"""},
    "S4": {"title": "Consumer Voice Norland — Smart Meter Attitudes Survey", "publisher": "Consumer Voice Norland",
           "published": "2026-02-10", "type": "survey (n=2,000)", "text": """
Among households without a smart meter, the most cited reason was data privacy (38%), followed by
'no visible benefit' (27%) and installation hassle (19%).
FACT: metric=barrier_privacy | value=38% of non-adopters | as_of=2026-01 | statement=Data privacy is the most cited reason for not having a smart meter (38% of non-adopters)
FACT: metric=barrier_benefit | value=27% of non-adopters | as_of=2026-01 | statement=27% of non-adopters see no visible benefit
"""},
    "S5": {"title": "Helix Analytics — Premium Utility Outlook (subscription)", "publisher": "Helix Analytics",
           "published": "2026-05-01", "type": "analyst report", "restricted": True, "text": "(paywalled)"},
    "S6": {"title": "NorPower press release — 'Customers cut bills by 6%'", "publisher": "NorPower (utility)",
           "published": "2026-09-15", "type": "press release", "text": """
Customers with smart meters and our time-of-use tariff reduced their energy bills by an average of 6% in the first year.
FACT: metric=bill_reduction | value=6% average | as_of=2026-09 | statement=NorPower customers on time-of-use tariffs cut bills by 6% on average (company claim)
"""},
    "S7": {"title": "University of Eastport — Field Study of Smart Meter Feedback", "publisher": "University of Eastport",
           "published": "2025-11-20", "type": "peer-reviewed study (n=4,100)", "flaky": True, "text": """
Households with in-home displays reduced consumption by 2-3% compared with a matched control group.
FACT: metric=bill_reduction | value=2-3% | as_of=2025-11 | statement=Smart meter feedback reduced consumption by 2-3% versus a control group (peer-reviewed)
"""},
}

KEYWORDS = {
    "S1": "smart meter adoption households rollout rural installer capacity barrier agency official",
    "S2": "smart meter adoption households market growth industry estimate",
    "S3": "smart meter adoption households worth it news official",
    "S4": "smart meter barriers privacy reasons survey consumer attitudes non-adopters",
    "S5": "smart meter adoption households barriers outlook analyst forecast",
    "S6": "bill reduction energy cost time-of-use tariff customers",
    "S7": "consumption reduction energy cost feedback study control group",
}

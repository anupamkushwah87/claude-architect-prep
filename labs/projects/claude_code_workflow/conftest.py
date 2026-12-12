import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for p in (HERE / "tools", HERE / "ci", HERE / "sample_app" / ".claude" / "hooks"):
    sys.path.insert(0, str(p))
collect_ignore = ["sample_app"]          # the sample app's own tests run via subprocess in test_workflow.py

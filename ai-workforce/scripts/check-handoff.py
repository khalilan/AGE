#!/usr/bin/env python3
"""Check handoff Markdown files for required contract fields and sections."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HANDOFFS = ROOT / "handoffs"
FIELDS = ("task_id:", "from:", "to:", "status:")
SECTIONS = ("## Summary", "## Findings", "## Evidence", "## Risks and limitations", "## Open questions", "## Done check")

def main() -> int:
    files = sorted(p for p in HANDOFFS.glob("*.md") if p.name != "HANDOFF_TEMPLATE.md")
    if not files:
        print("INFO: no submitted handoffs yet")
        return 0
    failures = []
    for path in files:
        content = path.read_text(encoding="utf-8")
        missing = [item for item in FIELDS + SECTIONS if item not in content]
        if missing:
            failures.append(f"{path.name}: missing {', '.join(missing)}")
    if failures:
        print("\n".join("FAIL: " + item for item in failures))
        return 1
    print(f"PASS: {len(files)} handoff(s) structurally valid")
    return 0

if __name__ == "__main__":
    sys.exit(main())

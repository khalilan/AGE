#!/usr/bin/env python3
"""Validate AGE AI WorkForce task queue."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUEUE = ROOT / "tasks" / "queue.json"
REQUIRED = {"task_id", "title", "status", "owner", "inputs", "assignees", "done_when", "outputs"}

def main() -> int:
    try:
        data = json.loads(QUEUE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"FAIL: cannot read queue: {exc}")
        return 1
    if data.get("schema_version") != 1 or not isinstance(data.get("tasks"), list):
        print("FAIL: unsupported schema or tasks must be a list")
        return 1
    seen, errors = set(), []
    allowed = {"queued", "assigned", "in_progress", "handoff_submitted", "review", "completed", "blocked", "rejected", "cancelled"}
    for index, task in enumerate(data["tasks"]):
        missing = REQUIRED - set(task)
        if missing:
            errors.append(f"tasks[{index}] missing: {', '.join(sorted(missing))}")
        task_id = task.get("task_id")
        if not task_id or task_id in seen:
            errors.append(f"tasks[{index}] has empty or duplicate task_id")
        seen.add(task_id)
        if task.get("status") not in allowed:
            errors.append(f"tasks[{index}] has invalid status")
        for key in ("inputs", "assignees", "done_when", "outputs"):
            if key in task and not isinstance(task[key], list):
                errors.append(f"tasks[{index}].{key} must be a list")
    if errors:
        print("\n".join("FAIL: " + item for item in errors))
        return 1
    print(f"PASS: {len(data['tasks'])} task(s) validated")
    return 0

if __name__ == "__main__":
    sys.exit(main())

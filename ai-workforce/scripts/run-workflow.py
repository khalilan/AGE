#!/usr/bin/env python3
"""Create a local task workspace; does not call agents or APIs."""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUEUE = ROOT / "tasks" / "queue.json"
TASKS_DIR = ROOT / "tasks" / "runs"

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,64}", args.task_id):
        print("FAIL: invalid task-id")
        return 2
    data = json.loads(QUEUE.read_text(encoding="utf-8"))
    task = next((t for t in data.get("tasks", []) if t.get("task_id") == args.task_id), None)
    if task is None:
        print(f"FAIL: task {args.task_id!r} not found")
        return 1
    symbol = args.symbol.strip()
    if not symbol or len(symbol) > 40:
        print("FAIL: invalid symbol")
        return 2
    target = TASKS_DIR / args.task_id
    if target.exists():
        print(f"FAIL: refusing to overwrite existing run: {target}")
        return 1
    payload = {
        "task_id": args.task_id,
        "symbol": symbol,
        "status": "queued",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "mode": "dry-run" if args.dry_run else "manual-file-workflow",
        "note": "No model invocation, market data retrieval, production access, or trade execution."
    }
    print(json.dumps({"target": str(target), "task": payload}, ensure_ascii=False, indent=2))
    if args.dry_run:
        return 0
    target.mkdir(parents=True)
    (target / "task.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (target / "README.md").write_text(
        f"# {args.task_id}\n\nSymbol: {symbol}\n\n"
        "Create one handoff per assigned agent using HANDOFF_TEMPLATE.md. "
        "This folder is a local research workspace only.\n",
        encoding="utf-8"
    )
    print(f"CREATED: {target}")
    return 0

if __name__ == "__main__":
    sys.exit(main())

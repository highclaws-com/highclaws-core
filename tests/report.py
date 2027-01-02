#!/usr/bin/env python3
import json
from datetime import datetime
from pathlib import Path

COLORS = {"passed": "\033[32m", "failed": "\033[31m", "flaky": "\033[33m", "timed-out": "\033[31m", "interrupted": "\033[33m"}
GREY = "\033[90m"
RESET = "\033[0m"

rows = []
for path in Path(__file__).parent.glob(".e2e/*/report.json"):
    run = json.loads(path.read_text())["run"]
    for result in run["results"]:
        if result["status"] == "skipped":
            continue
        attempts = result.get("attempts") or []
        started = attempts[0].get("startedAt") if attempts else run["startedAt"]
        when = datetime.fromisoformat(started.replace("Z", "+00:00")).astimezone()
        seconds = (attempts[0].get("durationMs", 0) if attempts else 0) / 1000
        source = result["source"]
        test = f"{result['titlePath'][-1]} {GREY}({source['file']}:{source['line']}){RESET}"
        rows.append((when, result["status"], seconds, test))

print(f"{'startedAt':19}\t{'duration':>10}\t{'status':8}\t{'test'}")
for when, status, seconds, test in sorted(rows, reverse=True):
    color = COLORS.get(status, "")
    print(f"{when:%Y-%m-%d %H:%M:%S}\t{seconds:9.1f}s\t{color}{status:8}{RESET}\t{test}")

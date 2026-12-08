"""Wait until the named designs have a finished record for all three tiers.

Usage: python bench/watch_designs.py --designs svg_icons,sql_schema
"""
import argparse
import json
import os
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

TIERS = ("high", "xhigh", "max")


def records(path):
    if not os.path.exists(path):
        return []
    out = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pass-id", default="d2")
    ap.add_argument("--designs", required=True)
    ap.add_argument("--timeout", type=int, default=3600)
    args = ap.parse_args()
    wanted = [d.strip() for d in args.designs.split(",") if d.strip()]
    path = os.path.join("bench", "results", f"design_{args.pass_id}.jsonl")
    deadline = time.time() + args.timeout

    while time.time() < deadline:
        rows = records(path)
        have = {}
        for r in rows:
            if r.get("record_ok"):
                have.setdefault(r["design_id"], set()).add(r["tier"])
        done = [d for d in wanted if all(t in have.get(d, set()) for t in TIERS)]
        if len(done) == len(wanted):
            print("DESIGNS_DONE", done)
            for r in rows:
                if r.get("design_id") in wanted and r.get("record_ok"):
                    print(
                        f"  {r['design_id']:12} {r['tier']:5} out={r.get('out_tokens')} "
                        f"wall={r.get('wall_s')}s artifact={r.get('artifact_bytes')}B"
                    )
            return 0
        time.sleep(20)
    print("DESIGNS_TIMEOUT")
    return 1


if __name__ == "__main__":
    sys.exit(main())

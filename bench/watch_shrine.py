"""Wait until all three tiers have a finished shrine record, then exit.

Run in the background so the agent is notified as soon as the shrine phase of
the design rerun is complete, without polling in the foreground.
"""
import json
import os
import sys
import time

PATH = "bench/results/design_d2.jsonl"
DEADLINE = time.time() + 7200


def shrine_records():
    if not os.path.exists(PATH):
        return []
    out = []
    with open(PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("design_id") == "threejs_shrine" and r.get("record_ok"):
                out.append(r)
    return out


while time.time() < DEADLINE:
    recs = shrine_records()
    if len(recs) >= 3:
        print("SHRINE_DONE")
        for r in recs:
            print(
                f"  {r['tier']:5} artifact={r.get('artifact_bytes')}B out={r.get('out_tokens')} "
                f"wall={r.get('wall_s')}s steps={r.get('usage_steps')} tools={r.get('tool_calls')}"
            )
        sys.exit(0)
    time.sleep(20)

print("SHRINE_TIMEOUT")
sys.exit(1)

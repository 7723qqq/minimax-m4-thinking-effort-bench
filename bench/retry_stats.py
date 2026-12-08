"""Collect LLM retry / transport-failure statistics per tier.

Long single generations on this endpoint were killed by the gateway
(ECONNRESET / status "unknown error, 100 (1000)"), and the CLI retried. Those
retries cost wall-clock time that never produced output, so they belong in the
cost story of the video.

Reads the isolated tier homes' kimi-code.log files and the session wire logs.

Usage: python bench/retry_stats.py --home-root .bench_tmp --out bench/results/retry_stats.json
"""
import argparse
import glob
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

TIERS = ["high", "xhigh", "max"]
RETRY_RE = re.compile(r"type=llm\.retry\s+reason=(\S+)\s+failedAttempt=(\d+)\s+nextAttempt=(\d+)\s+maxAttempts=(\d+)\s+delayMs=([\d.]+)\s+error=\"(.*?)\"\s+usage=")
TRANSPORT_RE = re.compile(r"type=llm transport failed\s+error=\"(.*?)\"\s+rawError=\"(.*?)\"\s+err=")
STEP_ERR_RE = re.compile(r"turn\.step\.retrying.*?\"errorName\":\s*\"([^\"]+)\",\s*\"errorMessage\":\s*\"([^\"]+)\"")
STREAM_RE = re.compile(r"\"llmStreamDurationMs\":\s*(\d+)")


def scan_tier(home: str):
    out = {
        "transport_failures": [],
        "retries": [],
        "step_retry_events": [],
        "failed_step_stream_ms": [],
        "total_failed_stream_ms": 0,
    }
    for log in glob.glob(os.path.join(home, "logs", "kimi-code.log")) + glob.glob(
        os.path.join(home, "sessions", "*", "*", "logs", "kimi-code.log")
    ):
        try:
            text = open(log, "r", encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        for m in TRANSPORT_RE.finditer(text):
            out["transport_failures"].append({"error": m.group(1)[:200], "raw": m.group(2)[:200]})
        for m in RETRY_RE.finditer(text):
            out["retries"].append(
                {
                    "reason": m.group(1),
                    "failed_attempt": int(m.group(2)),
                    "next_attempt": int(m.group(3)),
                    "delay_ms": round(float(m.group(5)), 1),
                    "error": m.group(6)[:200],
                }
            )
    for wire in glob.glob(os.path.join(home, "sessions", "*", "*", "agents", "main", "wire.jsonl")):
        try:
            lines = open(wire, "r", encoding="utf-8", errors="replace").read().splitlines()
        except OSError:
            continue
        for line in lines:
            if "turn.step.retrying" not in line and "step.end" not in line:
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            t = ev.get("type")
            if t == "turn.step.retrying":
                out["step_retry_events"].append(
                    {
                        "step": ev.get("step"),
                        "error_name": ev.get("errorName"),
                        "error_message": (ev.get("errorMessage") or "")[:160],
                        "failed_attempt": ev.get("failedAttempt"),
                        "next_attempt": ev.get("nextAttempt"),
                    }
                )
            elif t == "context.append_loop_event":
                inner = ev.get("event", {})
                if inner.get("type") == "step.end" and inner.get("finishReason") == "error":
                    ms = inner.get("llmStreamDurationMs") or 0
                    out["failed_step_stream_ms"].append(ms)
                    out["total_failed_stream_ms"] += ms
    out["n_transport_failures"] = len(out["transport_failures"])
    out["n_step_retries"] = len(out["step_retry_events"])
    out["wasted_stream_s"] = round(out["total_failed_stream_ms"] / 1000.0, 1)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--home-root", default=".bench_tmp")
    ap.add_argument("--home-roots", default=None, help="comma separated, e.g. .bench_tmp,.bench_tmp2")
    ap.add_argument("--out", default=os.path.join("bench", "results", "retry_stats.json"))
    args = ap.parse_args()
    roots = args.home_roots.split(",") if args.home_roots else [args.home_root]
    stats = {}
    for tier in TIERS:
        merged = {
            "transport_failures": [],
            "retries": [],
            "step_retry_events": [],
            "failed_step_stream_ms": [],
            "total_failed_stream_ms": 0,
        }
        for root in roots:
            home = os.path.join(root, f"home_{tier}")
            if not os.path.isdir(home):
                continue
            s = scan_tier(home)
            for k in ("transport_failures", "retries", "step_retry_events", "failed_step_stream_ms"):
                merged[k].extend(s[k])
            merged["total_failed_stream_ms"] += s["total_failed_stream_ms"]
        merged["n_transport_failures"] = len(merged["transport_failures"])
        merged["n_step_retries"] = len(merged["step_retry_events"])
        merged["wasted_stream_s"] = round(merged["total_failed_stream_ms"] / 1000.0, 1)
        stats[tier] = merged
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    print(f"wrote {args.out}")
    for tier, s in stats.items():
        print(
            f"  {tier:5} transport_failures={s['n_transport_failures']} "
            f"step_retries={s['n_step_retries']} wasted_stream={s['wasted_stream_s']}s"
        )
        for e in s["step_retry_events"][:3]:
            print(f"      step {e['step']}: {e['error_name']} — {e['error_message'][:90]}")


if __name__ == "__main__":
    main()

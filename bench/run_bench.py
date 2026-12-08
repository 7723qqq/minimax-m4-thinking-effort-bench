"""Benchmark orchestrator: 16 auto-scored tasks x 3 thinking-effort tiers.

Design
------
* Isolated KIMI_CODE_HOME per tier (see setup_homes.py); the user's own
  config.toml is never modified and the API key is only passed via environment.
* One warm-up call per tier first, so the shared system-prompt prefix is cached
  in every tier's home. Without it the first run of a tier pays cache creation
  and its latency is not comparable.
* Tier order rotates per task, so no tier is systematically first or last inside
  a task window (which would bias wall-clock comparisons).
* Resumable: finished (task, tier) pairs are skipped on restart.
* Runs are sequential on purpose: parallel runs would contend and distort the
  latency numbers that the video reports.

Usage:
  python bench/run_bench.py --pass-id p1
  python bench/run_bench.py --pass-id p1 --tasks sumpow horses
  python bench/run_bench.py --pass-id p2 --tasks bday --force
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import tasks as T  # noqa: E402
from parse_wire import find_wire, parse_wire  # noqa: E402
from run_one import load_key, redact, run  # noqa: E402

TIERS = ["high", "xhigh", "max"]
WARMUP_PROMPT = "只回复 OK 两个字符，不要解释。"


def session_id_from(stdout: str):
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "session.resume_hint":
            return ev.get("session_id")
    return None


def already_done(path: str):
    done = set()
    if not os.path.exists(path):
        return done
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("record_ok"):
                done.add((r["task_id"], r["tier"]))
    return done


def do_run(tier: str, prompt: str, home_root: str, work_dir: str, timeout: int):
    os.makedirs(work_dir, exist_ok=True)
    key = load_key()
    code, out, err, elapsed, _exe = run(tier, prompt, home_root, work_dir, timeout)
    out, err = redact(out, key), redact(err, key)
    sid = session_id_from(out)
    home = os.path.abspath(os.path.join(home_root, f"home_{tier}"))
    metrics, wire_error = None, None
    try:
        metrics = parse_wire(find_wire(home, sid))
    except Exception as exc:  # noqa: BLE001
        wire_error = f"{type(exc).__name__}: {exc}"
    return code, elapsed, metrics, wire_error, err, sid


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pass-id", default="p1")
    ap.add_argument("--tasks", nargs="*", help="subset of task ids")
    ap.add_argument("--home-root", default=".bench_tmp")
    ap.add_argument("--results-dir", default=os.path.join("bench", "results"))
    ap.add_argument("--timeout", type=int, default=1500)
    ap.add_argument("--force", action="store_true", help="re-run even if a record exists")
    ap.add_argument("--no-warmup", action="store_true")
    args = ap.parse_args()

    os.makedirs(args.results_dir, exist_ok=True)
    results_path = os.path.join(args.results_dir, f"{args.pass_id}.jsonl")
    task_list = [t for t in T.TASKS if not args.tasks or t["id"] in args.tasks]
    if args.tasks:
        unknown = set(args.tasks) - {t["id"] for t in T.TASKS}
        if unknown:
            raise SystemExit(f"unknown task ids: {sorted(unknown)}")

    done = set() if args.force else already_done(results_path)
    print(f"pass={args.pass_id} tasks={len(task_list)} results={results_path} already_done={len(done)}")

    # ---- warm-up: identical cheap prompt in every tier home ----
    if not args.no_warmup:
        for tier in TIERS:
            wd = os.path.join(args.home_root, "work", f"warmup_{tier}")
            try:
                code, elapsed, metrics, werr, err, _sid = do_run(
                    tier, WARMUP_PROMPT, args.home_root, wd, 300
                )
                u = (metrics or {}).get("usage") or {}
                print(
                    f"[warmup] {tier:5} exit={code} wall={elapsed:5.1f}s "
                    f"effort={(metrics or {}).get('thinking_effort')} "
                    f"out_tokens={u.get('output')} cache_read={u.get('inputCacheRead')} "
                    f"wire_err={werr}"
                )
            except Exception as exc:  # noqa: BLE001
                print(f"[warmup] {tier:5} FAILED: {type(exc).__name__}: {exc}")

    # ---- main loop ----
    total = len(task_list) * len(TIERS)
    n = 0
    for ti, task in enumerate(task_list):
        order = TIERS[ti % 3:] + TIERS[: ti % 3]  # rotate tier order per task
        for tier in order:
            n += 1
            if (task["id"], tier) in done:
                print(f"[{n}/{total}] skip {task['id']:14} {tier:5} (already recorded)")
                continue
            wd = os.path.join(args.home_root, "work", f"{task['id']}_{tier}")
            rec = {
                "pass_id": args.pass_id,
                "task_id": task["id"],
                "tier": tier,
                "domain": task["domain"],
                "difficulty": task["difficulty"],
                "type": task["type"],
                "started_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "record_ok": False,
            }
            try:
                code, elapsed, metrics, werr, err, sid = do_run(
                    tier, task["prompt"], args.home_root, wd, args.timeout
                )
                rec["exit_code"] = code
                rec["wall_s"] = round(elapsed, 2)
                rec["wire_error"] = werr
                rec["session_id"] = sid
                m = metrics or {}
                u = m.get("usage") or {}
                rec.update(
                    {
                        "effort_sent": m.get("thinking_effort"),
                        "system_prompt_hash": None,
                        "out_tokens": u.get("output"),
                        "in_tokens": (u.get("inputOther") or 0) + (u.get("inputCacheRead") or 0),
                        "in_cache_read": u.get("inputCacheRead"),
                        "in_other": u.get("inputOther"),
                        "think_chars": m.get("think_chars"),
                        "text_chars": m.get("text_chars"),
                        "ttft_ms": m.get("ttft_ms"),
                        "stream_ms": m.get("stream_ms"),
                        "finish_reason": m.get("finish_reason"),
                        "provider_finish_reason": m.get("provider_finish_reason"),
                        "tool_calls": m.get("tool_calls"),
                        "llm_requests": m.get("llm_requests"),
                        "errors": m.get("errors"),
                    }
                )
                answer = m.get("answer_text") or ""
                rec["answer_chars"] = len(answer)
                if m.get("llm_requests") and m.get("tool_calls", 0) > 0:
                    rec["used_tools"] = True
                else:
                    rec["used_tools"] = False
                if answer:
                    ok, detail = T.score(task["id"], answer)
                    rec["correct"] = ok
                    rec["score_detail"] = detail[:300]
                else:
                    rec["correct"] = None
                    rec["score_detail"] = "no assistant answer text"
                rec["record_ok"] = bool(metrics and answer)
            except Exception as exc:  # noqa: BLE001
                rec["error"] = f"{type(exc).__name__}: {exc}"
                rec["correct"] = None

            with open(results_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")

            print(
                f"[{n}/{total}] {task['id']:14} {tier:5} "
                f"correct={rec.get('correct')} out={rec.get('out_tokens')} "
                f"wall={rec.get('wall_s')}s ttft={rec.get('ttft_ms')}ms "
                f"finish={rec.get('finish_reason')} tools={rec.get('tool_calls')} "
                f"effort={rec.get('effort_sent')} "
                f"{('ERR ' + rec['error']) if rec.get('error') else ''}"
                f"{(' WIRE ' + rec['wire_error']) if rec.get('wire_error') else ''}",
                flush=True,
            )

    print("done")


if __name__ == "__main__":
    main()

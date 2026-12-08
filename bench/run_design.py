"""Design-task orchestrator: 4 design tasks x 3 thinking-effort tiers.

Differences from run_bench.py (the auto-scored suite):
* Tools are ENABLED: the model must write files into a fresh per-run directory.
* One tier per thread, so the three tiers generate concurrently. Wall-clock time
  is therefore inflated by contention and must not be compared across tiers;
  output tokens are the meaningful cost metric for this suite.
* Scoring happens later (score_design.py) so the expensive generation is never
  repeated when a scorer changes.

Usage:
  python bench/run_design.py --pass-id d1
  python bench/run_design.py --pass-id d1 --designs threejs_shrine
"""
import argparse
import json
import os
import shutil
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import design_tasks as D  # noqa: E402
from parse_wire import find_wire, parse_wire  # noqa: E402
from run_one import load_key, redact, run  # noqa: E402

TIERS = ["high", "xhigh", "max"]
_print_lock = threading.Lock()
_results_lock = threading.Lock()


def log(msg: str) -> None:
    with _print_lock:
        print(msg, flush=True)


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
                done.add((r["design_id"], r["tier"]))
    return done


def prepare_run_dir(base: str, design: dict, tier: str, vendor_src: str) -> str:
    d = os.path.join(base, design["id"], tier)
    if os.path.isdir(d):
        shutil.rmtree(d)
    os.makedirs(d, exist_ok=True)
    if design["needs_vendor"]:
        shutil.copytree(vendor_src, os.path.join(d, "vendor"))
    return d


def list_files(run_dir: str):
    out = []
    for dp, dn, fn in os.walk(run_dir):
        if "vendor" in dp.split(os.sep):
            continue
        for f in fn:
            p = os.path.join(dp, f)
            out.append((os.path.relpath(p, run_dir), os.path.getsize(p)))
    return sorted(out)


def run_design(design: dict, tier: str, args, results_path: str) -> None:
    run_dir = prepare_run_dir(args.run_root, design, tier, args.vendor)
    rec = {
        "pass_id": args.pass_id,
        "design_id": design["id"],
        "tier": tier,
        "domain": design["domain"],
        "run_dir": run_dir,
        "artifact": design["artifact"],
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "record_ok": False,
    }
    t0 = time.time()
    try:
        key = load_key()
        code, out, err, elapsed, _exe = run(
            tier, design["prompt"], args.home_root, run_dir, args.timeout
        )
        out, err = redact(out, key), redact(err, key)
        sid = session_id_from(out)
        home = os.path.abspath(os.path.join(args.home_root, f"home_{tier}"))
        metrics, wire_error = None, None
        try:
            metrics = parse_wire(find_wire(home, sid))
        except Exception as exc:  # noqa: BLE001
            wire_error = f"{type(exc).__name__}: {exc}"
        m = metrics or {}
        total = m.get("usage_total") or m.get("usage") or {}
        artifact_path = os.path.join(run_dir, design["artifact"])
        rec.update(
            {
                "exit_code": code,
                "wall_s": round(elapsed, 2),
                "session_id": sid,
                "wire_error": wire_error,
                "effort_sent": m.get("thinking_effort"),
                "llm_requests": m.get("llm_requests"),
                "tool_calls": m.get("tool_calls"),
                "out_tokens": total.get("output"),
                "in_tokens": (total.get("inputOther") or 0) + (total.get("inputCacheRead") or 0),
                "in_cache_read": total.get("inputCacheRead"),
                "in_other": total.get("inputOther"),
                "usage_steps": len(m.get("usage_steps") or []),
                "think_chars": m.get("think_chars"),
                "text_chars": m.get("text_chars"),
                "ttft_ms": m.get("ttft_ms"),
                "stream_ms_total": m.get("stream_ms_total"),
                "finish_reason": m.get("finish_reason"),
                "provider_finish_reason": m.get("provider_finish_reason"),
                "errors": m.get("errors"),
                "artifact_exists": os.path.isfile(artifact_path),
                "artifact_bytes": os.path.getsize(artifact_path) if os.path.isfile(artifact_path) else 0,
                "files_created": list_files(run_dir),
                "stderr_tail": err[-500:],
                "record_ok": bool(metrics),
            }
        )
    except Exception as exc:  # noqa: BLE001
        rec["error"] = f"{type(exc).__name__}: {exc}"
        rec["wall_s"] = round(time.time() - t0, 2)

    with _results_lock:
        with open(results_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    log(
        f"[{design['id']:15} {tier:5}] exit={rec.get('exit_code')} wall={rec.get('wall_s')}s "
        f"out={rec.get('out_tokens')} steps={rec.get('usage_steps')} tools={rec.get('tool_calls')} "
        f"artifact={rec.get('artifact_bytes')}B finish={rec.get('finish_reason')} "
        f"effort={rec.get('effort_sent')} {rec.get('error') or ''} {rec.get('wire_error') or ''}"
    )


def tier_worker(tier: str, designs, args, results_path: str, done) -> None:
    for design in designs:
        if (design["id"], tier) in done:
            log(f"[{design['id']:15} {tier:5}] skip (already recorded)")
            continue
        run_design(design, tier, args, results_path)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pass-id", default="d1")
    ap.add_argument("--designs", nargs="*")
    ap.add_argument("--tiers", nargs="*", default=TIERS)
    ap.add_argument("--home-root", default=".bench_tmp")
    ap.add_argument("--run-root", default=os.path.join(".bench_tmp", "design"))
    ap.add_argument("--vendor", default=os.path.join("bench", "vendor"))
    ap.add_argument("--results-dir", default=os.path.join("bench", "results"))
    ap.add_argument("--prompt-dir", default=os.path.join("bench", "prompts"))
    ap.add_argument("--timeout", type=int, default=3000)
    args = ap.parse_args()

    os.makedirs(args.results_dir, exist_ok=True)
    os.makedirs(args.prompt_dir, exist_ok=True)
    results_path = os.path.join(args.results_dir, f"design_{args.pass_id}.jsonl")

    designs = list(D.DESIGNS)
    if args.designs:
        unknown = set(args.designs) - {d["id"] for d in D.DESIGNS}
        if unknown:
            raise SystemExit(f"unknown design ids: {sorted(unknown)}")
        order = {d: i for i, d in enumerate(args.designs)}
        designs = sorted([d for d in D.DESIGNS if d["id"] in order], key=lambda d: order[d["id"]])

    for d in designs:
        p = os.path.join(args.prompt_dir, f"{d['id']}.txt")
        with open(p, "w", encoding="utf-8") as f:
            f.write(d["prompt"])
    log(f"pass={args.pass_id} designs={[d['id'] for d in designs]} tiers={args.tiers}")
    log(f"prompts saved to {args.prompt_dir}")

    done = already_done(results_path)
    if done:
        log(f"already done: {sorted(done)}")

    threads = []
    for tier in args.tiers:
        th = threading.Thread(target=tier_worker, args=(tier, designs, args, results_path, done))
        th.start()
        threads.append(th)
    for th in threads:
        th.join()
    log("done")


if __name__ == "__main__":
    main()

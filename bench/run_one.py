"""Run one prompt against one thinking-effort tier in an isolated KIMI_CODE_HOME.

The API key is read from the user's real config at launch time and passed to the
child process through the environment only; it is never written to disk and never
printed. Any accidental occurrence in captured output is redacted before display.

Usage:
  python run_one.py --tier high --prompt-file task.txt --out record.json
  python run_one.py --tier max --prompt "..." --out record.json --dump-events raw.jsonl
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib

# Windows consoles default to GBK; benchmark output is Chinese/UTF-8.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parse_wire import find_wire, parse_wire  # noqa: E402

REAL_CONFIG = os.path.expanduser("~/.kimi-code/config.toml")
PROVIDER = "MiniMax Token Plan"
KEY_ENV = "MINIMAX_BENCH_KEY"


def load_key() -> str:
    with open(REAL_CONFIG, "rb") as f:
        return tomllib.load(f)["providers"][PROVIDER]["api_key"]


def resolve_kimi() -> str:
    exe = shutil.which("kimi")
    if not exe:
        raise SystemExit("kimi not found on PATH")
    return exe


def redact(text: str, key: str) -> str:
    if not text:
        return text
    text = text.replace(key, "<REDACTED_KEY>")
    return re.sub(r"(sk-[A-Za-z0-9_\-]{8,}|ghp_[A-Za-z0-9]{8,})", "<REDACTED>", text)


def run(tier: str, prompt: str, home_root: str, work_dir: str, timeout: int):
    env = dict(os.environ)
    env["KIMI_CODE_HOME"] = os.path.abspath(os.path.join(home_root, f"home_{tier}"))
    env[KEY_ENV] = load_key()
    env["KIMI_DISABLE_TELEMETRY"] = "1"
    env["KIMI_CODE_NO_AUTO_UPDATE"] = "1"

    exe = resolve_kimi()
    args = [exe, "-p", prompt, "--output-format", "stream-json"]
    if exe.lower().endswith((".cmd", ".bat")):
        args = ["cmd", "/c", exe, "-p", prompt, "--output-format", "stream-json"]

    t0 = time.time()
    proc = subprocess.run(
        args,
        cwd=work_dir,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    elapsed = time.time() - t0
    return proc.returncode, proc.stdout, proc.stderr, elapsed, args[0]


def summarize_events(stdout: str):
    """Return (event_type -> sorted key names, list of parsed events)."""
    events = []
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            events.append({"type": "__unparsed__", "raw": line[:200]})
    schema = {}
    for ev in events:
        t = ev.get("type", "__no_type__")
        schema.setdefault(t, set()).update(ev.keys())
    return {k: sorted(v) for k, v in schema.items()}, events


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tier", required=True)
    ap.add_argument("--prompt")
    ap.add_argument("--prompt-file")
    ap.add_argument("--out", required=True)
    ap.add_argument("--home-root", default=".bench_tmp")
    ap.add_argument("--work-dir", default=os.path.join(".bench_tmp", "work"))
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--dump-events", help="write raw stdout JSONL here")
    ap.add_argument("--dump-stderr", help="write full stderr here")
    ap.add_argument("--show-events", action="store_true", help="print event schema + first sample per type")
    args = ap.parse_args()

    if args.prompt_file:
        with open(args.prompt_file, "r", encoding="utf-8") as f:
            prompt = f.read()
    elif args.prompt:
        prompt = args.prompt
    else:
        raise SystemExit("need --prompt or --prompt-file")

    key = load_key()
    os.makedirs(args.work_dir, exist_ok=True)
    code, out, err, elapsed, exe = run(args.tier, prompt, args.home_root, args.work_dir, args.timeout)
    out, err = redact(out, key), redact(err, key)

    schema, events = summarize_events(out)

    session_id = None
    for ev in events:
        if ev.get("type") == "session.resume_hint":
            session_id = ev.get("session_id")
            break

    metrics = None
    wire_error = None
    home = os.path.abspath(os.path.join(args.home_root, f"home_{args.tier}"))
    try:
        metrics = parse_wire(find_wire(home, session_id))
    except Exception as exc:  # noqa: BLE001 - reported in the record, run still usable
        wire_error = f"{type(exc).__name__}: {exc}"

    record = {
        "tier": args.tier,
        "prompt": prompt,
        "exit_code": code,
        "wall_s": round(elapsed, 2),
        "session_id": session_id,
        "metrics": metrics,
        "wire_error": wire_error,
        "answer_text": (metrics or {}).get("answer_text"),
        "event_types": {k: len([e for e in events if e.get("type", "__no_type__") == k]) for k in schema},
        "event_schema": schema,
        "stderr_tail": err[-2000:],
        "stdout_lines": len(out.splitlines()),
        "exe": exe,
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
    if args.dump_events:
        with open(args.dump_events, "w", encoding="utf-8") as f:
            f.write(out)
    if args.dump_stderr:
        with open(args.dump_stderr, "w", encoding="utf-8") as f:
            f.write(err)

    print(f"tier={args.tier} exit={code} wall={elapsed:.1f}s events={len(events)}")
    if metrics:
        u = metrics.get("usage") or {}
        print(
            "metrics: effort={eff} out_tokens={out} in_cache_read={cr} in_other={io} "
            "think_chars={tc} text_chars={xc} ttft_ms={tt} stream_ms={sm} finish={fr} "
            "tool_calls={tcl} llm_requests={lr}".format(
                eff=metrics.get("thinking_effort"),
                out=u.get("output"),
                cr=u.get("inputCacheRead"),
                io=u.get("inputOther"),
                tc=metrics.get("think_chars"),
                xc=metrics.get("text_chars"),
                tt=metrics.get("ttft_ms"),
                sm=metrics.get("stream_ms"),
                fr=metrics.get("finish_reason"),
                tcl=metrics.get("tool_calls"),
                lr=metrics.get("llm_requests"),
            )
        )
    if wire_error:
        print("wire parse error:", wire_error)
    print("event types:", json.dumps(record["event_types"], ensure_ascii=False))
    if args.show_events:
        print("\n--- schema per event type ---")
        for t, keys in schema.items():
            print(f"  {t}: {keys}")
        print("\n--- first sample per type (values truncated) ---")
        seen = set()
        for ev in events:
            t = ev.get("type", "__no_type__")
            if t in seen:
                continue
            seen.add(t)
            s = json.dumps(ev, ensure_ascii=False)
            print(f"  [{t}] {s[:600]}")
    if err.strip():
        print("\n--- stderr tail ---")
        print(err[-1200:])


if __name__ == "__main__":
    main()

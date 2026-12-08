"""Parse a Kimi Code session wire.jsonl into benchmark metrics.

The wire log is the only place the CLI records real token usage, latency and the
thinking/text split, so every benchmark record is derived from it.

Multi-step runs (design tasks that write files through tools) issue several LLM
requests, so usage and latency are accumulated per step and exposed as totals.

Public API:
  find_wire(home, session_id=None) -> path to the relevant wire.jsonl
  parse_wire(path) -> dict of metrics
"""
import glob
import json
import os
from typing import Any, Dict, List, Optional

USAGE_KEYS = ("inputOther", "output", "inputCacheRead", "inputCacheCreation")


def find_wire(home: str, session_id: Optional[str] = None) -> str:
    pattern = os.path.join(home, "sessions", "*", "*", "agents", "main", "wire.jsonl")
    candidates = glob.glob(pattern)
    if session_id:
        candidates = [p for p in candidates if session_id in p]
    if not candidates:
        raise FileNotFoundError(f"no wire.jsonl under {home} (session_id={session_id})")
    return max(candidates, key=os.path.getmtime)


def _iter_events(path: str) -> List[Dict[str, Any]]:
    events = []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return events


def parse_wire(path: str, keep_texts: bool = True) -> Dict[str, Any]:
    events = _iter_events(path)

    metrics: Dict[str, Any] = {
        "wire_path": path,
        "event_count": len(events),
        "llm_requests": 0,
        "tool_calls": 0,
        "think_parts": 0,
        "text_parts": 0,
        "think_chars": 0,
        "text_chars": 0,
        "think_encrypted_parts": 0,
        "model": None,
        "provider": None,
        "thinking_effort": None,
        "thinking_keep": None,
        "max_tokens": None,
        "usage": None,
        "usage_steps": [],
        "usage_total": None,
        "finish_reason": None,
        "provider_finish_reason": None,
        "raw_finish_reason": None,
        "ttft_ms": None,
        "ttft_ms_max": None,
        "stream_ms": None,
        "stream_ms_total": None,
        "server_decode_ms": None,
        "request_time": None,
        "usage_time": None,
        "server_elapsed_ms": None,
        "errors": [],
    }
    think_chunks: List[str] = []
    text_chunks: List[str] = []
    step_ends: List[Dict[str, Any]] = []
    usage_records: List[Dict[str, Any]] = []
    request_times: List[int] = []

    for ev in events:
        t = ev.get("type")
        if t == "llm.request":
            metrics["llm_requests"] += 1
            metrics["model"] = ev.get("model", metrics["model"])
            metrics["provider"] = ev.get("provider", metrics["provider"])
            metrics["thinking_effort"] = ev.get("thinkingEffort", metrics["thinking_effort"])
            metrics["thinking_keep"] = ev.get("thinkingKeep", metrics["thinking_keep"])
            metrics["max_tokens"] = ev.get("maxTokens", metrics["max_tokens"])
            if ev.get("time"):
                request_times.append(ev["time"])
        elif t == "usage.record":
            u = ev.get("usage") or {}
            usage_records.append(u)
            metrics["usage_time"] = ev.get("time", metrics["usage_time"])
        elif t == "context.append_loop_event":
            inner = ev.get("event", {})
            it = inner.get("type")
            if it == "content.part":
                part = inner.get("part", {})
                pt = part.get("type")
                if pt == "think":
                    metrics["think_parts"] += 1
                    body = part.get("think") or ""
                    metrics["think_chars"] += len(body)
                    if part.get("encrypted"):
                        metrics["think_encrypted_parts"] += 1
                    think_chunks.append(body)
                elif pt == "text":
                    metrics["text_parts"] += 1
                    body = part.get("text") or ""
                    metrics["text_chars"] += len(body)
                    text_chunks.append(body)
                elif pt in ("tool_use", "tool_call", "toolCall"):
                    metrics["tool_calls"] += 1
            elif it == "step.end":
                step_ends.append(inner)
            elif it in ("tool.call", "tool_use"):
                metrics["tool_calls"] += 1
            elif it in ("step.error", "error"):
                metrics["errors"].append(json.dumps(inner, ensure_ascii=False)[:500])
        elif t in ("tool.call", "tool_use"):
            metrics["tool_calls"] += 1

    # usage: prefer per-step usage from step.end, fall back to usage.record
    steps_usage = [s.get("usage") for s in step_ends if s.get("usage")]
    if not steps_usage:
        steps_usage = usage_records
    metrics["usage_steps"] = steps_usage
    if steps_usage:
        total = {}
        for k in USAGE_KEYS:
            vals = [u.get(k) for u in steps_usage if isinstance(u.get(k), int)]
            total[k] = sum(vals) if vals else None
        metrics["usage_total"] = total
        metrics["usage"] = steps_usage[-1]

    if step_ends:
        last = step_ends[-1]
        metrics["finish_reason"] = last.get("finishReason")
        metrics["provider_finish_reason"] = last.get("providerFinishReason")
        metrics["raw_finish_reason"] = last.get("rawFinishReason")
        metrics["ttft_ms"] = step_ends[0].get("llmFirstTokenLatencyMs")
        ttfts = [s.get("llmFirstTokenLatencyMs") for s in step_ends if s.get("llmFirstTokenLatencyMs")]
        metrics["ttft_ms_max"] = max(ttfts) if ttfts else None
        metrics["stream_ms"] = last.get("llmStreamDurationMs")
        streams = [s.get("llmStreamDurationMs") for s in step_ends if s.get("llmStreamDurationMs")]
        metrics["stream_ms_total"] = sum(streams) if streams else None
        metrics["server_decode_ms"] = last.get("llmServerDecodeMs")

    if request_times:
        metrics["request_time"] = request_times[0]
        if metrics["usage_time"]:
            metrics["server_elapsed_ms"] = metrics["usage_time"] - request_times[0]

    if keep_texts:
        metrics["answer_text"] = "".join(text_chunks)
        metrics["think_text_head"] = "".join(think_chunks)[:2000]
    return metrics


if __name__ == "__main__":
    import argparse
    import sys

    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("wire")
    args = ap.parse_args()
    m = parse_wire(args.wire)
    m.pop("think_text_head", None)
    m.pop("answer_text", None)
    print(json.dumps(m, ensure_ascii=False, indent=2))

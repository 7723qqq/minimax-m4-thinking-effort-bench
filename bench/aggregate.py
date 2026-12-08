"""Aggregate benchmark results into one summary JSON for the video storyboard.

Inputs (all optional, missing pieces are simply omitted):
  bench/results/h1.jsonl                  hard-task runs
  bench/results/design_d1.jsonl           design-task runs
  bench/results/design_scores_d1.jsonl    design hard checks + metrics
  bench/results/rubric_d1.json            author blind rubric scores
  bench/results/smoke.jsonl              baseline (easy task) runs

Usage: python bench/aggregate.py --hard-pass h1 --design-pass d1
"""
import argparse
import json
import os
import re
import statistics
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

TIERS = ["high", "xhigh", "max"]


def read_jsonl(path):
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


def read_json(path):
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def parse_got(detail):
    if not detail:
        return None
    m = re.search(r"got=([^\s]+)", detail)
    return m.group(1) if m else None


def summarize_hard(records):
    per_task = {}
    for r in records:
        if not r.get("record_ok"):
            continue
        tid = r["task_id"]
        per_task.setdefault(tid, {"domain": r.get("domain"), "difficulty": r.get("difficulty")})
        per_task[tid][r["tier"]] = {
            "correct": r.get("correct"),
            "out_tokens": r.get("out_tokens"),
            "wall_s": r.get("wall_s"),
            "ttft_ms": r.get("ttft_ms"),
            "stream_ms": r.get("stream_ms"),
            "think_chars": r.get("think_chars"),
            "finish_reason": r.get("finish_reason"),
            "used_tools": r.get("used_tools"),
            "answer": parse_got(r.get("score_detail")),
            "detail": (r.get("score_detail") or "")[:120],
        }
    tiers = {}
    for tier in TIERS:
        rows = [r for r in records if r.get("record_ok") and r.get("tier") == tier]
        valid = [r for r in rows if not r.get("used_tools")]
        outs = [r["out_tokens"] for r in valid if isinstance(r.get("out_tokens"), int)]
        walls = [r["wall_s"] for r in valid if isinstance(r.get("wall_s"), (int, float))]
        ttfts = [r["ttft_ms"] for r in valid if isinstance(r.get("ttft_ms"), (int, float))]
        correct = [r for r in valid if r.get("correct") is True]
        graded = [r for r in valid if r.get("correct") in (True, False)]
        tiers[tier] = {
            "n_runs": len(rows),
            "n_valid": len(valid),
            "n_graded": len(graded),
            "n_correct": len(correct),
            "accuracy": round(len(correct) / len(graded), 4) if graded else None,
            "mean_out_tokens": round(statistics.mean(outs), 1) if outs else None,
            "median_out_tokens": int(statistics.median(outs)) if outs else None,
            "total_out_tokens": sum(outs) if outs else None,
            "mean_wall_s": round(statistics.mean(walls), 2) if walls else None,
            "total_wall_s": round(sum(walls), 1) if walls else None,
            "mean_ttft_ms": round(statistics.mean(ttfts), 0) if ttfts else None,
            "truncated": len([r for r in valid if r.get("finish_reason") not in (None, "end_turn")]),
            "used_tools": len([r for r in rows if r.get("used_tools")]),
        }
    return {"per_task": per_task, "tiers": tiers, "task_ids": list(per_task.keys())}


def summarize_design(runs, scores, rubric):
    per_design = {}
    for r in runs:
        if not r.get("record_ok"):
            continue
        did = r["design_id"]
        per_design.setdefault(did, {})
        per_design[did][r["tier"]] = {
            "out_tokens": r.get("out_tokens"),
            "in_tokens": r.get("in_tokens"),
            "wall_s": r.get("wall_s"),
            "usage_steps": r.get("usage_steps"),
            "tool_calls": r.get("tool_calls"),
            "artifact_exists": r.get("artifact_exists"),
            "artifact_bytes": r.get("artifact_bytes"),
            "finish_reason": r.get("finish_reason"),
            "files_created": [f for f, _s in (r.get("files_created") or [])],
        }
    for s in scores:
        did, tier = s["design_id"], s["tier"]
        if did not in per_design or tier not in per_design[did]:
            continue
        per_design[did][tier].update(
            {
                "hard_passed": s.get("hard_passed"),
                "hard_total": s.get("hard_total"),
                "hard_failed": s.get("hard_failed"),
                "score_dir": s.get("score_dir"),
                "metrics": s.get("metrics"),
            }
        )
    if rubric:
        for did, tiers in rubric.items():
            for tier, v in tiers.items():
                if did in per_design and tier in per_design[did]:
                    per_design[did][tier].update(
                        {
                            "rubric_total": v.get("total"),
                            "rubric_max": v.get("max"),
                            "rubric_criteria": v.get("criteria"),
                            "rubric_note": v.get("note"),
                        }
                    )
    tiers = {}
    for tier in TIERS:
        rows = []
        for did, tv in per_design.items():
            if tier in tv:
                rows.append(tv[tier])
        outs = [r["out_tokens"] for r in rows if isinstance(r.get("out_tokens"), int)]
        hard_p = sum(r.get("hard_passed") or 0 for r in rows)
        hard_t = sum(r.get("hard_total") or 0 for r in rows)
        rub = [r.get("rubric_total") for r in rows if isinstance(r.get("rubric_total"), (int, float))]
        rub_max = [r.get("rubric_max") for r in rows if isinstance(r.get("rubric_max"), (int, float))]
        tiers[tier] = {
            "n_designs": len(rows),
            "artifacts_present": len([r for r in rows if r.get("artifact_exists")]),
            "total_out_tokens": sum(outs) if outs else None,
            "mean_out_tokens": round(statistics.mean(outs), 1) if outs else None,
            "hard_passed": hard_p,
            "hard_total": hard_t,
            "hard_rate": round(hard_p / hard_t, 4) if hard_t else None,
            "rubric_total": sum(rub) if rub else None,
            "rubric_max": sum(rub_max) if rub_max else None,
        }
    return {"per_design": per_design, "tiers": tiers, "design_ids": list(per_design.keys())}


def summarize_variance(pass_a, pass_b):
    """Same task + same tier run twice: how much do tokens and time move?"""
    out = {}
    index = {}
    for r in pass_a:
        if r.get("record_ok"):
            index[(r["task_id"], r["tier"])] = r
    for r in pass_b:
        if not r.get("record_ok"):
            continue
        a = index.get((r["task_id"], r["tier"]))
        if not a:
            continue
        out.setdefault(r["task_id"], {})[r["tier"]] = {
            "pass_a_out": a.get("out_tokens"),
            "pass_b_out": r.get("out_tokens"),
            "pass_a_wall": a.get("wall_s"),
            "pass_b_wall": r.get("wall_s"),
            "pass_a_correct": a.get("correct"),
            "pass_b_correct": r.get("correct"),
        }
    return out


def summarize_baseline(records):
    out = {}
    for r in records:
        if not r.get("record_ok"):
            continue
        out.setdefault(r["task_id"], {})[r["tier"]] = {
            "correct": r.get("correct"),
            "out_tokens": r.get("out_tokens"),
            "wall_s": r.get("wall_s"),
        }
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hard-pass", default="h1")
    ap.add_argument("--hard-passes", default=None, help="comma separated, e.g. h1,h3,h4")
    ap.add_argument("--design-pass", default="d1")
    ap.add_argument("--repeat-pass", default="h2")
    ap.add_argument("--results-dir", default=os.path.join("bench", "results"))
    ap.add_argument("--out", default=os.path.join("bench", "results", "summary.json"))
    args = ap.parse_args()

    hard_passes = args.hard_passes.split(",") if args.hard_passes else [args.hard_pass]
    hard = []
    for p in hard_passes:
        hard.extend(read_jsonl(os.path.join(args.results_dir, f"{p}.jsonl")))
    design_runs = read_jsonl(os.path.join(args.results_dir, f"design_{args.design_pass}.jsonl"))
    design_scores = read_jsonl(os.path.join(args.results_dir, f"design_scores_{args.design_pass}.jsonl"))
    rubric = read_json(os.path.join(args.results_dir, f"rubric_{args.design_pass}.json"))
    baseline = read_jsonl(os.path.join(args.results_dir, "smoke.jsonl"))
    repeat = read_jsonl(os.path.join(args.results_dir, f"{args.repeat_pass}.jsonl"))

    summary = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "hard_pass": hard_passes,
        "design_pass": args.design_pass,
        "hard": summarize_hard(hard),
        "design": summarize_design(design_runs, design_scores, rubric),
        "baseline": summarize_baseline(baseline),
        "variance": summarize_variance(hard, repeat),
        "repeat_pass": args.repeat_pass,
        "caveats": [
            "每道硬题每档只跑一次，样本量小，正确率只能说明“这套题上的表现”。",
            "设计题三档并行生成，耗时受并发影响，不可跨档比较；成本请看输出 token。",
            "设计题的 rubric 分数是制作者在匿名化产物上的自评，不是独立评审。",
            "硬题在隔离的 CLI 环境中运行，工具调用被禁止；设计题允许写文件与执行命令。",
        ],
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print(f"wrote {args.out}")
    print("=== hard ===")
    for tier in TIERS:
        t = summary["hard"]["tiers"].get(tier, {})
        print(
            f"  {tier:5} correct={t.get('n_correct')}/{t.get('n_graded')} "
            f"acc={t.get('accuracy')} mean_out={t.get('mean_out_tokens')} "
            f"mean_wall={t.get('mean_wall_s')}s truncated={t.get('truncated')} tools={t.get('used_tools')}"
        )
    print("=== design ===")
    for tier in TIERS:
        t = summary["design"]["tiers"].get(tier, {})
        print(
            f"  {tier:5} designs={t.get('n_designs')} artifacts={t.get('artifacts_present')} "
            f"out_tokens={t.get('total_out_tokens')} hard={t.get('hard_passed')}/{t.get('hard_total')} "
            f"rubric={t.get('rubric_total')}/{t.get('rubric_max')}"
        )
    print("=== baseline ===")
    print(json.dumps(summary["baseline"], ensure_ascii=False)[:400])


if __name__ == "__main__":
    main()

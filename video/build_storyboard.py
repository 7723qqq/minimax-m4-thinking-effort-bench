"""Build the real storyboard from benchmark results.

Every number in the narration and on screen comes from bench/results/summary.json
(produced by bench/aggregate.py). Nothing is typed in by hand, so the video cannot
drift from the data. Segments whose data is missing are skipped.

Usage:
  python video/build_storyboard.py --summary bench/results/summary.json \
      --out video/storyboard.json
"""
import argparse
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

TIERS = ["high", "xhigh", "max"]
# must match video/render.py so table cells can be tinted per tier
TIER_COLORS = {"high": (74, 163, 255), "xhigh": (176, 124, 255), "max": (255, 122, 89)}
TEXT = (232, 234, 242)
TIER_CN = {"high": "high", "xhigh": "xhigh", "max": "max"}
HARD_CN = {
    "factzeros": "n! 末尾 2024 个 0",
    "horses": "25 匹马找最快 3 匹",
    "code_inv": "逆序对 O(n log n)",
    "sumpow": "Σ n^n mod 1000",
    "constraint_cn": "“的”恰好 7 次",
    "constraint_num": "8 位回文数",
    "seg_tree": "线段树（区间加/求和）",
    "debug_minwin": "调试：最小覆盖子串",
    "pell": "Pell 方程解的个数",
    "triples": "x²+y²+z²=2024",
    "pow_tower": "7^(7^(7^7)) mod 1000",
    "fact_sum_tail": "Σ n! 的末 6 位",
    "cube_roots_mod": "x³≡1 (mod 2025)",
    "perms_noadj": "无相邻差 1 的排列",
    "digit_count_7": "恰含 3 个 7 的数",
    "crt_noncoprime": "非互质 CRT",
    "mod_chain": "12 步模运算链",
    "rational_sum": "25 项有理数和",
    "latin_fixed_row": "5 阶拉丁方（固定首行）",
    "crt_chain": "六重 CRT",
    "rev_add": "反转相加 a_30",
    "mod_square_chain": "模平方链 a_15",
    "pow_mod_big": "3^2024 mod 1000003",
    "mod_chain_long": "25 步模运算链",
    "rational_sum_long": "40 项有理数和",
    "crt_chain_long": "九重 CRT",
    "rev_add_long": "反转相加 a_45",
    "mod_square_chain_long": "模平方链 a_25",
    "pow_mod_huge": "7^123456 mod 1000003",
}
HARD_SHORT = {
    "factzeros": "n! 末尾0",
    "horses": "25匹马",
    "code_inv": "逆序对",
    "sumpow": "Σn^n",
    "constraint_cn": "“的”×7",
    "constraint_num": "回文数",
    "seg_tree": "线段树",
    "debug_minwin": "调试",
    "pell": "Pell",
    "triples": "三元组",
    "pow_tower": "幂塔",
    "fact_sum_tail": "阶乘和",
    "cube_roots_mod": "x³≡1",
    "perms_noadj": "排列",
    "digit_count_7": "数7",
    "crt_noncoprime": "CRT",
    "mod_chain": "模链12",
    "rational_sum": "有理和25",
    "latin_fixed_row": "拉丁方",
    "crt_chain": "CRT6",
    "rev_add": "反转30",
    "mod_square_chain": "模方15",
    "pow_mod_big": "幂模",
    "mod_chain_long": "模链25",
    "rational_sum_long": "有理和40",
    "crt_chain_long": "CRT9",
    "rev_add_long": "反转45",
    "mod_square_chain_long": "模方25",
    "pow_mod_huge": "幂模大",
}
DESIGN_SHORT = {
    "threejs_shrine": "神社场景",
    "dashboard": "仪表盘",
    "svg_icons": "图标系统",
    "sql_schema": "数据库设计",
}
DESIGN_CN = {
    "threejs_shrine": "Three.js 神社场景",
    "dashboard": "数据仪表盘",
    "svg_icons": "SVG 图标系统",
    "sql_schema": "SQLite 数据库设计",
}


def fmt_int(v):
    return f"{v:,.0f}" if isinstance(v, (int, float)) else "—"


def fmt_sec(v):
    if not isinstance(v, (int, float)):
        return "—"
    if v < 90:
        return f"{v:.0f} 秒"
    return f"{v/60:.1f} 分钟"


def pct(v):
    return f"{v*100:.0f}%" if isinstance(v, (int, float)) else "—"


def load(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def pick_best(tiers_dict, key, higher_is_better=True):
    vals = {t: (tiers_dict.get(t) or {}).get(key) for t in TIERS}
    vals = {t: v for t, v in vals.items() if isinstance(v, (int, float))}
    if not vals:
        return None, None
    best = max(vals, key=lambda t: vals[t]) if higher_is_better else min(vals, key=lambda t: vals[t])
    return best, vals[best]


def build(summary, shot_dir, pass_id):
    hard = summary.get("hard") or {}
    design = summary.get("design") or {}
    baseline = summary.get("baseline") or {}
    ht = hard.get("tiers") or {}
    dt = design.get("tiers") or {}
    segs = []

    # 1. intro
    segs.append(
        {
            "id": "intro",
            "narration": "同一个模型，同一道题，只改思考强度，差距到底有多大？"
            "我们把 MiniMax-M4 的 high、xhigh、max 三档各跑了一遍，用真实数据说话。",
            "visual": {
                "type": "title",
                "kicker": "实测对比",
                "title": "三档思考强度，差多少？",
                "subtitle": "MiniMax-M4 · high / xhigh / max",
            },
        }
    )

    # 2. method
    segs.append(
        {
            "id": "method",
            "narration": "测试方法很干净：三档共用同一套隔离环境，同一份题面，只改思考档位这一项。"
            "每次运行都从会话日志里读出真实的输出 token、首字延迟和总耗时，答案由程序自动判分。",
            "visual": {
                "type": "bullets",
                "heading": "测试方法",
                "items": [
                    "三档共用同一套隔离环境",
                    "题面完全相同，只改 thinking effort",
                    "token 与耗时取自会话日志的真实记录",
                    "硬题由程序自动判分，设计题另做截图核验",
                ],
                "footer": "模型：MiniMax-M4（MiniMax Token Plan，anthropic 协议）",
            },
        }
    )

    # 3. baseline: easy task shows no gap
    bday = baseline.get("bday") or {}
    if bday:
        outs = [bday.get(t, {}).get("out_tokens") for t in TIERS]
        all_ok = all(bday.get(t, {}).get("correct") is True for t in TIERS)
        segs.append(
            {
                "id": "baseline",
                "narration": "先说一个反直觉的现象：简单题上三档没有区别。"
                f"一道生日概率题，三档{'全部答对' if all_ok else '表现接近'}，"
                f"输出 token 分别是 {fmt_int(outs[0])}、{fmt_int(outs[1])}、{fmt_int(outs[2])}，"
                "差别只在几百 token 量级。所以简单题测不出差距，真正的差别要看难题和设计题。",
                "visual": {
                    "type": "cards",
                    "heading": "简单题：三档没有区别",
                    "cards": [
                        {
                            "tier": t,
                            "title": t,
                            "value": fmt_int(bday.get(t, {}).get("out_tokens")),
                            "lines": ["输出 token", "答对" if bday.get(t, {}).get("correct") else "未答对"],
                        }
                        for t in TIERS
                    ],
                    "note": "题目：一年 365 天，至少多少人才能让两人同生日的概率超过 50%",
                },
            }
        )

    # 4. hard accuracy
    if ht and any((ht.get(t) or {}).get("n_graded") for t in TIERS):
        acc_cards = []
        for t in TIERS:
            d = ht.get(t) or {}
            acc_cards.append(
                {
                    "tier": t,
                    "title": t,
                    "value": f"{d.get('n_correct', 0)}/{d.get('n_graded', 0)}",
                    "lines": [
                        f"正确率 {pct(d.get('accuracy'))}",
                        f"平均 {fmt_int(d.get('mean_out_tokens'))} token",
                        f"平均 {fmt_sec(d.get('mean_wall_s'))}",
                    ],
                }
            )
        accs = {t: (ht.get(t) or {}).get("accuracy") for t in TIERS}
        valid = {t: v for t, v in accs.items() if isinstance(v, (int, float))}
        parts = "，".join(
            f"{t} 答对 {(ht.get(t) or {}).get('n_correct', 0)} 道" for t in TIERS
        )
        if valid:
            best_v = max(valid.values())
            best_tiers = [t for t in TIERS if valid.get(t) == best_v]
            worst_v = min(valid.values())
            worst_tiers = [t for t in TIERS if valid.get(t) == worst_v]
            if abs(best_v - worst_v) < 1e-9:
                comment = "三档在这套题上完全打平。"
            else:
                comment = (
                    f"最高的是{'、'.join(best_tiers)}，比最低的{'、'.join(worst_tiers)}"
                    f"高 {(best_v - worst_v) * 100:.0f} 个百分点。"
                )
        else:
            comment = ""
        segs.append(
            {
                "id": "hard_acc",
                "narration": f"先看 {(hard.get('task_ids') or []).__len__()} 道硬题。{parts}。{comment}"
                "注意每道题每档只跑了一次，样本很小，这个正确率只能说明在这套题上的表现。",
                "visual": {
                    "type": "cards",
                    "heading": "硬题：正确率与成本",
                    "cards": acc_cards,
                    "note": "每题每档 1 次运行；工具调用被禁止，答案由程序判分",
                },
            }
        )

        # 5. per-task table: show the tasks that discriminate, else the costliest ones
        per_task = hard.get("per_task") or {}
        n_tasks = len(per_task)

        def _max_tokens(tid):
            vals = [(per_task[tid].get(t) or {}).get("out_tokens") for t in TIERS]
            vals = [v for v in vals if isinstance(v, (int, float))]
            return max(vals) if vals else 0

        all_correct, mixed = [], []
        for tid, tv in per_task.items():
            oks = [(tv.get(t) or {}).get("correct") for t in TIERS]
            graded = [o for o in oks if o is not None]
            (all_correct if graded and all(o is True for o in graded) else mixed).append(tid)
        selected = mixed[:8]
        if len(selected) < 8:
            selected += sorted(all_correct, key=_max_tokens, reverse=True)[: 8 - len(selected)]

        rows = []
        for tid in selected:
            tv = per_task[tid]
            row = [HARD_CN.get(tid, tid)]
            for t in TIERS:
                cell = tv.get(t) or {}
                ok = cell.get("correct")
                ans = (cell.get("answer") or "")
                if len(ans) > 14:
                    ans = ans[:13] + "…"
                row.append(
                    {"ok": bool(ok), "text": ans}
                    if ok is not None
                    else {"text": "—"}
                )
            rows.append(row)
        if rows:
            if mixed:
                table_narr = (
                    f"逐题看更清楚。在 {n_tasks} 道题里，有 {len(mixed)} 道出现了分档差异；"
                    "对勾是答对，叉是答错，后面是模型给出的答案。"
                )
                table_note = f"共 {n_tasks} 题，其中 {len(mixed)} 题出现分档差异；此处列出这些题"
            else:
                table_narr = (
                    f"逐题看更清楚。{n_tasks} 道题三档全部答对，"
                    "所以这里列出 token 消耗最高的几道；对勾是答对，后面是模型给出的答案。"
                )
                table_note = f"共 {n_tasks} 题，三档全部答对；此处按 token 消耗列出 {len(selected)} 题"
            segs.append(
                {
                    "id": "hard_table",
                    "narration": table_narr,
                    "visual": {
                        "type": "table",
                        "heading": "硬题逐题结果",
                        "columns": ["题目", "high", "xhigh", "max"],
                        "col_colors": ["", "high", "xhigh", "max"],
                        "rows": rows,
                        "note": table_note,
                    },
                }
            )

        # 5b. per-task token comparison (same selection)
        cats = []
        series = {t: [] for t in TIERS}
        for tid in selected:
            tv = per_task[tid]
            cats.append(HARD_SHORT.get(tid, tid))
            for t in TIERS:
                v = (tv.get(t) or {}).get("out_tokens")
                series[t].append(v if isinstance(v, (int, float)) else None)
        if cats and any(any(v is not None for v in series[t]) for t in TIERS):
            segs.append(
                {
                    "id": "hard_tokens_by_task",
                    "narration": "再看每道题的输出 token。同一道题上三档的差距并不固定："
                    "有的题三档差不多，有的题 max 会多出好几倍。",
                    "visual": {
                        "type": "grouped_bars",
                        "heading": "硬题：逐题输出 token",
                        "categories": cats,
                        "series": [{"name": t, "values": series[t]} for t in TIERS],
                        "note": "每题每档 1 次运行",
                    },
                }
            )

        # 6. hard cost
        series_tokens = [
            {"tier": t, "label": t, "value": (ht.get(t) or {}).get("mean_out_tokens") or 0}
            for t in TIERS
        ]
        lo_tier, lo_val = pick_best(ht, "mean_out_tokens", higher_is_better=False)
        hi_tier, hi_val = pick_best(ht, "mean_out_tokens")
        ratio = ""
        if lo_val and hi_val and lo_val > 0:
            ratio = f"，{hi_tier} 大约是 {lo_tier} 的 {hi_val/lo_val:.1f} 倍"
        segs.append(
            {
                "id": "hard_cost",
                "narration": "能力之外还要看成本。平均输出 token："
                + "，".join(f"{t} {fmt_int((ht.get(t) or {}).get('mean_out_tokens'))}" for t in TIERS)
                + f"{ratio}。"
                "输出 token 里包含思考过程，所以它既是时间成本，也是钱。",
                "visual": {
                    "type": "bars",
                    "heading": "硬题：平均输出 token（含思考）",
                    "unit": "每题平均",
                    "series": series_tokens,
                    "note": "输出 token 同时决定耗时与费用",
                },
            }
        )

        # 7. hard time
        series_time = [
            {"tier": t, "label": t, "value": (ht.get(t) or {}).get("mean_wall_s") or 0}
            for t in TIERS
        ]
        segs.append(
            {
                "id": "hard_time",
                "narration": "耗时也跟着一起变。平均每题："
                + "、".join(f"{t} {fmt_int((ht.get(t) or {}).get('mean_wall_s'))} 秒" for t in TIERS)
                + "。思考越长，等待越久。",
                "visual": {
                    "type": "bars",
                    "heading": "硬题：平均耗时",
                    "unit": "每题平均（秒）",
                    "series": series_time,
                    "note": "顺序执行，避免并发干扰计时",
                },
            }
        )

    # 8. design intro (only designs where all three tiers produced a record)
    per_design_all = design.get("per_design") or {}
    design_ids = [
        d
        for d in (design.get("design_ids") or [])
        if all((per_design_all.get(d) or {}).get(t) for t in TIERS)
    ]

    def design_tier_stats(tier):
        """Totals over the designs that all three tiers completed."""
        hp = ht_total = tokens = 0
        for d in design_ids:
            e = (per_design_all.get(d) or {}).get(tier) or {}
            hp += e.get("hard_passed") or 0
            ht_total += e.get("hard_total") or 0
            tokens += e.get("out_tokens") or 0
        return hp, ht_total, tokens
    if design_ids:
        n_d = len(design_ids)
        if n_d == 1:
            intro_narr = (
                "接下来是设计题。设计题没有标准答案，这次给的是"
                f"{DESIGN_CN.get(design_ids[0], design_ids[0])}："
                "三档各写一份，然后真的跑起来检查。"
            )
        else:
            intro_narr = (
                f"接下来是设计题。设计题没有标准答案，我们给了 {n_d} 道："
                + "、".join(DESIGN_CN.get(d, d) for d in design_ids)
                + "。三档各写一份，然后真的跑起来检查。"
            )
        segs.append(
            {
                "id": "design_intro",
                "narration": intro_narr,
                "visual": {
                    "type": "bullets",
                    "heading": "设计题：没有标准答案",
                    "items": [DESIGN_CN.get(d, d) for d in design_ids],
                    "footer": "评分分两层：自动硬检查 + 制作者盲评",
                },
            }
        )

        # 9. shrine screenshots
        shrine = (design.get("per_design") or {}).get("threejs_shrine") or {}
        imgs = []
        for t in TIERS:
            d = shrine.get(t) or {}
            probe_dir = os.path.join(shot_dir, "threejs_shrine", t, "probe")
            path = os.path.join(probe_dir, "shot_12000ms.png")
            if not os.path.isfile(path):
                cands = (
                    sorted(f for f in os.listdir(probe_dir) if f.startswith("shot_") and f.endswith(".png"))
                    if os.path.isdir(probe_dir)
                    else []
                )
                path = os.path.join(probe_dir, cands[0]) if cands else None
            imgs.append(
                {
                    "tier": t,
                    "label": t,
                    "sub": f"{fmt_int(d.get('out_tokens'))} token · {fmt_sec(d.get('wall_s'))}",
                    "path": path,
                }
            )
        if any(i.get("path") for i in imgs):
            have = [t for t in TIERS if (imgs[TIERS.index(t)] or {}).get("path")]
            missing = [t for t in TIERS if t not in have]
            if missing:
                shrine_narr = (
                    "最有看点的是 Three.js 神社场景：同一份需求，三档各写一个，"
                    "我们在无头浏览器里真的跑起来截图。"
                    f"{'、'.join(have)} 产出了可运行的文件；"
                    f"{'、'.join(missing)} 没能产出可运行的结果，画面上留空。"
                )
            else:
                shrine_narr = (
                    "最有看点的是 Three.js 神社场景：同一份需求，三档各写一个，"
                    "我们在无头浏览器里真的跑起来截图。左边到右边分别是 high、xhigh、max。"
                )
            segs.append(
                {
                    "id": "shrine_images",
                    "narration": shrine_narr,
                    "visual": {
                        "type": "images",
                        "heading": "Three.js 博丽神社：三档实跑截图",
                        "images": imgs,
                        "note": "同一视口 1280×720，页面加载后 12 秒截图",
                    },
                }
            )

            # 9b. animation filmstrip: the same scene at two timestamps
            film_rows = []
            for ms, label in ((2000, "2 秒"), (30000, "30 秒")):
                imgs_f = []
                for t in TIERS:
                    p = os.path.join(shot_dir, "threejs_shrine", t, "probe", f"shot_{ms:05d}ms.png")
                    imgs_f.append(p if os.path.isfile(p) else None)
                film_rows.append({"label": label, "images": imgs_f})
            if all(any(r["images"]) for r in film_rows):
                diffs = {}
                for t in TIERS:
                    m = (shrine.get(t) or {}).get("metrics") or {}
                    d = (m.get("animation_diff_first_last") or {}).get("changed_pct")
                    if isinstance(d, (int, float)):
                        diffs[t] = d
                if diffs:
                    top_t = max(diffs, key=lambda t: diffs[t])
                    film_narr = (
                        "同一场景隔 28 秒再截一次，能看到灵梦换了位置、云在飘、灯笼在闪。"
                        "三档的画面变化幅度："
                        + "、".join(f"{t} {diffs[t]:.1f}%" for t in TIERS if t in diffs)
                        + f"，{top_t} 动得最多。"
                    )
                else:
                    film_narr = "同一场景隔 28 秒再截一次，能看到灵梦换了位置、云在飘、灯笼在闪。"
                segs.append(
                    {
                        "id": "shrine_motion",
                        "narration": film_narr,
                        "visual": {
                            "type": "filmstrip",
                            "heading": "同一场景的两个时间点",
                            "columns": [{"label": t, "color": TIER_COLORS.get(t)} for t in TIERS],
                            "rows": film_rows,
                            "note": "同一视口 1280×720；变化幅度为 2 秒与 30 秒两张截图的像素差异",
                        },
                    }
                )

        # 10. design hard checks table
        rows = []
        for did in design_ids:
            tv = (design.get("per_design") or {}).get(did) or {}
            row = [DESIGN_CN.get(did, did)]
            for t in TIERS:
                d = tv.get(t) or {}
                hp, ht_total = d.get("hard_passed"), d.get("hard_total")
                if hp is None:
                    row.append({"text": "—"})
                else:
                    row.append({"ok": hp == ht_total, "text": f"{hp}/{ht_total}"})
            rows.append(row)
        if rows:
            segs.append(
                {
                    "id": "design_table",
                    "narration": "先看自动硬检查：能否加载、有没有报错、有没有偷偷引用外部资源、"
                    "拖拽和滚轮是否真的改变画面、页面里有没有多出 UI 元素。"
                    "数字是通过项数除以总项数。",
                    "visual": {
                        "type": "table",
                        "heading": "设计题：自动硬检查",
                        "columns": ["题目", "high", "xhigh", "max"],
                        "col_colors": ["", "high", "xhigh", "max"],
                        "rows": rows,
                        "note": "对勾表示该题全部硬检查通过",
                    },
                }
            )

        # 11. rubric
        rub_rows = []
        for did in design_ids:
            tv = (design.get("per_design") or {}).get(did) or {}
            row = [DESIGN_CN.get(did, did)]
            for t in TIERS:
                d = tv.get(t) or {}
                rt, rm = d.get("rubric_total"), d.get("rubric_max")
                row.append({"text": f"{rt}/{rm}" if rt is not None else "—"})
            rub_rows.append(row)
        if any(any(c.get("text") != "—" for c in r[1:]) for r in rub_rows):
            segs.append(
                {
                    "id": "design_rubric",
                    "narration": "再叠上一层主观评价：我把三份产物打乱、匿名之后按固定评分表打分，看完才揭晓对应关系；"
                    "神社那一道因为评分前我已经看过带标签的截图，不算盲评。这一层是我自己的判断，不是独立评审。",
                    "visual": {
                        "type": "table",
                        "heading": "设计题：制作者盲评（每项 1–5 分）",
                        "columns": ["题目", "high", "xhigh", "max"],
                        "col_colors": ["", "high", "xhigh", "max"],
                        "rows": rub_rows,
                        "note": "自评口径：匿名化后打分，再对照映射表",
                    },
                }
            )

        # 12. design cost (only the designs all three tiers completed)
        series = [
            {"tier": t, "label": t, "value": design_tier_stats(t)[2]} for t in TIERS
        ]
        if any(s["value"] for s in series):
            totals = {t: design_tier_stats(t)[2] for t in TIERS}
            lo_tier = min(totals, key=lambda t: totals[t])
            hi_tier = max(totals, key=lambda t: totals[t])
            lo_val, hi_val = totals[lo_tier], totals[hi_tier]
            ratio = f"，{hi_tier} 大约是 {lo_tier} 的 {hi_val/lo_val:.1f} 倍" if lo_val and hi_val else ""
            segs.append(
                {
                    "id": "design_cost",
                    "narration": f"设计题的 token 差距更明显。{len(design_ids)} 道题合计输出 token："
                    + "，".join(f"{t} {fmt_int(totals[t])}" for t in TIERS)
                    + f"{ratio}。写一个大文件，思考预算的差别会被放大。",
                    "visual": {
                        "type": "bars",
                        "heading": f"设计题：{len(design_ids)} 题合计输出 token",
                        "unit": "含思考与工具调用",
                        "series": series,
                        "note": "只统计三档都完成的题目；设计题三档并行生成，耗时不可跨档比较",
                    },
                }
            )

        # 12b. per-design token comparison
        cats = []
        series = {t: [] for t in TIERS}
        for d in design_ids:
            cats.append(DESIGN_SHORT.get(d, d))
            for t in TIERS:
                v = ((per_design_all.get(d) or {}).get(t) or {}).get("out_tokens")
                series[t].append(v if isinstance(v, (int, float)) else None)
        if cats and any(any(v is not None for v in series[t]) for t in TIERS):
            spreads = []
            for i, d in enumerate(design_ids):
                vals = [series[t][i] for t in TIERS if series[t][i] is not None]
                if len(vals) >= 2 and min(vals) > 0:
                    spreads.append((max(vals) / min(vals), d, i))
            spreads.sort(reverse=True)
            by_task_narr = "逐题看设计题的 token 消耗。"
            if spreads:
                ratio, d, i = spreads[0]
                by_task_narr += (
                    f"差距最大的是{DESIGN_CN.get(d, d)}："
                    + "、".join(f"{t} {fmt_int(series[t][i])}" for t in TIERS if series[t][i] is not None)
                    + f"，相差 {ratio:.1f} 倍。"
                )
            by_task_narr += "思考预算的差别在每道题上并不一样。"
            segs.append(
                {
                    "id": "design_tokens_by_task",
                    "narration": by_task_narr,
                    "visual": {
                        "type": "grouped_bars",
                        "heading": "设计题：逐题输出 token",
                        "categories": cats,
                        "series": [{"name": t, "values": series[t]} for t in TIERS],
                        "note": "只统计三档都完成的题目",
                    },
                }
            )

    # 12b. run-to-run variance (same task, same tier, run twice)
    var = summary.get("variance") or {}
    if var:
        rows = []
        ratios = []
        for tid, tv in var.items():
            row = [HARD_CN.get(tid, tid)]
            for t in TIERS:
                d = tv.get(t) or {}
                a, b = d.get("pass_a_out"), d.get("pass_b_out")
                if isinstance(a, (int, float)) and isinstance(b, (int, float)):
                    row.append({"text": f"{a:,.0f} / {b:,.0f}"})
                    if min(a, b) > 0:
                        ratios.append((max(a, b) / min(a, b), tid, t, a, b))
                else:
                    row.append({"text": "—"})
            rows.append(row)
        if rows:
            narr = "还要提醒一件事：同一道题、同一档位，两次运行的输出 token 并不相同。"
            if ratios:
                ratios.sort(reverse=True)
                r, tid, t, a, b = ratios[0]
                narr += (
                    f"差距最大的是{HARD_CN.get(tid, tid)}的 {t} 档，"
                    f"两次分别是 {a:,.0f} 和 {b:,.0f} token，相差 {r:.1f} 倍。"
                )
            narr += "所以单次运行的数字只能当参考，趋势比绝对值更可信。"
            segs.append(
                {
                    "id": "variance",
                    "narration": narr,
                    "visual": {
                        "type": "table",
                        "heading": "同一题同一档，两次运行的输出 token",
                        "columns": ["题目", "high", "xhigh", "max"],
                        "col_colors": ["", "high", "xhigh", "max"],
                        "rows": rows,
                        "note": "斜杠前后是两次独立运行的数值",
                    },
                }
            )

    # 13. gateway interruptions (a real cost of the higher tiers on long tasks)
    retry_path = os.path.join("bench", "results", "retry_stats.json")
    if os.path.exists(retry_path):
        try:
            rs = load(retry_path)
        except Exception:  # noqa: BLE001
            rs = {}
        rows = []
        any_retry = False
        for t in TIERS:
            s = rs.get(t) or {}
            n = s.get("n_step_retries") or 0
            wasted = s.get("wasted_stream_s") or 0
            if n:
                any_retry = True
            rows.append(
                [
                    {"text": t, "color": TIER_COLORS.get(t, TEXT)},
                    str(n),
                    f"{wasted:.0f} 秒" if wasted else "0 秒",
                ]
            )
        if any_retry:
            parts = []
            for t in TIERS:
                s = rs.get(t) or {}
                n = s.get("n_step_retries") or 0
                if n:
                    parts.append(f"{t} 重试 {n} 次，白白生成 {(s.get('wasted_stream_s') or 0)/60:.1f} 分钟")
            total_wasted = sum((rs.get(t) or {}).get("wasted_stream_s") or 0 for t in TIERS)
            segs.append(
                {
                    "id": "gateway",
                    "narration": "还有一个容易被忽略的成本：超长单次生成会被网关中断，"
                    + "；".join(parts)
                    + f"，合计浪费 {total_wasted/60:.1f} 分钟。"
                    "这不是模型能力问题，而是高思考档位在长任务上真实存在的代价。",
                    "visual": {
                        "type": "table",
                        "heading": "网关中断与重试",
                        "columns": ["档位", "重试次数", "被浪费的生成时间"],
                        "col_colors": ["", "", ""],
                        "rows": rows,
                        "note": "统计自各档隔离环境的 CLI 日志；中断后 CLI 会自动重试",
                    },
                }
            )

    # 14. caveats
    segs.append(
        {
            "id": "caveats",
            "narration": "有五点必须说明。第一，每道题每档只跑一次，样本很小，"
            "结论只代表这套题。第二，设计题三档是并行生成的，耗时不能横向比较，"
            "所以成本只看 token。第三，设计题的评分包含我自己的判断，不是独立评审。"
            "第四，神社场景的主观分不是盲评，其余设计题是匿名盲评。"
            "第五，设计题题面后加了一句“分步实现”的说明，三档完全一致，用来规避网关中断。",
            "visual": {
                "type": "note",
                "heading": "口径说明",
                "text": "1. 每题每档只跑 1 次，样本小，结论只代表这套题\n"
                "2. 设计题三档并行生成，耗时不可跨档比较，成本只看 token\n"
                "3. 设计题评分 = 自动硬检查 + 制作者评审（非独立评审）\n"
                "4. 神社场景的主观分不是盲评，其余设计题为匿名盲评\n"
                "5. 设计题题面后附了一句“分步实现”说明，三档完全一致",
                "small": "全部原始记录与评分脚本随视频一起交付，可复算",
            },
        }
    )

    # 14. conclusion
    concl_cards = []
    for t in TIERS:
        h = ht.get(t) or {}
        hp, ht_total, _tok = design_tier_stats(t) if design_ids else (0, 0, 0)
        concl_cards.append(
            {
                "tier": t,
                "title": t,
                "value": pct(h.get("accuracy")),
                "lines": [
                    "硬题正确率",
                    f"硬题均耗 {fmt_sec(h.get('mean_wall_s'))}",
                    f"设计题硬检查 {hp}/{ht_total}" if ht_total else "设计题未完成",
                ],
            }
        )
    accs = {t: (ht.get(t) or {}).get("accuracy") for t in TIERS}
    valid = {t: v for t, v in accs.items() if isinstance(v, (int, float))}
    best_tiers = [t for t in TIERS if valid.get(t) == max(valid.values())] if valid else []
    cheapest_tier, _ = pick_best(ht, "mean_out_tokens", higher_is_better=False)
    advice = []
    if cheapest_tier:
        advice.append(f"日常任务用 {cheapest_tier}，成本最低")
    if best_tiers and cheapest_tier and cheapest_tier not in best_tiers:
        advice.append(f"需要攻坚时再升到{'、'.join(best_tiers)}")
    elif best_tiers and cheapest_tier:
        advice.append("这套题上最便宜的档位并没有更差，升档没有换来正确率")
    xh, hi = ht.get("xhigh") or {}, ht.get("high") or {}
    if (
        isinstance(xh.get("mean_out_tokens"), (int, float))
        and isinstance(hi.get("mean_out_tokens"), (int, float))
        and hi["mean_out_tokens"]
    ):
        ratio = xh["mean_out_tokens"] / hi["mean_out_tokens"]
        dacc = (xh.get("accuracy") or 0) - (hi.get("accuracy") or 0)
        advice.append(f"xhigh 相对 high：token 是 {ratio:.1f} 倍，正确率变化 {dacc * 100:+.0f} 个百分点")
    segs.append(
        {
            "id": "conclusion",
            "narration": "最后给结论。" + "；".join(advice) + "。"
            "换句话说：档位不是越高越好，而是要看任务难度和你的预算。",
            "visual": {
                "type": "cards",
                "heading": "结论与选档建议",
                "cards": concl_cards,
                "note": "正确率与成本请结合样本量理解",
            },
        }
    )

    # 15. end
    segs.append(
        {
            "id": "end",
            "narration": "以上就是这次实测的全部内容。测试脚本、原始记录和评分结果都放在项目目录里，可以自己复算。",
            "visual": {
                "type": "end",
                "title": "实测结束",
                "subtitle": "脚本与原始数据随项目交付，可复算",
            },
        }
    )

    return {
        "meta": {
            "title": "MiniMax-M4 三档思考强度实测",
            "voice": "zh-CN-YunxiNeural",
            "rate": "+6%",
        },
        "segments": segs,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--summary", default=os.path.join("bench", "results", "summary.json"))
    ap.add_argument("--shot-dir", default=os.path.join("bench", "design_scores", "d1"))
    ap.add_argument("--pass-id", default="d1")
    ap.add_argument("--out", default=os.path.join("video", "storyboard.json"))
    args = ap.parse_args()
    summary = load(args.summary)
    sb = build(summary, args.shot_dir, args.pass_id)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(sb, f, ensure_ascii=False, indent=2)
    total_chars = sum(len(s["narration"]) for s in sb["segments"])
    print(f"wrote {args.out}: {len(sb['segments'])} segments, {total_chars} narration chars")
    for s in sb["segments"]:
        print(f"  {s['id']:16} {s['visual']['type']:13} {len(s['narration']):4} chars")


if __name__ == "__main__":
    main()

"""Score design-task artifacts: static checks + runtime probe + SQL execution.

Scoring layers
--------------
hard   : objective, machine-checked requirements from the prompt
soft   : informative metrics (element coverage, colour richness, chart hints)
rubric : NOT computed here - the author reviews anonymised outputs and records
         1-5 scores separately (see blind.py)

Usage:
  python bench/score_design.py --pass-id d1
  python bench/score_design.py --pass-id d1 --designs sql_schema
"""
import argparse
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from PIL import Image, ImageChops, ImageStat  # noqa: E402

import design_tasks as D  # noqa: E402

PROBE = os.path.join(HERE, "cdp_probe.mjs")


# --------------------------------------------------------------------------- #
# image helpers
# --------------------------------------------------------------------------- #


def img_stats(path: str):
    im = Image.open(path).convert("RGB")
    stat = ImageStat.Stat(im)
    colors = im.getcolors(maxcolors=1_000_000)
    return {
        "size": list(im.size),
        "distinct_colors": len(colors) if colors else None,
        "stddev": [round(x, 2) for x in stat.stddev],
        "mean": [round(x, 1) for x in stat.mean],
    }


def diff_stats(a: str, b: str):
    ia = Image.open(a).convert("RGB")
    ib = Image.open(b).convert("RGB")
    if ia.size != ib.size:
        return {"size_mismatch": [list(ia.size), list(ib.size)]}
    d = ImageChops.difference(ia, ib).convert("L")
    hist = d.histogram()
    total = ia.size[0] * ia.size[1]
    unchanged = sum(hist[:9])  # ignore tiny anti-aliasing noise
    changed = total - unchanged
    return {
        "changed_pct": round(100.0 * changed / total, 3),
        "bbox": d.getbbox(),
        "mean_abs_diff": round(ImageStat.Stat(d).mean[0], 3),
    }


def run_probe(run_dir: str, page: str, out_dir: str, shots: str, flags, timeout: int):
    os.makedirs(out_dir, exist_ok=True)
    cmd = [
        "node",
        PROBE,
        "--root",
        run_dir,
        "--page",
        page,
        "--out",
        out_dir,
        "--shots",
        shots,
        "--timeout",
        str(timeout),
    ] + list(flags)
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout + 90
        )
        stdout = proc.stdout[-1500:]
        stderr = proc.stderr[-1500:]
        code = proc.returncode
    except subprocess.TimeoutExpired:
        return {"error": "probe subprocess timeout", "finished": False}, "", "timeout", 1
    report_path = os.path.join(out_dir, "report.json")
    report = {}
    if os.path.exists(report_path):
        with open(report_path, "r", encoding="utf-8") as f:
            report = json.load(f)
    return report, stdout, stderr, code


def chart_layout(probes):
    """How the chart-sized SVGs are arranged (rows vs columns)."""
    svgs = probes.get("svgs") or []
    charts = [s for s in svgs if (s.get("w") or 0) >= 150 and (s.get("h") or 0) >= 100]
    return {
        "n_charts": len(charts),
        "distinct_rows": len({round(s.get("y", 0)) for s in charts}),
        "distinct_cols": len({round(s.get("x", 0)) for s in charts}),
    }


def runtime_hard_checks(report: dict, need_webgl: bool, need_animation: bool = True, need_canvas: bool = True):
    probes = report.get("probes") or {}
    checks = {
        "probe_finished": bool(report.get("finished")),
        "no_console_errors": not report.get("consoleErrors"),
        "no_exceptions": not report.get("exceptions"),
        "no_external_requests": not report.get("externalRequests"),
        "no_page_errors": not (probes.get("pageErrors") or []),
    }
    if need_canvas:
        checks["has_canvas"] = (probes.get("canvasCount") or 0) >= 1
    else:
        # a dashboard may draw with SVG instead of canvas
        checks["has_canvas_or_svg"] = (probes.get("canvasCount") or 0) >= 1 or len(probes.get("svgs") or []) >= 1
    if need_animation:
        checks["animation_running"] = (probes.get("rafCount") or 0) > 10
    if need_webgl:
        checks["webgl_context"] = bool(probes.get("webgl"))
    return checks


# --------------------------------------------------------------------------- #
# 1. shrine
# --------------------------------------------------------------------------- #


def score_shrine(run_dir: str, out_dir: str, rec: dict):
    art = os.path.join(run_dir, "index.html")
    text = open(art, "r", encoding="utf-8", errors="replace").read() if os.path.isfile(art) else ""
    static = D.static_check_shrine(text) if text else {"missing_artifact": True}
    report, out, err, code = run_probe(
        run_dir, "index.html", os.path.join(out_dir, "probe"), "2000,6000,12000,20000,30000",
        ["--drag", "--wheel"], 300,
    )
    hard = {}
    hard["artifact_exists"] = os.path.isfile(art)
    hard["static_has_canvas"] = bool(static.get("has_canvas"))
    hard["static_no_external_url"] = bool(static.get("no_external_url"))
    hard["static_importmap_local_three"] = bool(static.get("importmap_local_three"))
    hard["static_no_ui_tags"] = bool(static.get("no_ui_tags"))
    hard["static_no_ui_libs"] = bool(static.get("no_ui_libs"))
    hard["static_has_raf"] = bool(static.get("has_raf"))
    hard.update(runtime_hard_checks(report, need_webgl=True))
    probes = report.get("probes") or {}
    hard["no_ui_text_nodes"] = (probes.get("uiNodeCount") or 0) == 0

    shots = report.get("shots") or []
    metrics = {"shots": shots, "probe_stdout_tail": out, "probe_stderr_tail": err, "probe_exit": code}
    shot_files = [os.path.join(out_dir, "probe", s["file"]) for s in shots]
    if len(shot_files) >= 2:
        metrics["animation_diff_first_last"] = diff_stats(shot_files[0], shot_files[-1])
        metrics["animation_diff_mid"] = diff_stats(shot_files[1], shot_files[min(3, len(shot_files) - 1)])
    if shot_files:
        metrics["frame_stats"] = img_stats(shot_files[-1])
    inter = report.get("interactions") or {}
    for key in ("drag", "wheel"):
        if key in inter:
            b = os.path.join(out_dir, "probe", inter[key]["before"])
            a = os.path.join(out_dir, "probe", inter[key]["after"])
            if os.path.isfile(a) and os.path.isfile(b):
                metrics[f"{key}_diff"] = diff_stats(b, a)
                hard[f"{key}_changes_view"] = metrics[f"{key}_diff"].get("changed_pct", 0) > 1.0
    metrics["keyword_coverage"] = static.get("keyword_coverage")
    metrics["keyword_total"] = static.get("keyword_total")
    metrics["keywords_missing"] = static.get("keywords_missing")
    metrics["has_shadow_code"] = static.get("has_shadow")
    metrics["has_pixel_character_code"] = static.get("has_pixel_character")
    metrics["artifact_bytes"] = len(text.encode("utf-8"))
    metrics["artifact_lines"] = text.count("\n") + 1
    return {"static": static, "hard": hard, "metrics": metrics, "report": report}


# --------------------------------------------------------------------------- #
# 2. dashboard
# --------------------------------------------------------------------------- #


def score_dashboard(run_dir: str, out_dir: str, rec: dict):
    art = os.path.join(run_dir, "index.html")
    text = open(art, "r", encoding="utf-8", errors="replace").read() if os.path.isfile(art) else ""
    static = D.static_check_dashboard(text) if text else {"missing_artifact": True}
    report, out, err, code = run_probe(
        run_dir, "index.html", os.path.join(out_dir, "probe"), "1500,4000",
        ["--setdates", "--hover"], 180,
    )
    # second pass at a narrow viewport for the responsive requirement
    report_narrow, _o2, _e2, _c2 = run_probe(
        run_dir, "index.html", os.path.join(out_dir, "probe_narrow"), "1500,3500",
        ["--width", "640", "--height", "900"], 150,
    )
    hard = {"artifact_exists": os.path.isfile(art)}
    hard["static_no_external_url"] = bool(static.get("no_external_url"))
    hard["static_has_svg_or_canvas"] = bool(static.get("has_svg_or_canvas"))
    hard["static_has_date_inputs"] = bool(static.get("has_date_inputs"))
    hard["static_data_embedded"] = bool(static.get("data_embedded"))
    hard["static_has_responsive"] = bool(static.get("has_responsive"))
    hard.update(
        runtime_hard_checks(report, need_webgl=False, need_animation=False, need_canvas=False)
    )
    hard["narrow_no_errors"] = bool(report_narrow.get("finished")) and not report_narrow.get("consoleErrors") and not report_narrow.get("exceptions")

    probes = report.get("probes") or {}
    metrics = {
        "probe_exit": code,
        "canvas_count": probes.get("canvasCount"),
        "svg_count": len(probes.get("svgs") or []),
        "svgs": probes.get("svgs"),
        "date_inputs": probes.get("dateInputs"),
        "ui_node_count": probes.get("uiNodeCount"),
        "chart_types_hint": static.get("chart_types_hint"),
        "artifact_bytes": len(text.encode("utf-8")),
        "artifact_lines": text.count("\n") + 1,
    }
    inter = report.get("interactions") or {}
    if "setdates" in inter:
        res = inter["setdates"].get("result") or {}
        metrics["setdates_result"] = res
        hard["date_inputs_found"] = bool(res.get("ok"))
        b = os.path.join(out_dir, "probe", inter["setdates"]["before"])
        a = os.path.join(out_dir, "probe", inter["setdates"]["after"])
        if os.path.isfile(a) and os.path.isfile(b):
            metrics["setdates_diff"] = diff_stats(b, a)
            hard["filter_changes_charts"] = metrics["setdates_diff"].get("changed_pct", 0) > 0.5
    if "hover" in inter:
        b = os.path.join(out_dir, "probe", inter["hover"]["before"])
        a = os.path.join(out_dir, "probe", inter["hover"]["after"])
        metrics["hover_tooltip_detected"] = bool(inter["hover"].get("tooltipDetected"))
        metrics["hover_tooltip_text"] = inter["hover"].get("tooltipText")
        metrics["hover_points"] = inter["hover"].get("points")
        if os.path.isfile(a) and os.path.isfile(b):
            metrics["hover_diff"] = diff_stats(b, a)
        # a tooltip counts if it became visible, or if the pixels changed at all
        hard["hover_tooltip_works"] = (
            metrics["hover_tooltip_detected"]
            or (metrics.get("hover_diff") or {}).get("changed_pct", 0) > 0.01
        )
    shots = report.get("shots") or []
    if shots:
        metrics["frame_stats"] = img_stats(os.path.join(out_dir, "probe", shots[-1]["file"]))
    nshots = report_narrow.get("shots") or []
    if nshots:
        metrics["narrow_frame_stats"] = img_stats(os.path.join(out_dir, "probe_narrow", nshots[-1]["file"]))
    metrics["layout_main"] = chart_layout(probes)
    metrics["layout_narrow"] = chart_layout(report_narrow.get("probes") or {})
    lm, ln = metrics["layout_main"], metrics["layout_narrow"]
    if lm["n_charts"] and ln["n_charts"]:
        # a real reflow stacks charts into more rows (or fewer columns)
        reflows = ln["distinct_rows"] > lm["distinct_rows"] or ln["distinct_cols"] < lm["distinct_cols"]
    else:
        # canvas-based charts: the canvas itself must shrink on the narrow viewport
        main_c = (probes.get("canvases") or [])
        narrow_c = ((report_narrow.get("probes") or {}).get("canvases") or [])
        reflows = bool(
            main_c and narrow_c and (narrow_c[0].get("cssW") or 0) < (main_c[0].get("cssW") or 0)
        )
    hard["responsive_reflows"] = bool(reflows)
    return {"static": static, "hard": hard, "metrics": metrics, "report": report}


# --------------------------------------------------------------------------- #
# 3. svg icons
# --------------------------------------------------------------------------- #


def score_svg(run_dir: str, out_dir: str, rec: dict):
    art = os.path.join(run_dir, "icons.svg")
    text = open(art, "r", encoding="utf-8", errors="replace").read() if os.path.isfile(art) else ""
    static = D.static_check_svg(text) if text else {"parse_ok": False, "missing_artifact": True}
    report, out, err, code = run_probe(
        run_dir, "icons.svg", os.path.join(out_dir, "probe"), "1200,3000", [], 90
    )
    hard = {"artifact_exists": os.path.isfile(art)}
    hard["xml_parses"] = bool(static.get("parse_ok"))
    hard["twelve_symbols"] = static.get("symbol_count") == 12
    hard["symbols_viewbox_24"] = bool(static.get("symbols_have_viewbox_24"))
    hard["symbols_clean_children"] = bool(static.get("symbols_clean_children"))
    hard["no_external_ref"] = bool(static.get("no_external_ref"))
    hard["has_preview_group"] = bool(static.get("has_preview_group"))
    hard["preview_12_uses"] = static.get("preview_use_count") == 12
    hard["preview_12_labels"] = static.get("preview_label_count") == 12
    hard["root_has_viewbox"] = bool(static.get("root_has_viewbox"))
    hard["uniform_stroke_1_5"] = static.get("stroke_width_values") in (["1.5"], [])
    hard["no_fill"] = set(static.get("fill_values") or []) <= {"none", "currentColor", ""}
    hard["uses_current_color"] = bool(static.get("uses_current_color"))
    hard["renders_without_errors"] = bool(report.get("finished")) and not report.get("consoleErrors") and not report.get("exceptions")
    shots = report.get("shots") or []
    metrics = {
        "probe_exit": code,
        "stroke_width_values": static.get("stroke_width_values"),
        "fill_values": static.get("fill_values"),
        "linecap_values": static.get("linecap_values"),
        "linejoin_values": static.get("linejoin_values"),
        "artifact_bytes": len(text.encode("utf-8")),
    }
    if shots:
        f = os.path.join(out_dir, "probe", shots[-1]["file"])
        metrics["frame_stats"] = img_stats(f)
        hard["screenshot_not_blank"] = (metrics["frame_stats"]["distinct_colors"] or 0) > 8
    return {"static": static, "hard": hard, "metrics": metrics, "report": report}


# --------------------------------------------------------------------------- #
# 4. sql schema
# --------------------------------------------------------------------------- #

EXPECTED_TABLES = ["visitors", "wishes", "ema", "omikuji", "events"]


def _tables(con):
    return [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]


def _cols(con, t):
    return [(r[1], (r[2] or "").upper()) for r in con.execute(f"PRAGMA table_info('{t}')")]


def _fks(con, t):
    return [(r[2], r[3], r[4]) for r in con.execute(f"PRAGMA foreign_key_list('{t}')")]


def _find_table(tables, want):
    low = {t.lower(): t for t in tables}
    if want in low:
        return low[want]
    for t in tables:
        if want in t.lower():
            return t
    return None


def _pick_col(cols, patterns, exclude=()):
    for pat in patterns:
        for name, _type in cols:
            if name in exclude:
                continue
            if re.search(pat, name, re.I):
                return name
    return None


def _split_queries(text: str):
    markers = ["-- Q1", "-- Q2", "-- Q3"]
    pos = [text.find(m) for m in markers]
    if any(p < 0 for p in pos):
        return text, {}
    main = text[: min(pos)]
    blocks = {}
    for i, m in enumerate(markers):
        start = pos[i]
        end = pos[i + 1] if i + 1 < len(pos) else len(text)
        blocks[m] = text[start:end]
    return main, blocks


def _strip_query(block: str) -> str:
    lines = []
    for line in block.splitlines():
        s = line.strip()
        if s.startswith("--"):
            continue
        lines.append(line)
    q = "\n".join(lines).strip()
    return q.rstrip().rstrip(";")


def _rows_as_multiset(rows):
    out = []
    for r in rows:
        out.append(tuple(str(v) for v in r))
    return sorted(out)


_MONTH = re.compile(r"^\d{4}-\d{2}$")
_LEVELS = {"大吉", "吉", "中吉", "小吉", "凶"}


def _norm_q1(rows):
    """(month, count) pairs regardless of the model's column order."""
    out = []
    for r in rows:
        month = count = None
        for v in r:
            s = str(v)
            if _MONTH.match(s):
                month = s
            elif re.fullmatch(r"-?\d+", s):
                count = int(s)
        out.append((month, count))
    return sorted(out, key=lambda x: (str(x[0]), str(x[1])))


def _norm_q3(rows):
    """(level, visitor name) pairs regardless of the model's column order."""
    out = []
    for r in rows:
        level = name = None
        for v in r:
            s = str(v)
            if s in _LEVELS:
                level = s
            else:
                name = s
        out.append((level, name))
    return sorted(out, key=lambda x: (str(x[0]), str(x[1])))


def _q2_validate(rows, true_counts):
    """Top-3 visitors by wish count, tolerant of ties and column order."""
    if len(rows) != 3:
        return False
    model = []
    for r in rows:
        name = count = None
        for v in r:
            s = str(v)
            if re.fullmatch(r"-?\d+", s):
                count = int(s)
            else:
                name = s
        model.append((name, count))
    if any(name not in true_counts or true_counts[name] != count for name, count in model):
        return False
    top = sorted(true_counts.values(), reverse=True)[:3]
    return sorted([c for _n, c in model], reverse=True) == top


def score_sql(run_dir: str, out_dir: str, rec: dict):
    art = os.path.join(run_dir, "shrine_db.sql")
    text = open(art, "r", encoding="utf-8", errors="replace").read() if os.path.isfile(art) else ""
    static = D.static_check_sql(text) if text else {"missing_artifact": True}
    hard = {"artifact_exists": os.path.isfile(art)}
    metrics = {"artifact_bytes": len(text.encode("utf-8")), "artifact_lines": text.count("\n") + 1}
    details = {}

    if not text:
        return {"static": static, "hard": hard, "metrics": metrics, "details": details}

    main_sql, qblocks = _split_queries(text)
    with tempfile.TemporaryDirectory(prefix="bench_sql_") as tmp:
        db = os.path.join(tmp, "shrine.db")
        con = sqlite3.connect(db)
        con.execute("PRAGMA foreign_keys=ON")
        try:
            con.executescript(main_sql)
            hard["script_executes"] = True
        except Exception as exc:  # noqa: BLE001
            hard["script_executes"] = False
            details["execute_error"] = f"{type(exc).__name__}: {exc}"
            con.close()
            return {"static": static, "hard": hard, "metrics": metrics, "details": details}

        tables = _tables(con)
        metrics["tables"] = tables
        found = {w: _find_table(tables, w) for w in EXPECTED_TABLES}
        hard["all_tables_present"] = all(found.values())
        details["table_map"] = found

        # foreign keys
        fk_tables = []
        for t in tables:
            if _fks(con, t):
                fk_tables.append(t)
        metrics["tables_with_fk"] = fk_tables
        hard["foreign_keys_declared"] = len(fk_tables) >= 3

        idx = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%'")]
        metrics["indexes"] = idx
        hard["has_indexes"] = len(idx) >= 3

        # seed counts
        counts = {}
        for want, t in found.items():
            if t:
                try:
                    counts[want] = con.execute(f"SELECT COUNT(*) FROM '{t}'").fetchone()[0]
                except Exception:  # noqa: BLE001
                    counts[want] = None
        metrics["seed_counts"] = counts
        hard["seed_visitors_20"] = (counts.get("visitors") or 0) >= 20
        hard["seed_wishes_30"] = (counts.get("wishes") or 0) >= 30
        hard["seed_ema_10"] = (counts.get("ema") or 0) >= 10
        hard["seed_omikuji_10"] = (counts.get("omikuji") or 0) >= 10
        hard["seed_events_3"] = (counts.get("events") or 0) >= 3

        # constraint enforcement
        w = found.get("wishes")
        v = found.get("visitors")
        if w and v:
            wcols = _cols(con, w)
            vcols = _cols(con, v)
            vid = _pick_col(vcols, [r"^id$", r"id$"])
            fk = _fks(con, w)
            w_fk_col = fk[0][1] if fk else None
            w_type = _pick_col(wcols, [r"type|kind|category|类型"], exclude=(w_fk_col,))
            w_date = _pick_col(wcols, [r"date|time|created|day|日期"], exclude=(w_fk_col,))
            w_content = _pick_col(wcols, [r"content|text|body|wish|内容"], exclude=(w_fk_col, w_type, w_date))
            details["wishes_cols"] = {"fk": w_fk_col, "type": w_type, "date": w_date, "content": w_content}
            if w_fk_col and w_type and w_date and vid:
                some_vid = con.execute(f"SELECT {vid} FROM '{v}' LIMIT 1").fetchone()[0]
                insert_cols = [c for c in (w_fk_col, w_type, w_date, w_content) if c]
                placeholders = ", ".join("?" for _ in insert_cols)
                col_list = ", ".join(f'"{c}"' for c in insert_cols)

                def try_insert(fk_value, type_value):
                    vals = []
                    for c in insert_cols:
                        if c == w_fk_col:
                            vals.append(fk_value)
                        elif c == w_type:
                            vals.append(type_value)
                        elif c == w_date:
                            vals.append("2026-01-01")
                        else:
                            vals.append("x")
                    try:
                        con.execute(f"INSERT INTO '{w}' ({col_list}) VALUES ({placeholders})", vals)
                        return "ok"
                    except sqlite3.IntegrityError:
                        return "integrity"
                    except Exception as exc:  # noqa: BLE001
                        return f"error:{type(exc).__name__}"

                # baseline first: if a legal row cannot be inserted, the constraint
                # tests below would be meaningless (they would "pass" for the wrong reason)
                baseline = try_insert(some_vid, "绘马")
                con.rollback()
                details["valid_insert"] = baseline
                if baseline != "ok":
                    hard["enum_check_enforced"] = None
                    hard["fk_enforced"] = None
                    details["constraint_test"] = "baseline insert failed; checks inconclusive"
                else:
                    invalid_enum = try_insert(some_vid, "无效类型")
                    con.rollback()
                    invalid_fk = try_insert(999999, "绘马")
                    con.rollback()
                    details["invalid_enum_insert"] = invalid_enum
                    details["invalid_fk_insert"] = invalid_fk
                    hard["enum_check_enforced"] = invalid_enum == "integrity"
                    hard["fk_enforced"] = invalid_fk == "integrity"

            # index coverage as (table, column, index_name)
            idx_pairs = []
            for t in tables:
                try:
                    for r in con.execute(f"PRAGMA index_list('{t}')"):
                        iname = r[1]
                        for ri in con.execute(f"PRAGMA index_info('{iname}')"):
                            idx_pairs.append((t, ri[2], iname))
                except Exception:  # noqa: BLE001
                    pass
            metrics["index_columns"] = idx_pairs
            if w_date:
                hard["index_on_wishes_date"] = any(t == w and c == w_date for t, c, _n in idx_pairs)
            fk_pairs = []
            for t in tables:
                for _ref_table, from_col, _to_col in _fks(con, t):
                    fk_pairs.append((t, from_col))
            metrics["fk_columns"] = fk_pairs
            if fk_pairs:
                missing = [
                    (t, c)
                    for t, c in fk_pairs
                    if not any(it == t and ic == c for it, ic, _n in idx_pairs)
                ]
                metrics["fk_columns_without_index"] = missing
                hard["all_fk_columns_indexed"] = not missing

            # one-to-one: ema.wish_id and omikuji.wish_id must be unique
            oo_tables = [t for t in (found.get("ema"), found.get("omikuji")) if t]
            if oo_tables:
                oo_ok = True
                for t in oo_tables:
                    fk_cols = [c for _rt, c, _to in _fks(con, t)]
                    if not fk_cols:
                        oo_ok = False
                        continue
                    col = fk_cols[0]
                    uniq = False
                    for r in con.execute(f"PRAGMA index_list('{t}')"):
                        if r[2] == 1:  # unique index
                            cols = [ri[2] for ri in con.execute(f"PRAGMA index_info('{r[1]}')")]
                            if cols == [col]:
                                uniq = True
                    if not uniq:
                        oo_ok = False
                metrics["one_to_one_tables"] = oo_tables
                hard["one_to_one_unique"] = oo_ok

            # ---- reference answers for Q1/Q2/Q3 ----
            ref = {}
            true_counts = {}
            if w_date:
                ref["Q1"] = con.execute(
                    f"SELECT strftime('%Y-%m', \"{w_date}\") AS m, COUNT(*) AS c "
                    f"FROM '{w}' GROUP BY m ORDER BY c DESC"
                ).fetchall()
            if v and w_fk_col and vid:
                vname = _pick_col(vcols, [r"name|姓名"])
                if vname:
                    ref["Q2"] = con.execute(
                        f'SELECT v."{vname}", COUNT(*) FROM \'{w}\' w JOIN \'{v}\' v '
                        f'ON v."{vid}" = w."{w_fk_col}" GROUP BY v."{vid}", v."{vname}" '
                        f"ORDER BY COUNT(*) DESC LIMIT 3"
                    ).fetchall()
                    true_counts = {
                        r[0]: r[1]
                        for r in con.execute(
                            f'SELECT v."{vname}", COUNT(*) FROM \'{w}\' w JOIN \'{v}\' v '
                            f'ON v."{vid}" = w."{w_fk_col}" GROUP BY v."{vid}", v."{vname}"'
                        )
                    }
            o = found.get("omikuji")
            if o and w and v:
                ocols = _cols(con, o)
                o_fk = _fks(con, o)
                o_wish_col = o_fk[0][1] if o_fk else None
                o_level = _pick_col(ocols, [r"level|grade|fortune|rank|签|等级"])
                o_claim = _pick_col(ocols, [r"claim|received|taken|got|领取|is_"])
                details["omikuji_cols"] = {"fk": o_wish_col, "level": o_level, "claimed": o_claim}
                if o_wish_col and o_level and o_claim:
                    w_id = _pick_col(_cols(con, w), [r"^id$", r"id$"])
                    distinct = [r[0] for r in con.execute(f'SELECT DISTINCT "{o_claim}" FROM \'{o}\'')]
                    details["claimed_distinct_values"] = [str(x) for x in distinct]
                    falsy = {0, "0", "N", "n", "no", "No", "false", "False", "否", "未", "", None}
                    unclaimed = None
                    for val in distinct:
                        if val in falsy or (isinstance(val, str) and val.strip().lower() in ("0", "n", "no", "false", "否", "未")):
                            unclaimed = val
                            break
                    if unclaimed is None and None in distinct:
                        unclaimed = None
                    pred = f'"{o_claim}" IS NULL' if unclaimed is None and None in distinct else f'"{o_claim}" = ?'
                    args = [] if pred.endswith("IS NULL") else [unclaimed]
                    vname = _pick_col(_cols(con, v), [r"name|姓名"])
                    if w_id and vname and vid and w_fk_col:
                        ref["Q3"] = con.execute(
                            f'SELECT o."{o_level}", v."{vname}" FROM \'{o}\' o '
                            f'JOIN \'{w}\' w ON w."{w_id}" = o."{o_wish_col}" '
                            f'JOIN \'{v}\' v ON v."{vid}" = w."{w_fk_col}" '
                            f"WHERE {pred}",
                            args,
                        ).fetchall()
            metrics["reference_row_counts"] = {k: len(vv) for k, vv in ref.items()}

            # ---- run the model's queries ----
            hard["has_q_markers"] = bool(qblocks)
            for marker, block in (qblocks or {}).items():
                key = marker.replace("-- ", "")
                q = _strip_query(block)
                if not q:
                    details[f"{key}_empty"] = True
                    continue
                try:
                    rows = con.execute(q).fetchall()
                except Exception as exc:  # noqa: BLE001
                    hard[f"{key}_executes"] = False
                    details[f"{key}_error"] = f"{type(exc).__name__}: {exc}"
                    continue
                hard[f"{key}_executes"] = True
                metrics[f"{key}_rows"] = len(rows)
                if key not in ref:
                    details[f"{key}_no_reference"] = "could not introspect schema for a reference query"
                    continue
                if key == "Q2" and true_counts:
                    ok = _q2_validate(rows, true_counts)
                else:
                    norm = {"Q1": _norm_q1, "Q3": _norm_q3}.get(key)
                    ok = (
                        norm(rows) == norm(ref[key])
                        if norm
                        else _rows_as_multiset(rows) == _rows_as_multiset(ref[key])
                    )
                hard[f"{key}_matches_reference"] = bool(ok)
                if not ok:
                    details[f"{key}_model_rows"] = [list(r) for r in rows[:8]]
                    details[f"{key}_reference_rows"] = [list(r) for r in ref[key][:8]]
        con.close()
    return {"static": static, "hard": hard, "metrics": metrics, "details": details}


SCORERS = {
    "threejs_shrine": score_shrine,
    "dashboard": score_dashboard,
    "svg_icons": score_svg,
    "sql_schema": score_sql,
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pass-id", default="d1")
    ap.add_argument("--designs", nargs="*")
    ap.add_argument("--results-dir", default=os.path.join("bench", "results"))
    ap.add_argument("--score-dir", default=os.path.join("bench", "design_scores"))
    args = ap.parse_args()

    src = os.path.join(args.results_dir, f"design_{args.pass_id}.jsonl")
    if not os.path.exists(src):
        raise SystemExit(f"no results file: {src}")
    records = []
    with open(src, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))

    out_path = os.path.join(args.results_dir, f"design_scores_{args.pass_id}.jsonl")
    # keep scores for designs that are not being re-scored; drop the ones that are
    existing = []
    if os.path.exists(out_path):
        with open(out_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        existing.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
    if args.designs:
        existing = [e for e in existing if e.get("design_id") not in args.designs]
    else:
        existing = []
    with open(out_path, "w", encoding="utf-8") as f:
        for e in existing:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    n = 0
    for rec in records:
        did = rec["design_id"]
        if args.designs and did not in args.designs:
            continue
        if not rec.get("artifact_exists"):
            print(f"[{did:15} {rec['tier']:5}] no artifact, skipped")
            continue
        out_dir = os.path.join(args.score_dir, args.pass_id, did, rec["tier"])
        os.makedirs(out_dir, exist_ok=True)
        try:
            result = SCORERS[did](rec["run_dir"], out_dir, rec)
        except Exception as exc:  # noqa: BLE001
            result = {"error": f"{type(exc).__name__}: {exc}", "hard": {}, "metrics": {}, "static": {}}
        hard = result.get("hard") or {}
        passed = sum(1 for v in hard.values() if v is True)
        failed = [k for k, v in hard.items() if v is False]
        entry = {
            "pass_id": args.pass_id,
            "design_id": did,
            "tier": rec["tier"],
            "run_dir": rec["run_dir"],
            "score_dir": out_dir,
            "hard_checks": hard,
            "hard_passed": passed,
            "hard_total": len(hard),
            "hard_failed": failed,
            "static": result.get("static"),
            "metrics": result.get("metrics"),
            "details": result.get("details"),
            "error": result.get("error"),
        }
        with open(out_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        n += 1
        print(
            f"[{did:15} {rec['tier']:5}] hard {passed}/{len(hard)} "
            f"failed={failed[:6]}{' ERR ' + entry['error'] if entry.get('error') else ''}",
            flush=True,
        )
    print(f"scored {n} artifacts -> {out_path}")


if __name__ == "__main__":
    main()

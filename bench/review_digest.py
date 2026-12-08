"""Print a compact review digest of the anonymised design artifacts.

Used during the blind review: it prints only what is inside bench/blind_<pass>/,
so the reviewer sees letters, not tiers. Nothing here reads the mapping file.

Usage: python bench/review_digest.py --blind-dir bench/blind_d2
"""
import argparse
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def dig_shrine(m, s, d):
    out = []
    out.append(f"keyword coverage: {m.get('keyword_coverage')}/{m.get('keyword_total')} missing={m.get('keywords_missing')}")
    out.append(f"shadow code={m.get('has_shadow_code')} pixel-character code={m.get('has_pixel_character_code')}")
    fs = m.get("frame_stats") or {}
    out.append(f"frame colours={fs.get('distinct_colors')} stddev={fs.get('stddev')}")
    out.append(f"animation diff first/last={m.get('animation_diff_first_last')}")
    out.append(f"drag diff={m.get('drag_diff')} wheel diff={m.get('wheel_diff')}")
    return out


def dig_dashboard(m, s, d):
    out = []
    out.append(f"canvas={m.get('canvas_count')} svg={m.get('svg_count')} date_inputs={m.get('date_inputs')}")
    out.append(f"chart type hints={m.get('chart_types_hint')} ui nodes={m.get('ui_node_count')}")
    out.append(f"filter diff={m.get('setdates_diff')} hover diff={m.get('hover_diff')}")
    out.append(f"narrow frame={m.get('narrow_frame_stats')}")
    return out


def dig_svg(m, s, d):
    out = []
    out.append(f"symbols={s.get('symbol_count')} stroke={s.get('stroke_width_values')} fill={s.get('fill_values')}")
    out.append(f"linecap={s.get('linecap_values')} linejoin={s.get('linejoin_values')}")
    out.append(f"preview uses={s.get('preview_use_count')} labels={s.get('preview_label_count')}")
    fs = m.get("frame_stats") or {}
    out.append(f"render colours={fs.get('distinct_colors')}")
    return out


def dig_sql(m, s, d):
    out = []
    out.append(f"tables={m.get('tables')}")
    out.append(f"tables with FK={m.get('tables_with_fk')} indexes={m.get('indexes')}")
    out.append(f"seed counts={m.get('seed_counts')}")
    out.append(f"fk columns without index={m.get('fk_columns_without_index')}")
    out.append(f"Q rows={m.get('Q1_rows')},{m.get('Q2_rows')},{m.get('Q3_rows')}")
    for k in ("Q1_matches_reference", "Q2_matches_reference", "Q3_matches_reference"):
        out.append(f"{k}={d.get('hard', {}).get(k) if isinstance(d.get('hard'), dict) else None}")
    return out


DIG = {
    "threejs_shrine": dig_shrine,
    "dashboard": dig_dashboard,
    "svg_icons": dig_svg,
    "sql_schema": dig_sql,
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--blind-dir", default=os.path.join("bench", "blind_d2"))
    args = ap.parse_args()
    if not os.path.isdir(args.blind_dir):
        raise SystemExit(f"no blind dir: {args.blind_dir}")
    for did in sorted(os.listdir(args.blind_dir)):
        ddir = os.path.join(args.blind_dir, did)
        if not os.path.isdir(ddir):
            continue
        print(f"\n########## {did} ##########")
        for letter in sorted(os.listdir(ddir)):
            f = os.path.join(ddir, letter, "facts.json")
            if not os.path.isfile(f):
                continue
            facts = json.load(open(f, encoding="utf-8"))
            m = facts.get("metrics") or {}
            s = facts.get("static") or {}
            d = facts.get("details") or {}
            print(f"\n--- {did} / {letter} ---")
            print(f"artifact {facts.get('artifact')} {facts.get('artifact_bytes')} bytes, {facts.get('artifact_lines')} lines")
            print(f"hard checks {facts.get('hard_passed')}/{facts.get('hard_total')} failed={facts.get('hard_failed')}")
            print(f"screenshots: {facts.get('screenshots')}")
            for line in DIG.get(did, lambda *a: [])(m, s, d):
                print("  " + line)
            print(f"rubric criteria: {facts.get('rubric_criteria')}")


if __name__ == "__main__":
    main()

"""Self-test for the design-task scorers.

Builds reference fixtures (a correct SQL schema, a correct SVG icon set, a small
dashboard, and the Three.js probe page), runs the real scorers on them, and
asserts that correct artifacts pass and deliberately broken ones fail.

Run: python bench/selftest_design.py
"""
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import design_tasks as D  # noqa: E402
import score_design as S  # noqa: E402

ROOT = os.path.join(".bench_tmp", "design_selftest")
FAILURES = []


def expect(name: str, cond: bool, detail: str = "") -> None:
    print(f"  [{'ok  ' if cond else 'FAIL'}] {name}{(' — ' + detail) if detail and not cond else ''}")
    if not cond:
        FAILURES.append(name)


# --------------------------------------------------------------------------- #
# fixtures
# --------------------------------------------------------------------------- #

NAMES = [
    "博丽灵梦", "雾雨魔理沙", "八云紫", "森近霖之介", "宇佐见莲子", "玛艾露贝莉赫", "稗田阿求",
    "小野冢小町", "四季映姬", "射命丸文", "姬海棠果", "犬走椛", "河城荷取", "爱丽丝", "帕秋莉",
    "蕾米莉亚", "芙兰朵露", "十六夜咲夜", "红美铃", "琪露诺",
]
TYPES = ["绘马", "御神签", "祈愿铃", "其他"]
LEVELS = ["大吉", "吉", "中吉", "小吉", "凶"]


def build_sql(with_checks=True, q2_wrong=False) -> str:
    chk = (lambda s: f" CHECK ({s})") if with_checks else (lambda s: "")
    type_check = "type IN ('绘马','御神签','祈愿铃','其他')"
    level_check = "level IN ('大吉','吉','中吉','小吉','凶')"
    hung_check = "hung IN (0,1)"
    claim_check = "claimed IN (0,1)"
    out = ["PRAGMA foreign_keys = ON;", ""]
    out += [
        "CREATE TABLE visitors (",
        "  id INTEGER PRIMARY KEY,",
        "  name TEXT NOT NULL,",
        "  first_visit TEXT NOT NULL",
        ");",
        "",
        "CREATE TABLE wishes (",
        "  id INTEGER PRIMARY KEY,",
        "  visitor_id INTEGER NOT NULL REFERENCES visitors(id),",
        f"  type TEXT NOT NULL{chk(type_check)},",
        "  content TEXT NOT NULL,",
        "  date TEXT NOT NULL",
        ");",
        "",
        "CREATE TABLE ema (",
        "  id INTEGER PRIMARY KEY,",
        "  wish_id INTEGER NOT NULL UNIQUE REFERENCES wishes(id),",
        f"  hung INTEGER NOT NULL DEFAULT 0{chk(hung_check)},",
        "  hung_date TEXT",
        ");",
        "",
        "CREATE TABLE omikuji (",
        "  id INTEGER PRIMARY KEY,",
        "  wish_id INTEGER NOT NULL UNIQUE REFERENCES wishes(id),",
        f"  level TEXT NOT NULL{chk(level_check)},",
        f"  claimed INTEGER NOT NULL DEFAULT 0{chk(claim_check)},",
        "  claimed_date TEXT",
        ");",
        "",
        "CREATE TABLE events (",
        "  id INTEGER PRIMARY KEY,",
        "  name TEXT NOT NULL,",
        "  event_date TEXT NOT NULL,",
        "  owner_id INTEGER NOT NULL REFERENCES visitors(id)",
        ");",
        "",
        "CREATE INDEX idx_wishes_visitor ON wishes(visitor_id);",
        "CREATE INDEX idx_wishes_date ON wishes(date);",
        "CREATE INDEX idx_ema_wish ON ema(wish_id);",
        "CREATE INDEX idx_omikuji_wish ON omikuji(wish_id);",
        "CREATE INDEX idx_events_owner ON events(owner_id);",
        "",
    ]
    for i, n in enumerate(NAMES, 1):
        out.append(f"INSERT INTO visitors VALUES ({i}, '{n}', '2026-01-{(i % 28) + 1:02d}');")
    out.append("")
    # 30 wishes: visitor 1 -> 5, visitor 2 -> 4, visitor 3 -> 3, rest spread
    wish_rows = []
    wid = 1
    plan = [(1, 5), (2, 4), (3, 3)] + [(v, 1) for v in range(4, 21)]
    plan = plan[:20]
    total = sum(c for _v, c in plan)
    while total < 30:
        plan.append((4 + (total % 16), 1))
        total += 1
    for vid, cnt in plan:
        for k in range(cnt):
            month = 1 + (wid % 10)
            day = 1 + (wid % 27)
            wish_rows.append((wid, vid, TYPES[wid % 4], f"祈愿内容{wid}", f"2026-{month:02d}-{day:02d}"))
            wid += 1
    wish_rows = wish_rows[:30]
    for r in wish_rows:
        out.append(f"INSERT INTO wishes VALUES ({r[0]}, {r[1]}, '{r[2]}', '{r[3]}', '{r[4]}');")
    out.append("")
    for i in range(1, 11):
        out.append(f"INSERT INTO ema VALUES ({i}, {i}, {1 if i % 2 else 0}, '2026-03-1{i % 9}');")
    out.append("")
    for i in range(1, 11):
        claimed = 0 if i <= 6 else 1
        out.append(
            f"INSERT INTO omikuji VALUES ({i}, {10 + i}, '{LEVELS[i % 5]}', {claimed}, "
            f"{'NULL' if not claimed else '2026-04-1' + str(i % 9)});"
        )
    out.append("")
    for i in range(1, 4):
        out.append(f"INSERT INTO events VALUES ({i}, '祭典第{i}回', '2026-0{i}-15', {i});")
    out.append("")
    q2_order = "ASC" if q2_wrong else "DESC"
    out += [
        "-- Q1",
        "SELECT strftime('%Y-%m', date) AS month, COUNT(*) AS cnt",
        "FROM wishes GROUP BY month ORDER BY cnt DESC;",
        "",
        "-- Q2",
        "SELECT v.name, COUNT(*) AS cnt FROM wishes w JOIN visitors v ON v.id = w.visitor_id",
        f"GROUP BY v.id, v.name ORDER BY cnt {q2_order} LIMIT 3;",
        "",
        "-- Q3",
        "SELECT o.level, v.name FROM omikuji o JOIN wishes w ON w.id = o.wish_id",
        "JOIN visitors v ON v.id = w.visitor_id WHERE o.claimed = 0;",
        "",
    ]
    return "\n".join(out)


def build_svg(symbol_count=12) -> str:
    ids = [
        ("torii", "鸟居"), ("saisen", "赛钱箱"), ("bell", "神社铃"), ("shide", "纸垂"),
        ("toro", "石灯笼"), ("ema", "绘马"), ("broom", "扫帚"), ("chochin", "提灯"),
        ("honden", "神社本殿"), ("maple", "枫叶"), ("moon", "满月"), ("kitsune", "狐狸面具"),
    ][:symbol_count]
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 330" width="800" height="660"',
        ' fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"',
        ' stroke-linejoin="round" color="#222222">',
    ]
    for i, (sid, _label) in enumerate(ids):
        parts.append(f'  <symbol id="icon-{sid}" viewBox="0 0 24 24">')
        parts.append('    <path d="M4 8 H20 M6 8 V20 M18 8 V20 M3 6 H21"/>')
        parts.append(f'    <circle cx="{8 + (i % 8)}" cy="{12 + (i % 5)}" r="{2 + (i % 3)}"/>')
        parts.append('    <rect x="9" y="15" width="6" height="5" rx="1"/>')
        parts.append("  </symbol>")
    parts.append('  <g id="preview">')
    for i, (sid, label) in enumerate(ids):
        col = i % 4
        row = i // 4
        x = 30 + col * 95
        y = 20 + row * 100
        parts.append(f'    <use href="#icon-{sid}" x="{x}" y="{y}" width="48" height="48"/>')
        parts.append(
            f'    <text x="{x + 24}" y="{y + 66}" font-size="12" text-anchor="middle" '
            f'fill="#222222" stroke="none">{label}</text>'
        )
    parts.append("  </g>")
    parts.append("</svg>")
    return "\n".join(parts)


def build_dashboard_html() -> str:
    data = json.dumps(D.dashboard_data(), ensure_ascii=False)
    return f"""<!doctype html>
<html lang="zh"><head><meta charset="utf-8"><title>参拜统计</title>
<style>
body{{background:#12141c;color:#e8eaf0;font-family:sans-serif;margin:24px}}
canvas{{display:block;margin-top:20px;background:#1b1f2b}}
#tip{{position:fixed;background:#2b3145;padding:4px 8px;display:none;border-radius:4px}}
@media (max-width: 640px) {{ canvas {{ width: 100%; height: auto; }} h1 {{ font-size: 18px; }} }}
</style></head><body>
<h1>博丽神社 2026 年 10 月参拜统计</h1>
<label>起始 <input type="date" id="from" value="2026-10-01"></label>
<label>结束 <input type="date" id="to" value="2026-10-30"></label>
<canvas id="c" width="900" height="400"></canvas>
<div id="tip"></div>
<script>
const DATA = {data};
const c = document.getElementById('c'), ctx = c.getContext('2d');
function draw() {{
  const from = document.getElementById('from').value;
  const to = document.getElementById('to').value;
  const rows = DATA.filter(r => r.date >= from && r.date <= to);
  ctx.clearRect(0, 0, c.width, c.height);
  const max = Math.max(1, ...rows.map(r => r.visitors));
  ctx.fillStyle = '#4aa3ff';
  rows.forEach((r, i) => {{
    const h = (r.visitors / max) * 340;
    ctx.fillRect(40 + i * 27, 380 - h, 20, h);
  }});
  ctx.fillStyle = '#e8eaf0';
  ctx.font = '16px sans-serif';
  ctx.fillText('rows: ' + rows.length, 40, 24);
}}
document.getElementById('from').addEventListener('change', draw);
document.getElementById('to').addEventListener('change', draw);
window.addEventListener('resize', draw);
draw();
const tip = document.getElementById('tip');
c.addEventListener('mousemove', e => {{
  tip.style.display = 'block';
  tip.style.left = (e.clientX + 12) + 'px';
  tip.style.top = (e.clientY + 12) + 'px';
  tip.textContent = 'x=' + e.clientX;
}});
</script></body></html>
"""


def write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def main() -> None:
    if os.path.isdir(ROOT):
        shutil.rmtree(ROOT)
    os.makedirs(ROOT, exist_ok=True)

    # ---- SQL ----
    print("=== sql_schema: correct reference ===")
    good = os.path.join(ROOT, "sql_good")
    write(os.path.join(good, "shrine_db.sql"), build_sql())
    r = S.score_sql(good, os.path.join(ROOT, "out_sql_good"), {})
    h = r["hard"]
    for k in (
        "script_executes", "all_tables_present", "foreign_keys_declared", "has_indexes",
        "seed_visitors_20", "seed_wishes_30", "seed_ema_10", "seed_omikuji_10", "seed_events_3",
        "enum_check_enforced", "fk_enforced", "all_fk_columns_indexed", "index_on_wishes_date",
        "has_q_markers", "Q1_executes", "Q2_executes", "Q3_executes",
        "Q1_matches_reference", "Q2_matches_reference", "Q3_matches_reference",
    ):
        expect(f"sql good: {k}", h.get(k) is True, f"got {h.get(k)}; details={json.dumps(r.get('details'), ensure_ascii=False)[:400]}")

    print("=== sql_schema: broken variant (no CHECK, wrong Q2 order) ===")
    bad = os.path.join(ROOT, "sql_bad")
    write(os.path.join(bad, "shrine_db.sql"), build_sql(with_checks=False, q2_wrong=True))
    r2 = S.score_sql(bad, os.path.join(ROOT, "out_sql_bad"), {})
    h2 = r2["hard"]
    expect("sql bad: script still executes", h2.get("script_executes") is True)
    expect("sql bad: enum check NOT enforced", h2.get("enum_check_enforced") is False, f"got {h2.get('enum_check_enforced')}")
    expect("sql bad: Q2 mismatch detected", h2.get("Q2_matches_reference") is False, f"got {h2.get('Q2_matches_reference')}")

    # ---- SVG ----
    print("=== svg_icons: correct reference ===")
    sg = os.path.join(ROOT, "svg_good")
    write(os.path.join(sg, "icons.svg"), build_svg(12))
    r3 = S.score_svg(sg, os.path.join(ROOT, "out_svg_good"), {})
    h3 = r3["hard"]
    for k in (
        "artifact_exists", "xml_parses", "twelve_symbols", "symbols_viewbox_24",
        "symbols_clean_children", "no_external_ref", "has_preview_group", "preview_12_uses",
        "preview_12_labels", "root_has_viewbox", "uniform_stroke_1_5", "no_fill",
        "uses_current_color", "renders_without_errors", "screenshot_not_blank",
    ):
        expect(f"svg good: {k}", h3.get(k) is True, f"got {h3.get(k)}; static={json.dumps(r3.get('static'), ensure_ascii=False)[:400]}")

    print("=== svg_icons: 11 symbols ===")
    sb = os.path.join(ROOT, "svg_bad")
    write(os.path.join(sb, "icons.svg"), build_svg(11))
    r4 = S.score_svg(sb, os.path.join(ROOT, "out_svg_bad"), {})
    expect("svg bad: twelve_symbols fails", r4["hard"].get("twelve_symbols") is False)
    expect("svg bad: preview_12_uses fails", r4["hard"].get("preview_12_uses") is False)

    # ---- dashboard ----
    print("=== dashboard: minimal reference ===")
    dg = os.path.join(ROOT, "dash")
    write(os.path.join(dg, "index.html"), build_dashboard_html())
    r5 = S.score_dashboard(dg, os.path.join(ROOT, "out_dash"), {})
    h5 = r5["hard"]
    for k in (
        "artifact_exists", "static_no_external_url", "static_has_svg_or_canvas",
        "static_has_date_inputs", "static_data_embedded", "static_has_responsive",
        "no_console_errors", "no_exceptions", "no_external_requests",
        "date_inputs_found", "filter_changes_charts", "hover_tooltip_works",
        "narrow_no_errors",
    ):
        expect(f"dash: {k}", h5.get(k) is True, f"got {h5.get(k)}; metrics={json.dumps(r5.get('metrics'), ensure_ascii=False)[:500]}")

    # ---- shrine (probe page) ----
    print("=== threejs_shrine: probe page ===")
    src = os.path.join(".bench_tmp", "probe_test")
    sh = os.path.join(ROOT, "shrine")
    if os.path.isdir(src):
        shutil.copytree(src, sh)
        r6 = S.score_shrine(sh, os.path.join(ROOT, "out_shrine"), {})
        h6 = r6["hard"]
        for k in (
            "artifact_exists", "static_has_canvas", "static_no_external_url",
            "static_importmap_local_three", "static_no_ui_tags", "static_has_raf",
            "probe_finished", "no_console_errors", "no_exceptions", "no_external_requests",
            "has_canvas", "animation_running", "webgl_context", "no_ui_text_nodes",
            "drag_changes_view", "wheel_changes_view",
        ):
            expect(f"shrine: {k}", h6.get(k) is True, f"got {h6.get(k)}; metrics={json.dumps(r6.get('metrics'), ensure_ascii=False)[:400]}")
    else:
        print("  (probe_test missing, skipped)")

    print(f"\n{'ALL DESIGN SELFTESTS PASSED' if not FAILURES else 'FAILURES: ' + ', '.join(FAILURES)}")
    if FAILURES:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

"""Video renderer: storyboard JSON -> narrated 1080p MP4.

Pipeline
--------
1. Each segment's narration is synthesised with edge-tts (uvx), which also emits
   an SRT with sentence-level timings; those timings drive both the burned-in
   subtitles and the on-screen reveals.
2. Frames are drawn with Pillow and piped as raw RGB to ffmpeg (no PNGs on disk).
3. Audio segments are padded to their exact slot and concatenated, then muxed.

Storyboard format
-----------------
{
  "meta": {"title": "...", "voice": "zh-CN-YunxiNeural", "rate": "+6%"},
  "segments": [
    {"id": "intro", "narration": "……", "visual": {"type": "title", ...}},
    ...
  ]
}

Visual types: title, bullets, bars, grouped_bars, table, images, cards, note, end
"""
import json
import hashlib
import os
import re
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

W, H, FPS = 1920, 1080, 30
FONT_BOLD = "C:/Windows/Fonts/msyhbd.ttc"
FONT_REG = "C:/Windows/Fonts/msyh.ttc"

BG = (14, 17, 24)
PANEL = (23, 27, 38)
PANEL_HI = (30, 36, 50)
TEXT = (232, 234, 242)
DIM = (154, 163, 184)
FAINT = (96, 104, 124)
TIER_COLORS = {
    "high": (74, 163, 255),
    "xhigh": (176, 124, 255),
    "max": (255, 122, 89),
}
OK_GREEN = (86, 204, 142)
BAD_RED = (240, 96, 96)
ACCENT = (255, 205, 86)

_font_cache = {}


def font(size: int, bold: bool = False):
    key = (size, bold)
    if key not in _font_cache:
        path = FONT_BOLD if bold else FONT_REG
        try:
            _font_cache[key] = ImageFont.truetype(path, size)
        except OSError:
            _font_cache[key] = ImageFont.truetype(FONT_REG, size)
    return _font_cache[key]


def text_w(draw, s, f):
    return draw.textlength(s, font=f)


def wrap_cjk(draw, s, f, max_w):
    """Greedy wrap for CJK text; keeps ASCII words together."""
    lines, cur = [], ""
    tokens = re.findall(r"[A-Za-z0-9_.\-+%]+|\s+|.", s)
    for tok in tokens:
        if text_w(draw, cur + tok, f) > max_w and cur.strip():
            lines.append(cur.rstrip())
            cur = tok.lstrip()
        else:
            cur += tok
    if cur.strip():
        lines.append(cur.rstrip())
    return lines


def draw_text_block(draw, x, y, s, f, fill, max_w, line_gap=10):
    for i, line in enumerate(wrap_cjk(draw, s, f, max_w)):
        draw.text((x, y + i * (f.size + line_gap)), line, font=f, fill=fill)
    return y + len(wrap_cjk(draw, s, f, max_w)) * (f.size + line_gap)


def new_layer():
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def panel(draw, box, fill=PANEL, radius=22, outline=None, width=2):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


# --------------------------------------------------------------------------- #
# visuals: each returns a list of (layer_index, RGBA image); reveal order = index
# --------------------------------------------------------------------------- #


def v_title(v):
    layers = []
    l = new_layer()
    d = ImageDraw.Draw(l)
    title = v.get("title", "")
    sub = v.get("subtitle", "")
    kicker = v.get("kicker", "")
    if kicker:
        f = font(34, True)
        d.text((W / 2 - text_w(d, kicker, f) / 2, 300), kicker, font=f, fill=ACCENT)
    f = font(96, True)
    d.text((W / 2 - text_w(d, title, f) / 2, 380), title, font=f, fill=TEXT)
    if sub:
        f2 = font(44)
        d.text((W / 2 - text_w(d, sub, f2) / 2, 520), sub, font=f2, fill=DIM)
    layers.append(l)
    return layers


def v_end(v):
    return v_title(v)


def v_bullets(v):
    layers = []
    heading = v.get("heading", "")
    items = v.get("items", [])
    footer = v.get("footer")
    l0 = new_layer()
    d0 = ImageDraw.Draw(l0)
    if heading:
        f = font(60, True)
        d0.text((140, 110), heading, font=f, fill=TEXT)
        d0.line((140, 190, 140 + 120, 190), fill=ACCENT, width=6)
    layers.append(l0)
    y = 250
    for item in items:
        l = new_layer()
        d = ImageDraw.Draw(l)
        panel(d, (140, y, W - 140, y + 96), fill=PANEL, radius=18)
        d.ellipse((176, y + 38, 196, y + 58), fill=ACCENT)
        f = font(40)
        d.text((226, y + 22), item, font=f, fill=TEXT)
        layers.append(l)
        y += 116
    if footer:
        l = new_layer()
        d = ImageDraw.Draw(l)
        f = font(32)
        d.text((140, H - 270), footer, font=f, fill=DIM)
        layers.append(l)
    return layers


def v_note(v):
    l = new_layer()
    d = ImageDraw.Draw(l)
    heading = v.get("heading", "")
    body = v.get("text", "")
    small = v.get("small")
    panel(d, (200, 200, W - 200, H - 260), fill=PANEL, radius=28)
    if heading:
        f = font(58, True)
        d.text((260, 260), heading, font=f, fill=ACCENT)
    f = font(44)
    y = 370
    for para in body.split("\n"):
        y = draw_text_block(d, 260, y, para, f, TEXT, W - 520, line_gap=16) + 18
    if small:
        f2 = font(30)
        d.text((260, H - 340), small, font=f2, fill=DIM)
    return [l]


def v_bars(v):
    """Single metric, one bar per tier."""
    layers = []
    heading = v.get("heading", "")
    unit = v.get("unit", "")
    series = v.get("series", [])
    note = v.get("note")
    l0 = new_layer()
    d0 = ImageDraw.Draw(l0)
    if heading:
        f = font(60, True)
        d0.text((140, 110), heading, font=f, fill=TEXT)
        d0.line((140, 190, 140 + 120, 190), fill=ACCENT, width=6)
    if unit:
        f2 = font(34)
        d0.text((140, 210), unit, font=f2, fill=DIM)
    layers.append(l0)
    max_v = max([s["value"] for s in series] or [1]) or 1
    top = 300
    row_h = 150
    for i, s in enumerate(series):
        l = new_layer()
        d = ImageDraw.Draw(l)
        y = top + i * row_h
        color = s.get("color") or TIER_COLORS.get(s.get("tier", ""), ACCENT)
        label = s.get("label", "")
        f = font(44, True)
        d.text((140, y + 30), label, font=f, fill=color)
        bar_x0 = 420
        bar_max = W - 420 - 380
        w = int(bar_max * (s["value"] / max_v))
        panel(d, (bar_x0, y + 24, bar_x0 + max(w, 6), y + 92), fill=color, radius=14)
        fv = font(48, True)
        val = s.get("display") or f"{s['value']:,.0f}"
        d.text((bar_x0 + max(w, 6) + 24, y + 26), val, font=fv, fill=TEXT)
        layers.append(l)
    if note:
        l = new_layer()
        d = ImageDraw.Draw(l)
        f = font(32)
        d.text((140, H - 270), note, font=f, fill=DIM)
        layers.append(l)
    return layers


def v_grouped_bars(v):
    layers = []
    heading = v.get("heading", "")
    cats = v.get("categories", [])
    series = v.get("series", [])
    note = v.get("note")
    l0 = new_layer()
    d0 = ImageDraw.Draw(l0)
    if heading:
        f = font(60, True)
        d0.text((140, 100), heading, font=f, fill=TEXT)
        d0.line((140, 180, 140 + 120, 180), fill=ACCENT, width=6)
    # legend
    lx = 140
    f2 = font(34, True)
    for s in series:
        color = s.get("color") or TIER_COLORS.get(s.get("name", ""), ACCENT)
        d0.rounded_rectangle((lx, 212, lx + 34, 246), radius=8, fill=color)
        d0.text((lx + 46, 208), s.get("name", ""), font=f2, fill=TEXT)
        lx += 46 + text_w(d0, s.get("name", ""), f2) + 60
    layers.append(l0)

    chart_x0, chart_x1 = 200, W - 200
    chart_y0, chart_y1 = 300, H - 340
    all_vals = [val for s in series for val in s.get("values", []) if val is not None]
    max_v = max(all_vals or [1]) or 1
    n_cat = len(cats) or 1
    group_w = (chart_x1 - chart_x0) / n_cat
    bar_w = min(70, (group_w - 40) / max(1, len(series)))
    l = new_layer()
    d = ImageDraw.Draw(l)
    d.line((chart_x0, chart_y1, chart_x1, chart_y1), fill=FAINT, width=3)
    for i, c in enumerate(cats):
        gx = chart_x0 + i * group_w + group_w / 2
        fc = font(34)
        d.text((gx - text_w(d, c, fc) / 2, chart_y1 + 16), c, font=fc, fill=DIM)
    layers.append(l)
    for si, s in enumerate(series):
        l = new_layer()
        d = ImageDraw.Draw(l)
        color = s.get("color") or TIER_COLORS.get(s.get("name", ""), ACCENT)
        for i, val in enumerate(s.get("values", [])):
            if val is None:
                continue
            gx = chart_x0 + i * group_w + group_w / 2
            x0 = gx - (len(series) * bar_w) / 2 + si * bar_w
            h = int((chart_y1 - chart_y0) * (val / max_v))
            d.rounded_rectangle((x0, chart_y1 - max(h, 4), x0 + bar_w - 8, chart_y1), radius=8, fill=color)
            txt = f"{val:,.0f}" if isinstance(val, (int, float)) else str(val)
            fv = font(20 if len(txt) > 6 else 24, True)
            # stagger labels by series so neighbouring bars cannot collide
            y_off = (si % 2) * 22
            d.text(
                (x0 + (bar_w - 8) / 2 - text_w(d, txt, fv) / 2, chart_y1 - max(h, 4) - 34 - y_off),
                txt,
                font=fv,
                fill=TEXT,
            )
        layers.append(l)
    if note:
        l = new_layer()
        d = ImageDraw.Draw(l)
        f = font(32)
        d.text((140, H - 270), note, font=f, fill=DIM)
        layers.append(l)
    return layers


def _mark(draw, cx, cy, ok, size=16):
    if ok:
        draw.line((cx - size, cy, cx - size / 3, cy + size * 0.7), fill=OK_GREEN, width=6)
        draw.line((cx - size / 3, cy + size * 0.7, cx + size, cy - size * 0.7), fill=OK_GREEN, width=6)
    else:
        draw.line((cx - size, cy - size, cx + size, cy + size), fill=BAD_RED, width=6)
        draw.line((cx - size, cy + size, cx + size, cy - size), fill=BAD_RED, width=6)


def v_table(v):
    layers = []
    heading = v.get("heading", "")
    cols = v.get("columns", [])
    rows = v.get("rows", [])
    note = v.get("note")
    col_colors = v.get("col_colors", [])
    l0 = new_layer()
    d0 = ImageDraw.Draw(l0)
    if heading:
        f = font(56, True)
        d0.text((140, 96), heading, font=f, fill=TEXT)
        d0.line((140, 172, 140 + 120, 172), fill=ACCENT, width=6)
    layers.append(l0)

    x0, x1 = 140, W - 140
    y = 220
    col_w = (x1 - x0) / max(1, len(cols))
    row_h = min(78, int((H - 420) / max(1, len(rows) + 1)))
    # header
    l = new_layer()
    d = ImageDraw.Draw(l)
    panel(d, (x0, y, x1, y + row_h), fill=PANEL_HI, radius=14)
    fh = font(34, True)
    for ci, c in enumerate(cols):
        color = TIER_COLORS.get(col_colors[ci], TEXT) if ci < len(col_colors) else TEXT
        d.text((x0 + ci * col_w + 24, y + row_h / 2 - 22), str(c), font=fh, fill=color)
    layers.append(l)
    y += row_h + 8
    for ri, row in enumerate(rows):
        l = new_layer()
        d = ImageDraw.Draw(l)
        panel(d, (x0, y, x1, y + row_h), fill=PANEL if ri % 2 == 0 else PANEL_HI, radius=12)
        fb = font(32)
        for ci, cell in enumerate(row):
            cx = x0 + ci * col_w + 24
            if isinstance(cell, dict):
                if "ok" in cell:
                    _mark(d, cx + 16, y + row_h / 2, bool(cell["ok"]))
                    if cell.get("text"):
                        d.text((cx + 48, y + row_h / 2 - 20), str(cell["text"]), font=fb, fill=TEXT)
                else:
                    cell_color = cell.get("color", TEXT)
                    if isinstance(cell_color, list):  # JSON round-trip turns tuples into lists
                        cell_color = tuple(cell_color)
                    d.text((cx, y + row_h / 2 - 20), str(cell.get("text", "")), font=fb, fill=cell_color)
            else:
                d.text((cx, y + row_h / 2 - 20), str(cell), font=fb, fill=TEXT)
        layers.append(l)
        y += row_h + 6
    if note:
        l = new_layer()
        d = ImageDraw.Draw(l)
        f = font(30)
        d.text((140, H - 270), note, font=f, fill=DIM)
        layers.append(l)
    return layers


def v_images(v):
    layers = []
    heading = v.get("heading", "")
    images = v.get("images", [])
    note = v.get("note")
    l0 = new_layer()
    d0 = ImageDraw.Draw(l0)
    if heading:
        f = font(54, True)
        d0.text((140, 80), heading, font=f, fill=TEXT)
        d0.line((140, 152, 140 + 120, 152), fill=ACCENT, width=6)
    layers.append(l0)
    n = len(images) or 1
    gap = 36
    box_w = (W - 280 - gap * (n - 1)) / n
    box_h = box_w * 9 / 16
    top = 210
    for i, im in enumerate(images):
        l = new_layer()
        d = ImageDraw.Draw(l)
        x = 140 + i * (box_w + gap)
        color = im.get("color") or TIER_COLORS.get(im.get("tier", ""), ACCENT)
        panel(d, (x - 6, top - 6, x + box_w + 6, top + box_h + 6), fill=PANEL_HI, radius=16, outline=color, width=4)
        path = im.get("path")
        if path and os.path.isfile(path):
            src = Image.open(path).convert("RGB")
            scale = min(box_w / src.width, box_h / src.height)
            nw, nh = int(src.width * scale), int(src.height * scale)
            src = src.resize((nw, nh), Image.LANCZOS)
            mask = Image.new("L", (nw, nh), 0)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, nw, nh), radius=12, fill=255)
            l.paste(src, (int(x + (box_w - nw) / 2), int(top + (box_h - nh) / 2)), mask)
        else:
            d.text((x + box_w / 2 - 60, top + box_h / 2 - 20), "（无截图）", font=font(32), fill=DIM)
        fl = font(38, True)
        label = im.get("label", "")
        d.text((x + box_w / 2 - text_w(d, label, fl) / 2, top + box_h + 22), label, font=fl, fill=color)
        sub = im.get("sub")
        if sub:
            fs = font(28)
            d.text((x + box_w / 2 - text_w(d, sub, fs) / 2, top + box_h + 76), sub, font=fs, fill=DIM)
        layers.append(l)
    if note:
        l = new_layer()
        d = ImageDraw.Draw(l)
        f = font(28)
        d.text((W - 140 - text_w(d, note, f), 96), note, font=f, fill=DIM)
        layers.append(l)
    return layers


def v_cards(v):
    layers = []
    heading = v.get("heading", "")
    cards = v.get("cards", [])
    note = v.get("note")
    l0 = new_layer()
    d0 = ImageDraw.Draw(l0)
    if heading:
        f = font(56, True)
        d0.text((140, 96), heading, font=f, fill=TEXT)
        d0.line((140, 172, 140 + 120, 172), fill=ACCENT, width=6)
    layers.append(l0)
    n = len(cards) or 1
    gap = 40
    cw = (W - 280 - gap * (n - 1)) / n
    top = 260
    ch = 380
    for i, c in enumerate(cards):
        l = new_layer()
        d = ImageDraw.Draw(l)
        x = 140 + i * (cw + gap)
        color = c.get("color") or TIER_COLORS.get(c.get("tier", ""), ACCENT)
        panel(d, (x, top, x + cw, top + ch), fill=PANEL, radius=24, outline=color, width=3)
        ft = font(40, True)
        d.text((x + 36, top + 34), c.get("title", ""), font=ft, fill=color)
        fv = font(84, True)
        val = str(c.get("value", ""))
        d.text((x + 36, top + 110), val, font=fv, fill=TEXT)
        fs = font(30)
        yy = top + 230
        for line in c.get("lines", []):
            yy = draw_text_block(d, x + 36, yy, line, fs, DIM, cw - 72, line_gap=8) + 6
        layers.append(l)
    if note:
        l = new_layer()
        d = ImageDraw.Draw(l)
        f = font(30)
        d.text((140, H - 270), note, font=f, fill=DIM)
        layers.append(l)
    return layers


def v_filmstrip(v):
    """Rows of timestamps x columns of tiers, for comparing motion across runs."""
    layers = []
    heading = v.get("heading", "")
    cols = v.get("columns", [])
    rows = v.get("rows", [])
    note = v.get("note")
    x0 = 140 + 110
    gap = 20
    cell_w = 480
    cell_h = 270

    l0 = new_layer()
    d0 = ImageDraw.Draw(l0)
    if heading:
        f = font(52, True)
        d0.text((140, 90), heading, font=f, fill=TEXT)
        d0.line((140, 162, 260, 162), fill=ACCENT, width=6)
    for ci, c in enumerate(cols):
        x = x0 + ci * (cell_w + gap)
        fc = font(34, True)
        color = c.get("color") or TIER_COLORS.get(c.get("label", ""), ACCENT)
        if isinstance(color, list):
            color = tuple(color)
        label = c.get("label", "")
        d0.text((x + cell_w / 2 - text_w(d0, label, fc) / 2, 180), label, font=fc, fill=color)
    layers.append(l0)

    y = 232
    for r in rows:
        l = new_layer()
        d = ImageDraw.Draw(l)
        fl = font(30, True)
        d.text((140, y + cell_h / 2 - 22), r.get("label", ""), font=fl, fill=DIM)
        for ci, path in enumerate(r.get("images", [])[: len(cols)]):
            x = x0 + ci * (cell_w + gap)
            panel(d, (x - 4, y - 4, x + cell_w + 4, y + cell_h + 4), fill=PANEL_HI, radius=12)
            if path and os.path.isfile(path):
                src = Image.open(path).convert("RGB").resize((cell_w, cell_h), Image.LANCZOS)
                mask = Image.new("L", (cell_w, cell_h), 0)
                ImageDraw.Draw(mask).rounded_rectangle((0, 0, cell_w, cell_h), radius=10, fill=255)
                l.paste(src, (x, y), mask)
            else:
                d.text((x + cell_w / 2 - 60, y + cell_h / 2 - 20), "（无截图）", font=font(28), fill=DIM)
        layers.append(l)
        y += cell_h + 34 + 16

    if note:
        l = new_layer()
        d = ImageDraw.Draw(l)
        f = font(28)
        d.text((W - 140 - text_w(d, note, f), 96), note, font=f, fill=DIM)
        layers.append(l)
    return layers


VISUALS = {
    "title": v_title,
    "end": v_end,
    "bullets": v_bullets,
    "note": v_note,
    "bars": v_bars,
    "grouped_bars": v_grouped_bars,
    "table": v_table,
    "images": v_images,
    "cards": v_cards,
    "filmstrip": v_filmstrip,
}


# --------------------------------------------------------------------------- #
# TTS + subtitles
# --------------------------------------------------------------------------- #


def synth(text: str, out_mp3: str, out_srt: str, voice: str, rate: str):
    cmd = [
        "uvx", "edge-tts",
        "--voice", voice,
        f"--rate={rate}",
        "--text", text,
        "--write-media", out_mp3,
        "--write-subtitles", out_srt,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0 or not os.path.isfile(out_mp3):
        raise RuntimeError(f"edge-tts failed: {proc.stderr[-500:]}")


def media_duration(path: str) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
        capture_output=True, text=True,
    ).stdout.strip()
    return float(out)


def parse_srt(path: str):
    cues = []
    if not os.path.isfile(path):
        return cues
    blocks = open(path, "r", encoding="utf-8", errors="replace").read().split("\n\n")
    for b in blocks:
        lines = [x for x in b.splitlines() if x.strip()]
        if len(lines) < 3:
            continue
        m = re.match(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", lines[1])
        if not m:
            continue
        g = [int(x) for x in m.groups()]
        start = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        end = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        text = " ".join(lines[2:]).strip()
        if text:
            cues.append((start, end, text))
    return cues


def split_cue(text: str, max_chars: int = 26):
    """Split a sentence into subtitle-sized chunks at punctuation."""
    parts = re.split(r"(?<=[，。！？；、：,.!?;:])", text)
    chunks, cur = [], ""
    for p in parts:
        if not p:
            continue
        if len(cur) + len(p) > max_chars and cur:
            chunks.append(cur)
            cur = p
        else:
            cur += p
    if cur:
        chunks.append(cur)
    # merge very short chunks
    merged = []
    for c in chunks:
        if merged and len(merged[-1]) + len(c) <= max_chars:
            merged[-1] += c
        else:
            merged.append(c)
    return merged or [text]


def build_subtitles(cues, total_dur: float):
    subs = []
    for start, end, text in cues:
        chunks = split_cue(text)
        total_chars = sum(len(c) for c in chunks) or 1
        t = start
        span = max(0.2, end - start)
        for c in chunks:
            dur = span * len(c) / total_chars
            subs.append((t, t + dur, c))
            t += dur
    if not subs and total_dur > 0:
        subs.append((0.0, total_dur, ""))
    # extend each cue slightly to avoid flicker
    out = []
    for i, (s, e, txt) in enumerate(subs):
        nxt = subs[i + 1][0] if i + 1 < len(subs) else total_dur
        out.append((s, min(max(e, s + 0.25), nxt), txt))
    return out


# --------------------------------------------------------------------------- #
# rendering
# --------------------------------------------------------------------------- #


def make_background():
    bg = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(bg)
    for i in range(0, H, 4):
        shade = int(10 * (i / H))
        d.line((0, i, W, i), fill=(BG[0] + shade, BG[1] + shade, BG[2] + shade + 4))
    return bg


def compose(base_bg, layers, reveals, t, fade=0.28):
    """Composite revealed layers with alpha ramps; returns an RGB frame."""
    frame = base_bg.copy()
    for layer, t0 in zip(layers, reveals):
        if t < t0:
            continue
        a = min(1.0, (t - t0) / fade)
        if a >= 0.999:
            frame.paste(layer, (0, 0), layer)
        else:
            tmp = layer.copy()
            alpha = tmp.getchannel("A").point(lambda v: int(v * a))
            tmp.putalpha(alpha)
            frame.paste(tmp, (0, 0), tmp)
    return frame


def draw_subtitle(draw, text):
    if not text:
        return
    f = font(44, True)
    lines = wrap_cjk(draw, text, f, W - 360)
    line_h = 62
    total_h = line_h * len(lines)
    y0 = H - 120 - total_h
    pad_x, pad_y = 34, 16
    max_w = max(text_w(draw, ln, f) for ln in lines)
    box = (W / 2 - max_w / 2 - pad_x, y0 - pad_y, W / 2 + max_w / 2 + pad_x, y0 + total_h + pad_y - 8)
    draw.rounded_rectangle(box, radius=18, fill=(8, 10, 16))
    for i, ln in enumerate(lines):
        draw.text((W / 2 - text_w(draw, ln, f) / 2, y0 + i * line_h), ln, font=f, fill=(255, 255, 255))


def render(storyboard: dict, out_mp4: str, work_dir: str):
    os.makedirs(work_dir, exist_ok=True)
    meta = storyboard.get("meta", {})
    voice = meta.get("voice", "zh-CN-YunxiNeural")
    rate = meta.get("rate", "+6%")
    title = meta.get("title", "")
    segments = storyboard.get("segments", [])
    if not segments:
        raise SystemExit("storyboard has no segments")

    timeline = []
    t_cursor = 0.0
    print(f"=== TTS ({voice}, rate {rate}) ===")
    for seg in segments:
        sid = seg["id"]
        # cache key includes the narration text, so editing a line cannot silently
        # reuse stale audio
        digest = hashlib.sha1(f"{voice}|{rate}|{seg['narration']}".encode("utf-8")).hexdigest()[:12]
        mp3 = os.path.join(work_dir, f"{sid}_{digest}.mp3")
        srt = os.path.join(work_dir, f"{sid}_{digest}.srt")
        if not os.path.isfile(mp3) or not os.path.isfile(srt):
            synth(seg["narration"], mp3, srt, voice, rate)
        audio_dur = media_duration(mp3)
        seg_dur = audio_dur + 0.55
        cues = parse_srt(srt)
        subs = build_subtitles(cues, audio_dur)
        timeline.append(
            {
                "id": sid,
                "start": t_cursor,
                "dur": seg_dur,
                "audio": mp3,
                "audio_dur": audio_dur,
                "subs": subs,
                "visual": seg.get("visual", {"type": "note", "text": ""}),
            }
        )
        print(f"  {sid:20} audio={audio_dur:6.2f}s slot={seg_dur:6.2f}s cues={len(cues)}")
        t_cursor += seg_dur
    total = t_cursor
    print(f"total duration: {total:.2f}s ({total/60:.2f} min)")

    # ---- audio track ----
    wav_parts = []
    for seg in timeline:
        wav = os.path.join(work_dir, f"{seg['id']}.wav")
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", seg["audio"], "-af",
             f"apad=whole_dur={seg['dur']:.3f}", "-ar", "44100", "-ac", "2", wav],
            check=True,
        )
        wav_parts.append(wav)
    concat_txt = os.path.join(work_dir, "concat.txt")
    with open(concat_txt, "w", encoding="utf-8") as f:
        for w in wav_parts:
            f.write(f"file '{os.path.abspath(w).replace(chr(92), '/')}'\n")
    audio_all = os.path.join(work_dir, "audio_all.wav")
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", concat_txt, "-c", "copy", audio_all],
        check=True,
    )

    # ---- video ----
    bg = make_background()
    ffmpeg_cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", audio_all,
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest",
        out_mp4,
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)
    print("=== rendering frames ===")
    for seg in timeline:
        vis = seg["visual"]
        layers = VISUALS[vis["type"]](vis)
        n_layers = len(layers)
        # reveal times: first layer at 0.1s, the rest spread over the narration
        reveals = []
        for i in range(n_layers):
            if i == 0:
                reveals.append(0.10)
            else:
                frac = i / max(1, n_layers - 1)
                reveals.append(0.10 + frac * max(0.5, seg["audio_dur"] * 0.75))
        n_frames = int(round(seg["dur"] * FPS))
        last_key = None
        last_frame = None
        for fi in range(n_frames):
            t = fi / FPS
            key = tuple(min(1.0, round((t - r) / 0.28, 2)) if t >= r else -1.0 for r in reveals)
            if key != last_key:
                last_frame = compose(bg, layers, reveals, t)
                last_key = key
            frame = last_frame.copy()
            d = ImageDraw.Draw(frame)
            # subtitle
            sub_txt = ""
            for s0, s1, txt in seg["subs"]:
                if s0 <= t < s1:
                    sub_txt = txt
                    break
            draw_subtitle(d, sub_txt)
            # progress bar + title tag
            global_t = seg["start"] + t
            d.rectangle((0, H - 8, int(W * global_t / total), H), fill=ACCENT)
            if title:
                ft = font(24)
                d.text((W - text_w(d, title, ft) - 40, 28), title, font=ft, fill=FAINT)
            proc.stdin.write(frame.tobytes())
        print(f"  {seg['id']:20} {n_frames} frames")
    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise SystemExit(f"ffmpeg failed with code {rc}")
    print(f"wrote {out_mp4}")


def main():
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--storyboard", required=True)
    ap.add_argument("--out", default="video/out/shrine_effort.mp4")
    ap.add_argument("--work-dir", default="video/work")
    args = ap.parse_args()
    with open(args.storyboard, "r", encoding="utf-8") as f:
        sb = json.load(f)
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    render(sb, args.out, args.work_dir)


if __name__ == "__main__":
    main()

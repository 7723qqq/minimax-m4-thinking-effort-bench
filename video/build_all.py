"""One-command rebuild of the video from benchmark results.

Steps
  1. bench/aggregate.py        results/*.jsonl -> bench/results/summary.json
  2. video/build_storyboard.py summary.json    -> video/storyboard.json
  3. video/render.py           storyboard     -> video/out/<name>.mp4
  4. verification             ffprobe + a few extracted frames

Usage:
  python video/build_all.py
  python video/build_all.py --hard-pass h1 --design-pass d1 --name minimax_m4_effort
"""
import argparse
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def sh(cmd):
    print("$", " ".join(cmd), flush=True)
    proc = subprocess.run(cmd)
    if proc.returncode != 0:
        raise SystemExit(f"step failed: {' '.join(cmd)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hard-passes", default="h1,h3,h4,h5,h6")
    ap.add_argument("--design-pass", default="d2")
    ap.add_argument("--repeat-pass", default="h2")
    ap.add_argument("--name", default="minimax_m4_thinking_effort")
    ap.add_argument("--skip-aggregate", action="store_true")
    args = ap.parse_args()

    summary = os.path.join("bench", "results", "summary.json")
    storyboard = os.path.join("video", "storyboard.json")
    out = os.path.join("video", "out", f"{args.name}.mp4")

    if not args.skip_aggregate:
        sh([sys.executable, os.path.join("bench", "aggregate.py"),
            "--hard-passes", args.hard_passes,
            "--design-pass", args.design_pass,
            "--repeat-pass", args.repeat_pass])
    sh([sys.executable, os.path.join("video", "build_storyboard.py"),
        "--summary", summary,
        "--shot-dir", os.path.join("bench", "design_scores", args.design_pass),
        "--pass-id", args.design_pass,
        "--out", storyboard])
    sh([sys.executable, os.path.join("video", "render.py"),
        "--storyboard", storyboard, "--out", out, "--work-dir", os.path.join("video", "work")])

    print("\n=== verification ===")
    sh(["ffprobe", "-v", "error", "-show_entries",
        "stream=codec_name,width,height,r_frame_rate,duration,channels,sample_rate",
        "-show_entries", "format=duration,size", "-of", "default=nw=1", out])
    frames_dir = os.path.join("video", "out", "frames")
    os.makedirs(frames_dir, exist_ok=True)
    dur = float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out],
        capture_output=True, text=True).stdout.strip() or 0)
    for frac in (0.05, 0.25, 0.5, 0.75, 0.95):
        t = round(dur * frac, 2)
        sh(["ffmpeg", "-y", "-v", "error", "-ss", str(t), "-i", out, "-frames:v", "1",
            os.path.join(frames_dir, f"{args.name}_{int(frac*100):02d}pct.png")])
    print(f"done: {out} ({dur:.1f}s)")


if __name__ == "__main__":
    main()

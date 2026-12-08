"""Copy model-produced artifacts out of the temporary run tree before cleanup.

The benchmark runs live under .bench_tmp/ (which is deleted at the end). The
files the models wrote, and the extra files they created, are evidence, so they
are copied into bench/artifacts/<design>/<tier>/ first.

Usage: python bench/preserve_artifacts.py --pass-id d2
"""
import argparse
import json
import os
import shutil
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pass-id", default="d2")
    ap.add_argument("--results-dir", default=os.path.join("bench", "results"))
    ap.add_argument("--out-dir", default=os.path.join("bench", "artifacts"))
    args = ap.parse_args()

    src = os.path.join(args.results_dir, f"design_{args.pass_id}.jsonl")
    if not os.path.exists(src):
        raise SystemExit(f"missing {src}")

    copied = 0
    with open(src, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            run_dir = rec.get("run_dir")
            if not run_dir or not os.path.isdir(run_dir):
                continue
            dst = os.path.join(args.out_dir, args.pass_id, rec["design_id"], rec["tier"])
            os.makedirs(dst, exist_ok=True)
            for name in os.listdir(run_dir):
                if name == "vendor":
                    continue
                p = os.path.join(run_dir, name)
                if os.path.isfile(p):
                    shutil.copy2(p, os.path.join(dst, name))
                    copied += 1
            # keep the list of files for the record
            with open(os.path.join(dst, "_files.json"), "w", encoding="utf-8") as g:
                json.dump(
                    {
                        "design_id": rec["design_id"],
                        "tier": rec["tier"],
                        "artifact": rec.get("artifact"),
                        "artifact_bytes": rec.get("artifact_bytes"),
                        "files_created": rec.get("files_created"),
                        "out_tokens": rec.get("out_tokens"),
                        "wall_s": rec.get("wall_s"),
                    },
                    g,
                    ensure_ascii=False,
                    indent=2,
                )
    print(f"copied {copied} files into {os.path.join(args.out_dir, args.pass_id)}")


if __name__ == "__main__":
    main()

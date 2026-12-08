"""Blind-review tooling for design tasks.

Design tasks have no single right answer, so the author's rubric scores are
collected on ANONYMISED outputs: each design's three tier artifacts are copied
to lettered folders in a shuffled order, and the letter -> tier mapping is kept
in a file that must not be read until scoring is finished.

This is a self-blinded single-reviewer protocol, not an independent judge; the
video labels it as such.

Usage:
  python bench/blind.py make  --pass-id d1
  python bench/blind.py apply --pass-id d1
"""
import argparse
import json
import os
import random
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import design_tasks as D  # noqa: E402

LETTERS = ["A", "B", "C"]


def make(pass_id: str, results_dir: str, score_dir: str, blind_dir: str, designs_filter=None):
    scores_path = os.path.join(results_dir, f"design_scores_{pass_id}.jsonl")
    if not os.path.exists(scores_path):
        raise SystemExit(f"missing {scores_path}; run score_design.py first")
    entries = {}
    with open(scores_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                e = json.loads(line)
                entries[(e["design_id"], e["tier"])] = e

    os.makedirs(blind_dir, exist_ok=True)
    mapping = {}
    rnd = random.Random(20261208)
    for design in D.DESIGNS:
        did = design["id"]
        if designs_filter and did not in designs_filter:
            continue
        tiers = [t for (d, t) in entries if d == did]
        if len(tiers) < 2:
            print(f"[{did}] only {len(tiers)} tier(s) scored, skipped")
            continue
        rnd.shuffle(tiers)
        mapping[did] = {}
        ddir = os.path.join(blind_dir, did)
        if os.path.isdir(ddir):
            shutil.rmtree(ddir)
        for letter, tier in zip(LETTERS, tiers):
            e = entries[(did, tier)]
            dst = os.path.join(blind_dir, did, letter)
            os.makedirs(dst, exist_ok=True)
            # artifact copy
            art = os.path.join(e["run_dir"], design["artifact"])
            if os.path.isfile(art):
                shutil.copy2(art, os.path.join(dst, design["artifact"]))
            # screenshots
            shots = []
            probe_dir = os.path.join(e["score_dir"], "probe")
            if os.path.isdir(probe_dir):
                for fn in sorted(os.listdir(probe_dir)):
                    if fn.endswith(".png"):
                        shutil.copy2(os.path.join(probe_dir, fn), os.path.join(dst, fn))
                        shots.append(fn)
            narrow = os.path.join(e["score_dir"], "probe_narrow")
            if os.path.isdir(narrow):
                for fn in sorted(os.listdir(narrow)):
                    if fn.endswith(".png"):
                        shutil.copy2(os.path.join(narrow, fn), os.path.join(dst, "narrow_" + fn))
                        shots.append("narrow_" + fn)
            # a small text file with the objective facts (no tier label)
            facts = {
                "design": did,
                "artifact": design["artifact"],
                "hard_passed": e["hard_passed"],
                "hard_total": e["hard_total"],
                "hard_failed": e["hard_failed"],
                "artifact_bytes": (e.get("metrics") or {}).get("artifact_bytes"),
                "artifact_lines": (e.get("metrics") or {}).get("artifact_lines"),
                "screenshots": shots,
                "rubric_criteria": design["rubric"],
                # objective metrics only; nothing here identifies the tier
                "static": e.get("static"),
                "metrics": e.get("metrics"),
                "details": e.get("details"),
            }
            with open(os.path.join(dst, "facts.json"), "w", encoding="utf-8") as f:
                json.dump(facts, f, ensure_ascii=False, indent=2)
            mapping[did][letter] = tier
        print(f"[{did}] blinded as {list(mapping[did].keys())} (mapping hidden)")

    # one mapping file per design, so a reviewer who must un-blind a single
    # design (e.g. because they already saw its labelled screenshots) does not
    # expose the others
    for did, letters in mapping.items():
        with open(os.path.join(blind_dir, f"mapping_{did}.json"), "w", encoding="utf-8") as f:
            json.dump({did: letters}, f, ensure_ascii=False, indent=2)
    print(f"blind dir: {blind_dir}  (do not open mapping_<design>.json until that design is scored)")


def apply_scores(pass_id: str, results_dir: str, blind_dir: str):
    scores_path = os.path.join(blind_dir, "scores.json")
    if not os.path.exists(scores_path):
        raise SystemExit("scores.json missing; write your blind scores first")
    mapping = {}
    for fn in sorted(os.listdir(blind_dir)):
        if fn.startswith("mapping_") and fn.endswith(".json"):
            with open(os.path.join(blind_dir, fn), "r", encoding="utf-8") as f:
                mapping.update(json.load(f))
    if not mapping:
        raise SystemExit("no mapping_<design>.json files; run `make` first")
    with open(scores_path, "r", encoding="utf-8") as f:
        scores = json.load(f)

    out = {}
    for did, letters in mapping.items():
        out[did] = {}
        for letter, tier in letters.items():
            s = (scores.get(did) or {}).get(letter) or {}
            crit = s.get("criteria") or {}
            vals = [v for v in crit.values() if isinstance(v, (int, float))]
            out[did][tier] = {
                "letter": letter,
                "criteria": crit,
                "total": sum(vals) if vals else None,
                "max": len(crit) * 5 if crit else None,
                "note": s.get("note", ""),
            }
    dest = os.path.join(results_dir, f"rubric_{pass_id}.json")
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"wrote {dest}")
    for did, tiers in out.items():
        for tier, v in sorted(tiers.items()):
            print(f"  {did:15} {tier:5} rubric {v['total']}/{v['max']} (letter {v['letter']})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["make", "apply"])
    ap.add_argument("--pass-id", default="d1")
    ap.add_argument("--results-dir", default=os.path.join("bench", "results"))
    ap.add_argument("--score-dir", default=os.path.join("bench", "design_scores"))
    ap.add_argument("--blind-dir", default=os.path.join("bench", "blind"))
    ap.add_argument("--designs", nargs="*", help="only (re)blind these designs")
    args = ap.parse_args()
    if args.action == "make":
        make(args.pass_id, args.results_dir, args.score_dir, args.blind_dir, args.designs)
    else:
        apply_scores(args.pass_id, args.results_dir, args.blind_dir)


if __name__ == "__main__":
    main()

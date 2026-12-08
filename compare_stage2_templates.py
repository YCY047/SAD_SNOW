"""
Compare stage-2 CTRS scores from different templates on the same dialogues.
Reads only the score files; writes nothing.

Usage:
  python compare_stage2_templates.py                                  # strict vs relaxed, judge haiku
  python compare_stage2_templates.py --templates strict relaxed therapist_only
  python compare_stage2_templates.py --judge sonnet
Only dialogues scored by every listed template are compared. Spearman is for the first two.
"""

import argparse
import json
import statistics as st
import sys
from collections import Counter, defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
STEM = "sad_dialogues_claude-sonnet"
def score_file(template):
    tag = "stage2" if template == "strict" else f"stage2_{template}"
    return DATA / f"{STEM}_{tag}_scores.jsonl"
ITEMS = ["understanding", "interpersonal_effectiveness", "collaboration",
         "guided_discovery", "focus", "strategy"]
THRESHOLDS = [4.0, 4.5, 5.0, 5.5]


def load(path, judge):
    return {r["key"]: r for r in map(json.loads, path.read_text(encoding="utf-8").splitlines())
            if r.get("complete") and r.get("judge_model") == judge}


def ranks(x):
    order = sorted(range(len(x)), key=lambda i: x[i])
    r, i = [0.0] * len(x), 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and x[order[j + 1]] == x[order[i]]:
            j += 1
        for t in range(i, j + 1):
            r[order[t]] = (i + j) / 2
        i = j + 1
    return r


def spearman(a, b):
    ra, rb = ranks(a), ranks(b)
    return st.correlation(ra, rb)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--templates", nargs="+", default=["strict", "relaxed"])
    ap.add_argument("--judge", default="haiku")
    args = ap.parse_args()
    judge = args.judge
    runs = {t: load(score_file(t), judge) for t in args.templates}
    keys = sorted(set.intersection(*(set(D) for D in runs.values())))
    print(f"judge={judge}  dialogues scored by all of {args.templates}: {len(keys)}\n")

    for name, D in runs.items():
        ms = [D[k]["mean"] for k in keys]
        sc = Counter(s for k in keys for s in D[k]["scores"].values())
        n_items = sum(sc.values())
        print(f"[{name}]")
        print(f"  mean {st.mean(ms):.3f}  sd {st.pstdev(ms):.3f}  min {min(ms):.3f}  max {max(ms):.3f}")
        print("  item scores: " + "  ".join(f"{s}:{sc[s]} ({sc[s] / n_items:.0%})" for s in range(7) if sc[s]))
        print("  pass at threshold: " + "  ".join(
            f"{t}: {sum(m >= t - 1e-6 for m in ms)}" for t in THRESHOLDS))
        any3 = sum(min(D[k]["scores"].values()) <= 3 for k in keys)
        print(f"  dialogues with any item <= 3: {any3}")
        by = defaultdict(list)
        for k in keys:
            by[D[k]["attitude"]].append(D[k]["mean"])
        print("  by attitude: " + "  ".join(f"{a} {st.mean(v):.2f}" for a, v in sorted(by.items()))
              + f"   (positive - negative gap {st.mean(by['positive']) - st.mean(by['negative']):.2f})")
        print("  pass at 5.0 by attitude: " + "  ".join(
            f"{a} {sum(m >= 5.0 - 1e-6 for m in v)}/{len(v)}" for a, v in sorted(by.items())))
        print("  by item: " + "  ".join(
            f"{i} {st.mean(D[k]['scores'][i] for k in keys):.2f}" for i in ITEMS))
        print()

    t1, t2 = args.templates[:2]
    a = [runs[t1][k]["mean"] for k in keys]
    b = [runs[t2][k]["mean"] for k in keys]
    print(f"Spearman (dialogue means, {t1} vs {t2}): {spearman(a, b):.3f}")
    for i in ITEMS:
        x = [runs[t1][k]["scores"][i] for k in keys]
        y = [runs[t2][k]["scores"][i] for k in keys]
        print(f"  {i:28s} {spearman(x, y):.3f}")

    # per case: mean of its 9 dialogues, then rank agreement across cases
    case = defaultdict(lambda: ([], []))
    for k in keys:
        rid = runs[t1][k]["row_id"]
        case[rid][0].append(runs[t1][k]["mean"])
        case[rid][1].append(runs[t2][k]["mean"])
    ca = [st.mean(v[0]) for v in case.values()]
    cb = [st.mean(v[1]) for v in case.values()]
    print(f"Spearman (per-case means, {len(case)} cases): {spearman(ca, cb):.3f}")

    # agreement of the bottom groups
    for frac in (0.2,):
        n = round(len(keys) * frac)
        low_s = set(sorted(keys, key=lambda k: runs[t1][k]["mean"])[:n])
        low_r = set(sorted(keys, key=lambda k: runs[t2][k]["mean"])[:n])
        print(f"bottom {frac:.0%} ({n}) overlap between templates: {len(low_s & low_r)} "
              f"(chance ~{n * n / len(keys):.0f})")


if __name__ == "__main__":
    main()

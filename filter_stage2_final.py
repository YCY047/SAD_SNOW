"""
Stage 2, final rule: per-attitude cut on the relaxed CTRS scores (judge: Claude Haiku).

  Scores : data/sad_dialogues_claude-sonnet_stage2_relaxed_scores.jsonl
           (filter_stage2_ctrs.py --provider claude-cli --template relaxed)
  Rule   : within each attitude (positive / neutral / negative) separately, find the
           mean CTRS score of the dialogue at the 75% rank (rank = round(0.75 * n)),
           and keep every dialogue whose mean is >= that score. Ties at the cut are all
           kept, so slightly more than 75% of each attitude stays.

Reads only; writes new files (no existing file is changed):
  data/sad_dialogues_final.jsonl           kept dialogues (original record + ctrs fields)
  data/sad_dialogues_final.csv             the same, one row per dialogue, easy to read
  data/sad_dialogues_final_rejected.jsonl  removed dialogues

Usage:
  python filter_stage2_final.py
"""

import json
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent / "data"
DIALOGUES = DATA / "sad_dialogues_claude-sonnet_stage1_pass.jsonl"
SCORES = DATA / "sad_dialogues_claude-sonnet_stage2_relaxed_scores.jsonl"
JUDGE = "haiku"
KEEP_FRACTION = 0.75

OUT_KEEP = DATA / "sad_dialogues_final.jsonl"
OUT_CSV = DATA / "sad_dialogues_final.csv"
OUT_REJECT = DATA / "sad_dialogues_final_rejected.jsonl"


def key(r):
    return f"{r['row_id']}-{r['technique_idx']}-{r['attitude']}"


def load_jsonl(path):
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def main():
    dialogues = load_jsonl(DIALOGUES)
    scores = {s["key"]: s for s in load_jsonl(SCORES)
              if s.get("complete") and s.get("judge_model") == JUDGE}
    missing = [key(d) for d in dialogues if key(d) not in scores]
    if missing:
        raise SystemExit(f"{len(missing)} dialogues have no relaxed {JUDGE} score, e.g. {missing[:3]}")

    by_att = defaultdict(list)
    for d in dialogues:
        by_att[d["attitude"]].append(scores[key(d)]["mean"])
    cutoff = {}
    for att, ms in by_att.items():
        ms = sorted(ms, reverse=True)
        cutoff[att] = ms[round(len(ms) * KEEP_FRACTION) - 1]

    kept, rejected = [], []
    for d in dialogues:
        s = scores[key(d)]
        rec = {**d, "ctrs_scores": s["scores"], "ctrs_mean": s["mean"],
               "ctrs_judge": s["judge_model"], "ctrs_template": "relaxed",
               "ctrs_cutoff": cutoff[d["attitude"]]}
        (kept if s["mean"] >= cutoff[d["attitude"]] - 1e-9 else rejected).append(rec)

    for path, rows in [(OUT_KEEP, kept), (OUT_REJECT, rejected)]:
        with path.open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    pd.DataFrame([{
        "row_id": r["row_id"], "technique_idx": r["technique_idx"], "technique": r["technique"],
        "attitude": r["attitude"], "n_exchanges": r["n_exchanges"], "ctrs_mean": r["ctrs_mean"],
        **{f"ctrs_{i}": v for i, v in r["ctrs_scores"].items()},
        "dialogue": "\n".join(f"{u['speaker']}: {u['text']}" for u in r["dialogue"]),
    } for r in kept]).to_csv(OUT_CSV, index=False, encoding="utf-8-sig")

    print(f"input {len(dialogues)}  kept {len(kept)}  rejected {len(rejected)}")
    for att in ["positive", "neutral", "negative"]:
        k = sum(r["attitude"] == att for r in kept)
        print(f"  {att:9s} cutoff mean >= {cutoff[att]:.3f}   kept {k}/{len(by_att[att])}")
    per_case = Counter(r["row_id"] for r in kept)
    cases = {d["row_id"] for d in dialogues}
    print(f"cases {len(cases)}, kept per case: min {min(per_case[c] for c in cases)}, "
          f"max {max(per_case[c] for c in cases)}")
    print(f"-> {OUT_KEEP.name}, {OUT_CSV.name}, {OUT_REJECT.name}")


if __name__ == "__main__":
    main()

"""
Stage 1 filtering: rule-based checks, no LLM.

  1. Turns  : keep only dialogues with 20-35 turns (one turn = one Counselor utterance,
              the same count as n_exchanges in generate_dialogues.py).
  2. Format : every non-empty line of the raw dialogue must start with "Counselor:" or
              "Client:" (plain string match). Any other line rejects the dialogue.

Usage (from the project root or this folder):
  python sad_dialogues/filter_stage1_rules.py                       # 1_dialogues/dialogues_claude-sonnet.jsonl
  python sad_dialogues/filter_stage1_rules.py path/to/other.jsonl   # any other run

Output (the input file is never modified):
  2_stage1/pass.jsonl     dialogues that pass both rules
  2_stage1/reject.jsonl   rejected dialogues, with a "stage1_reasons" field
  For an input other than the default, the files are 2_stage1/<input name>_pass/_reject.jsonl.
"""

import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_INPUT = HERE / "1_dialogues" / "dialogues_claude-sonnet.jsonl"
OUT_DIR = HERE / "2_stage1"
MIN_TURNS, MAX_TURNS = 20, 35
PREFIXES = ("Counselor:", "Client:")


def check(rec: dict) -> list:
    """Return the reasons this dialogue fails stage 1 (empty list = pass)."""
    reasons = []
    lines = [l.strip() for l in rec.get("raw", "").splitlines() if l.strip()]

    # Rule 2: format
    bad = [l for l in lines if not l.startswith(PREFIXES)]
    if bad:
        reasons.append(f"format: {len(bad)} line(s) without Counselor:/Client: prefix, "
                       f"first: {bad[0][:60]!r}")

    # Rule 1: turn count
    turns = sum(l.startswith("Counselor:") for l in lines)
    if not MIN_TURNS <= turns <= MAX_TURNS:
        reasons.append(f"turns: {turns}, outside {MIN_TURNS}-{MAX_TURNS}")
    return reasons


def main():
    src = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else DEFAULT_INPUT
    records = [json.loads(l) for l in src.read_text(encoding="utf-8").splitlines() if l.strip()]

    passed, rejected, why = [], [], Counter()
    for rec in records:
        reasons = check(rec)
        if reasons:
            rejected.append({**rec, "stage1_reasons": reasons})
            why.update(r.split(":")[0] for r in reasons)
        else:
            passed.append(rec)

    prefix = "" if src == DEFAULT_INPUT else f"{src.stem}_"
    OUT_DIR.mkdir(exist_ok=True)
    pass_path, reject_path = OUT_DIR / f"{prefix}pass.jsonl", OUT_DIR / f"{prefix}reject.jsonl"
    for path, rows in [(pass_path, passed), (reject_path, rejected)]:
        with path.open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"input    : {src} ({len(records)} dialogues)")
    print(f"passed   : {len(passed)}  -> {pass_path.relative_to(HERE)}")
    print(f"rejected : {len(rejected)}  -> {reject_path.relative_to(HERE)}")
    for k, v in why.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()

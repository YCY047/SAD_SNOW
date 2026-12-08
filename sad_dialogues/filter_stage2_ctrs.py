"""
Stage 2 filtering: CTRS scoring with an LLM judge (lab Qwen by default, --provider openai for GPT-3.5).

  Input  : stage-1 output, 2_stage1/pass.jsonl
  Judge  : only the dialogue goes in ("Counselor: ..." / "Client: ...", one line each),
           no intake form, plan or attitude.
  Scoring: 6 CTRS items (prompt/ctrs_criteria_sad.md), one API call per item,
           so 6 calls per dialogue; each item is scored 0-6.
  Filter : mean of the 6 scores < threshold (default 5.0) -> rejected.
           (The official per-attitude cut is in filter_stage2_final.py.)

Scores are cached in 3_stage2/<template>/scores.jsonl as they finish, so the script can be
stopped and re-run, and a different --threshold re-splits pass/reject without any API call.

Usage (from the project root or this folder):
  python sad_dialogues/filter_stage2_ctrs.py --dry-run                        # print one prompt, no API call
  python sad_dialogues/filter_stage2_ctrs.py --provider claude-cli --template relaxed --limit 3
  python sad_dialogues/filter_stage2_ctrs.py --provider claude-cli --template relaxed
  python sad_dialogues/filter_stage2_ctrs.py --provider claude-cli --template relaxed --threshold 4.5

Environment (.env in the project root or qwen_connecting/.env):
  --provider qwen (default): QWEN_API_KEY, QWEN_BASE_URL, QWEN_MODEL
  --provider openai        : OPENAI_API_KEY, OPENAI_BASE_URL optional (model gpt-3.5-turbo)
  --provider claude-cli    : signed-in Claude CLI, no key (model haiku; --model sonnet to change)
  CTRS_MODEL optional, overrides the judge model name for any provider

Output (one folder per template, the input file is never modified):
  3_stage2/<template>/scores.jsonl   one line per scored dialogue: 6 scores, explanations, mean
  3_stage2/<template>/pass.jsonl     dialogues with mean >= threshold (original record + ctrs fields)
  3_stage2/<template>/reject.jsonl   dialogues with mean <  threshold
"""

import argparse
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent   # sad_dialogues/
ROOT = HERE.parent                        # project root: .env, qwen_connecting/, generate_dialogues.py
DEFAULT_INPUT = HERE / "2_stage1" / "pass.jsonl"
OUT_ROOT = HERE / "3_stage2"
TEMPLATES = {
    "strict": HERE / "prompt" / "ctrs_evaluation.md",
    "relaxed": HERE / "prompt" / "ctrs_evaluation_relaxed.md",  # no "any deficiency -> 4 or lower"
    # relaxed + "rate only the therapist; don't deduct for client resistance"
    "therapist_only": HERE / "prompt" / "ctrs_evaluation_therapist_only.md",
}
CRITERIA_MD = HERE / "prompt" / "ctrs_criteria_sad.md"

DEFAULT_THRESHOLD = 5.0
TEMPERATURE = 0
MAX_PARSE_ATTEMPTS = 3

SCORE_RE = re.compile(r"^\W*(?:score\W*)?([0-6])(?!\d)", re.I)


# ---------- prompts ----------

def load_items() -> dict:
    """{item_name: (question, criteria)} from prompt/ctrs_criteria_sad.md."""
    text = CRITERIA_MD.read_text(encoding="utf-8")
    parts = re.split(r"^## (\w+)\s*$", text, flags=re.M)
    items = {}
    for name, body in zip(parts[1::2], parts[2::2]):
        m = re.search(r"\[Evaluation Question\]\s*(.+?)\s*\[criteria\]\s*(.+)", body, re.S)
        if not m:
            raise ValueError(f"{CRITERIA_MD.name}: section {name!r} needs [Evaluation Question] and [criteria]")
        items[name] = (m.group(1).strip(), m.group(2).strip())
    if len(items) != 6:
        raise ValueError(f"{CRITERIA_MD.name}: expected 6 items, found {list(items)}")
    return items


def conversation_text(rec: dict) -> str:
    return "\n".join(f"{u['speaker']}: {u['text']}" for u in rec["dialogue"])


def build_prompt(template: str, conversation: str, question: str, criteria: str) -> str:
    # replace() rather than format(): dialogues may contain braces
    return (template.replace("{conversation}", conversation)
                    .replace("{question}", question)
                    .replace("{criteria}", criteria))


def key(rec: dict) -> str:
    return f"{rec['row_id']}-{rec['technique_idx']}-{rec['attitude']}"


# ---------- API ----------

def judge_config(provider: str, model_arg):
    """Return (api_key, base_url, model) for the chosen provider."""
    if provider == "claude-cli":  # Claude subscription through the signed-in CLI, no key
        return None, None, model_arg or os.getenv("CTRS_MODEL") or "haiku"
    if provider == "qwen":
        key, url, model = os.getenv("QWEN_API_KEY"), os.getenv("QWEN_BASE_URL"), os.getenv("QWEN_MODEL")
        missing = [n for n, v in [("QWEN_API_KEY", key), ("QWEN_BASE_URL", url), ("QWEN_MODEL", model)] if not v]
        if missing:
            sys.exit(f"{', '.join(missing)} not set. Put them in qwen_connecting/.env")
    else:
        key, url, model = os.getenv("OPENAI_API_KEY"), os.getenv("OPENAI_BASE_URL") or None, "gpt-3.5-turbo"
        if not key:
            sys.exit("OPENAI_API_KEY not set. Add it to .env in this folder (or qwen_connecting/.env).")
    return key, url, model_arg or os.getenv("CTRS_MODEL") or model


def make_client(provider, api_key, base_url):
    if provider == "claude-cli":
        sys.path.insert(0, str(ROOT))
        from generate_dialogues import ClaudeCLI  # same CLI wrapper the dialogues were made with
        cli = ClaudeCLI()
        print(f"claude CLI: {cli.exe}")
        return cli
    from openai import OpenAI
    return OpenAI(api_key=api_key, base_url=base_url, timeout=600)


def chat(client, model: str, prompt: str) -> str:
    for attempt in range(6):
        try:
            if hasattr(client, "run"):  # ClaudeCLI; no temperature option, SystemExit is not retried
                return client.run(model, prompt, timeout=600)
            resp = client.chat.completions.create(
                model=model, temperature=TEMPERATURE,
                messages=[{"role": "user", "content": prompt}],
            )
            return (resp.choices[0].message.content or "").strip()
        except Exception as e:  # rate limits, timeouts
            wait = 2 ** attempt * 5
            print(f"    [api error] {type(e).__name__}: {str(e)[:150]} -> retry in {wait}s")
            time.sleep(wait)
    raise RuntimeError("API failed 6 times in a row")


def score_item(client, model, prompt):
    """Return (score, explanation, raw). score is None if the reply never parsed."""
    raw = ""
    for _ in range(MAX_PARSE_ATTEMPTS):
        raw = chat(client, model, prompt)
        m = SCORE_RE.match(raw)
        if m:
            expl = raw[m.end():].lstrip(" *,.:;-\n").strip()
            return int(m.group(1)), expl, raw
    return None, "", raw


def score_dialogue(client, model, template, items, rec) -> dict:
    conv = conversation_text(rec)
    out = {"key": key(rec), "row_id": rec["row_id"], "technique_idx": rec["technique_idx"],
           "technique": rec["technique"], "attitude": rec["attitude"], "judge_model": model,
           "scores": {}, "explanations": {}, "unparsed": {}}
    for name, (q, c) in items.items():
        s, expl, raw = score_item(client, model, build_prompt(template, conv, q, c))
        if s is None:
            out["unparsed"][name] = raw[:500]
        else:
            out["scores"][name] = s
            out["explanations"][name] = expl
    out["complete"] = len(out["scores"]) == len(items)
    out["mean"] = round(sum(out["scores"].values()) / len(items), 3) if out["complete"] else None
    return out


# ---------- main ----------

def load_jsonl(path: Path) -> list:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def write_jsonl(path: Path, rows: list):
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", nargs="?", default=str(DEFAULT_INPUT))
    ap.add_argument("--provider", choices=["qwen", "openai", "claude-cli"], default="qwen",
                    help="qwen = lab server (default), openai = GPT-3.5, claude-cli = Claude subscription")
    ap.add_argument("--model", default=None,
                    help="judge model (default: CTRS_MODEL, else QWEN_MODEL / gpt-3.5-turbo)")
    ap.add_argument("--template", choices=list(TEMPLATES), default="strict",
                    help="strict = original template; relaxed = without 'any deficiency -> 4 or lower'; "
                         "therapist_only = relaxed + don't deduct for client resistance")
    ap.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    ap.add_argument("--limit", type=int, default=None, help="score only the first N dialogues")
    ap.add_argument("--workers", type=int, default=4, help="dialogues scored in parallel")
    ap.add_argument("--dry-run", action="store_true", help="print one prompt and exit")
    args = ap.parse_args()

    src = Path(args.input)
    # each template writes its own folder, so runs with different templates never overwrite each other
    out_dir = OUT_ROOT / args.template
    out_dir.mkdir(parents=True, exist_ok=True)
    scores_path = out_dir / "scores.jsonl"
    pass_path = out_dir / "pass.jsonl"
    reject_path = out_dir / "reject.jsonl"

    template = TEMPLATES[args.template].read_text(encoding="utf-8")
    items = load_items()
    records = load_jsonl(src)
    if len({key(r) for r in records}) != len(records):
        sys.exit("Duplicate (row_id, technique_idx, attitude) in input.")

    if args.dry_run:
        q, c = next(iter(items.values()))
        print(build_prompt(template, conversation_text(records[0]), q, c))
        print(f"\n--- {len(records)} dialogues x {len(items)} items = {len(records) * len(items)} calls")
        return

    from dotenv import load_dotenv
    load_dotenv(ROOT / "qwen_connecting" / ".env")
    load_dotenv(ROOT / ".env")
    api_key, base_url, model = judge_config(args.provider, args.model)

    # cached complete scores; --limit restricts the run to the first N input dialogues
    # only scores from this judge model count, so judges never mix in one pass/reject split
    done = {s["key"]: s for s in load_jsonl(scores_path)
            if s.get("complete") and s.get("judge_model") == model}
    if args.limit is not None:
        records = records[:args.limit]
    todo = [r for r in records if key(r) not in done]

    print(f"input={src.name}  model={model}  threshold={args.threshold}")
    print(f"{len(records)} dialogues, {len(done)} already scored, {len(todo)} to score "
          f"({len(todo) * len(items)} API calls)")

    if todo:
        client = make_client(args.provider, api_key, base_url)
        lock = threading.Lock()
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {pool.submit(score_dialogue, client, model, template, items, r): r for r in todo}
            for i, fut in enumerate(as_completed(futs), 1):
                s = fut.result()
                with lock:
                    with scores_path.open("a", encoding="utf-8") as f:
                        f.write(json.dumps(s, ensure_ascii=False) + "\n")
                if s["complete"]:
                    done[s["key"]] = s
                    print(f"  [{i}/{len(todo)}] {s['key']}  mean={s['mean']}  {s['scores']}")
                else:
                    print(f"  [{i}/{len(todo)}] {s['key']}  UNPARSED items: {list(s['unparsed'])} (re-run to retry)")

    # split by threshold (only dialogues with all 6 scores)
    passed, rejected, missing = [], [], 0
    for r in records:
        s = done.get(key(r))
        if not s:
            missing += 1
            continue
        rec = {**r, "ctrs_scores": s["scores"], "ctrs_mean": s["mean"], "ctrs_judge": s["judge_model"]}
        (passed if s["mean"] >= args.threshold else rejected).append(rec)
    write_jsonl(pass_path, passed)
    write_jsonl(reject_path, rejected)

    scored = passed + rejected
    print(f"\nscored   : {len(scored)} / {len(records)}" + (f"  ({missing} not scored yet)" if missing else ""))
    print(f"passed   : {len(passed)}  (mean >= {args.threshold})  -> {pass_path.relative_to(HERE)}")
    print(f"rejected : {len(rejected)}  -> {reject_path.relative_to(HERE)}")
    if scored:
        print("item means:")
        for name in items:
            vals = [r["ctrs_scores"][name] for r in scored]
            print(f"  {name:28s} {sum(vals) / len(vals):.2f}")
        means = sorted(r["ctrs_mean"] for r in scored)
        for t in (4.0, 4.5, 5.0, 5.5):
            print(f"  would pass at threshold {t}: {sum(m >= t for m in means)}")


if __name__ == "__main__":
    main()

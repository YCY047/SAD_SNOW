"""
Script-mode dialogue generation (CACTUS-style), 9 dialogues per intake form.

    1 intake form → 3 CBT techniques (sad_intakes_top3techniques.csv)
        for each technique: 1 counseling plan  (prompt/counseling_planning.md)
            for each attitude (positive / neutral / negative): 1 dialogue
                                                    (prompt/dialogue_generation.md)
    = 3 plans and 3 x 3 = 9 dialogues per intake form

Results are appended to JSONL files as they finish, so the script can be
stopped and re-run: anything already done is skipped.

Usage:
    python generate_dialogues.py --dry-run          # print the first prompts, no API calls
    python generate_dialogues.py --limit 1          # first intake only (3 plans, 9 dialogues)
    python generate_dialogues.py                    # everything
    python generate_dialogues.py --only-plans       # plans only

Environment (qwen_connecting/.env, or .env in this folder):
    --provider qwen (default, lab server):
        QWEN_API_KEY, QWEN_BASE_URL, QWEN_MODEL     required
    --provider openai (GPT-4o):
        OPENAI_API_KEY required, OPENAI_BASE_URL optional
    --provider claude-cli (Claude subscription, no API key):
        sign the CLI in once; CLAUDE_MODEL optional (default sonnet),
        CLAUDE_CLI optional path to claude.exe
    PLAN_MODEL / DIALOGUE_MODEL     optional overrides of the model name (qwen / openai)
"""

import argparse
import json
import os
import re
import time
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent
PROMPTS = BASE / "prompt"
DATA = BASE / "data"

INTAKE_XLSX = DATA / "intake_forms" / "sad_intakes_50_revised.xlsx"
TECHNIQUES_CSV = DATA / "sad_intakes_top3techniques.csv"
ATTITUDES_MD = PROMPTS / "cactus_original" / "attitude_instructions.md"

PLANS_OUT = DATA / "sad_plans_per_technique.jsonl"
DIALOGUES_OUT = DATA / "sad_dialogues.jsonl"
DIALOGUES_CSV = DATA / "sad_dialogues.csv"

INTAKE_SECTIONS = [
    "1. Basic Information",
    "2. Presenting Seasonal Symptoms & Daily Impact",
    "3. Reason for Seeking Guidance",
    "4. Personal Coping Habits & Seasonal Patterns",
    "5. Daily Functioning & Social Support",
    "6. Someone I Can Turn To",
]
ATTITUDES = ["positive", "neutral", "negative"]
N_TECHNIQUES = 3

# Kept dialogues: 20-35 exchanges (CACTUS filter range); the prompt asks for 20-25.
MIN_EXCHANGES, MAX_EXCHANGES = 20, 35
MAX_ATTEMPTS = 3
TEMPERATURE = 0.7


# ---------- loading ----------

def fill(template: str, **values) -> str:
    """Replace {name} placeholders; str.format would choke on other braces."""
    for k, v in values.items():
        template = template.replace("{" + k + "}", str(v))
    left = re.findall(r"\{[a-z_]+\}", template)
    if left:
        raise ValueError(f"Unfilled placeholders: {sorted(set(left))}")
    return template


def load_attitudes() -> dict:
    text = ATTITUDES_MD.read_text(encoding="utf-8")
    parts = re.split(r"^## (\w+)\s*$", text, flags=re.M)
    found = {parts[i].strip(): parts[i + 1].strip() for i in range(1, len(parts), 2)}
    missing = [a for a in ATTITUDES if a not in found]
    if missing:
        raise ValueError(f"Attitudes missing from {ATTITUDES_MD.name}: {missing}")
    return {a: found[a] for a in ATTITUDES}


def build_intake_form(row) -> str:
    blocks = []
    for col in INTAKE_SECTIONS:
        val = row.get(col)
        if pd.notna(val) and str(val).strip():
            blocks.append(f"<{col}>\n{str(val).strip()}")
    return "\n\n".join(blocks)


def load_cases() -> list:
    intakes = pd.read_excel(INTAKE_XLSX, sheet_name="Revised Intake Forms")
    # generation_status mixes "generated" / "GENERATED" / "completed"; all are usable.
    # Only drop intakes flagged as unsuitable.
    intakes = intakes[intakes["unsuitable_reason"].isna()]
    techs = pd.read_csv(TECHNIQUES_CSV, encoding="utf-8-sig")
    df = intakes.merge(techs, on="row_id", how="inner")

    dropped = set(intakes["row_id"]) ^ set(df["row_id"])
    if dropped:
        print(f"[warn] row_ids without both an intake and techniques, skipped: {sorted(dropped)}")

    cases = []
    for _, r in df.iterrows():
        techniques = []
        for i in range(1, N_TECHNIQUES + 1):
            name = r.get(f"selected_technique_{i}")
            if pd.isna(name) or not str(name).strip():
                raise ValueError(f"row_id {r['row_id']}: selected_technique_{i} is empty")
            techniques.append({
                "technique_idx": i,
                "technique": str(name).strip(),
                "rationale": str(r.get(f"rationale_{i}", "") or "").strip(),
            })
        cases.append({
            "row_id": int(r["row_id"]),
            "thought": str(r["source_thought"]).strip(),
            "intake_form": build_intake_form(r),
            "techniques": techniques,
        })
    return cases


def load_done(path: Path, key_fn) -> dict:
    done = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                if rec.get("status") == "ok":
                    done[key_fn(rec)] = rec
    return done


def append(path: Path, rec: dict):
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


# ---------- LLM ----------

class ClaudeCLI:
    """Runs prompts through the Claude Code CLI (`claude -p`), on the signed-in Claude subscription.

    Each call is a fresh, tool-less session with a neutral system prompt, run in an
    empty folder so no project or user CLAUDE.md, settings or MCP servers leak in.
    """

    SYSTEM_PROMPT = "You are a careful writing assistant. Follow the user's instructions exactly and output only what they ask for."

    def __init__(self):
        import tempfile
        self.exe = self.find_exe()
        self.workdir = Path(tempfile.mkdtemp(prefix="claude_cli_gen_"))

    @staticmethod
    def find_exe() -> str:
        import shutil
        if os.getenv("CLAUDE_CLI"):
            return os.getenv("CLAUDE_CLI")
        found = shutil.which("claude")
        if found:
            return found
        # The copy bundled with the Claude desktop app (folder name changes with updates).
        root = Path(os.getenv("LOCALAPPDATA", "")) / "Claude-Data"
        cands = list(root.glob("*/claude-code/*/*/claude.exe"))
        if not cands:
            raise SystemExit("Claude CLI not found. Install Claude Code or set CLAUDE_CLI to the path of claude.exe.")
        ver = lambda p: tuple(int(x) for x in re.findall(r"\d+", p.parent.parent.name))
        return str(max(cands, key=ver))

    def run(self, model: str, prompt: str, timeout: int = 1800) -> str:
        import subprocess
        args = [self.exe, "-p", "--model", model, "--system-prompt", self.SYSTEM_PROMPT,
                "--tools", "", "--strict-mcp-config", "--setting-sources", "",
                "--no-session-persistence", "--output-format", "json"]
        p = subprocess.run(args, input=prompt, capture_output=True, text=True, encoding="utf-8",
                           cwd=self.workdir, timeout=timeout)
        try:
            out = json.loads(p.stdout)
        except json.JSONDecodeError:
            raise RuntimeError(f"claude CLI exit {p.returncode}: {(p.stdout or p.stderr)[:300]}")
        if out.get("is_error"):
            msg = str(out.get("result") or out.get("api_error"))
            if out.get("api_error") == "no_credential" or "login" in msg.lower():
                raise SystemExit(f"Claude CLI is not signed in ({msg}). Run:  & \"{self.exe}\" auth login   (or start it and type /login)")
            if "limit" in msg.lower():
                raise SystemExit(f"Claude usage limit reached: {msg}\nRe-run the same command later; finished items are kept.")
            raise RuntimeError(f"claude CLI error: {msg[:300]}")
        return (out.get("result") or "").strip()


def make_client(provider: str):
    """Return (client, plan_model, dialogue_model)."""
    load_dotenv(BASE / "qwen_connecting" / ".env")
    load_dotenv(BASE / ".env")

    if provider == "claude-cli":
        cli = ClaudeCLI()
        model = os.getenv("CLAUDE_MODEL", "sonnet")
        print(f"provider=claude-cli  exe={cli.exe}  model={model}")
        return cli, model, model

    from openai import OpenAI
    if provider == "qwen":
        key, url, model = os.getenv("QWEN_API_KEY"), os.getenv("QWEN_BASE_URL"), os.getenv("QWEN_MODEL")
        missing = [n for n, v in [("QWEN_API_KEY", key), ("QWEN_BASE_URL", url), ("QWEN_MODEL", model)] if not v]
        if missing:
            raise SystemExit(f"{', '.join(missing)} not set. Put them in qwen_connecting/.env")
        plan_model = os.getenv("PLAN_MODEL", model)
        dlg_model = os.getenv("DIALOGUE_MODEL", model)
    else:
        key, url = os.getenv("OPENAI_API_KEY"), os.getenv("OPENAI_BASE_URL") or None
        if not key:
            raise SystemExit("OPENAI_API_KEY not set (.env in this folder or qwen_connecting/.env).")
        plan_model = os.getenv("PLAN_MODEL", "gpt-4o")
        dlg_model = os.getenv("DIALOGUE_MODEL", "gpt-4o")

    print(f"provider={provider}  base_url={url or 'default'}  plan_model={plan_model}  dialogue_model={dlg_model}")
    return OpenAI(api_key=key, base_url=url, timeout=600), plan_model, dlg_model


def chat(client, model: str, prompt: str) -> str:
    for attempt in range(5):
        try:
            if isinstance(client, ClaudeCLI):  # SystemExit (not signed in, usage limit) is not retried
                return client.run(model, prompt)
            resp = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=TEMPERATURE,
            )
            return (resp.choices[0].message.content or "").strip()
        except Exception as e:  # rate limits, timeouts
            wait = 2 ** attempt * 5
            print(f"    [api error] {type(e).__name__}: {e} -> retry in {wait}s")
            time.sleep(wait)
    raise RuntimeError("API failed 5 times in a row")


# ---------- dialogue checks ----------

UTT_RE = re.compile(r"^(Counselor|Client):\s*(.+)$")


def parse_dialogue(text: str):
    """Return (utterances, problems)."""
    utts, problems = [], []
    for line in text.splitlines():
        line = line.strip().strip("*").strip()
        if not line:
            continue
        m = UTT_RE.match(line)
        if m:
            utts.append({"speaker": m.group(1), "text": m.group(2).strip()})
        elif utts:  # wrapped continuation of the previous utterance
            utts[-1]["text"] += " " + line
        else:
            problems.append(f"text before first utterance: {line[:60]!r}")

    if not utts:
        return utts, problems + ["no utterances"]
    if utts[0]["speaker"] != "Counselor":
        problems.append("does not start with Counselor")
    for a, b in zip(utts, utts[1:]):
        if a["speaker"] == b["speaker"]:
            problems.append("two consecutive utterances by the same speaker")
            break
    n = sum(u["speaker"] == "Counselor" for u in utts)
    if not MIN_EXCHANGES <= n <= MAX_EXCHANGES:
        problems.append(f"{n} exchanges, outside {MIN_EXCHANGES}-{MAX_EXCHANGES}")
    return utts, problems


def warnings_for(utts, technique: str) -> list:
    """Soft checks, recorded but not rejected."""
    counselor = " ".join(u["text"] for u in utts if u["speaker"] == "Counselor").lower()
    warns = []
    for term in [technique.lower(), "seasonal affective disorder", "psychoeducation",
                 "behavioral activation", "catastrophizing", "light therapy", "medication"]:
        if term in counselor:
            warns.append(f"counselor says {term!r}")
    return warns


# ---------- main ----------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, help="only the first N intake forms")
    ap.add_argument("--dry-run", action="store_true", help="print prompts for the first case, no API calls")
    ap.add_argument("--only-plans", action="store_true")
    ap.add_argument("--provider", choices=["qwen", "openai", "claude-cli"], default="qwen",
                    help="qwen = lab server (QWEN_* in .env), openai = GPT-4o (OPENAI_* in .env), "
                         "claude-cli = Claude subscription through the Claude Code CLI")
    args = ap.parse_args()

    plan_tpl = (PROMPTS / "counseling_planning.md").read_text(encoding="utf-8")
    dlg_tpl = (PROMPTS / "dialogue_generation.md").read_text(encoding="utf-8")
    attitudes = load_attitudes()
    cases = load_cases()
    if args.limit:
        cases = cases[: args.limit]
    print(f"{len(cases)} intake forms -> {len(cases) * 3} plans, {len(cases) * 9} dialogues")

    if args.dry_run:
        c, t = cases[0], cases[0]["techniques"][0]
        plan_prompt = fill(plan_tpl, intake_form=c["intake_form"], thought=c["thought"],
                           cbt_technique=t["technique"], rationale=t["rationale"])
        dlg_prompt = fill(dlg_tpl, intake_form=c["intake_form"], thought=c["thought"],
                          cbt_technique=t["technique"], counseling_plan="<PLAN FROM STAGE 1>",
                          attitude="negative", attitude_description=attitudes["negative"])
        print("=" * 30, "PLAN PROMPT", "=" * 30)
        print(plan_prompt)
        print("=" * 30, "DIALOGUE PROMPT", "=" * 30)
        print(dlg_prompt)
        print("=" * 30, "JOBS FOR THIS INTAKE", "=" * 30)
        for t in c["techniques"]:
            for a in ATTITUDES:
                print(f"  row {c['row_id']} | technique {t['technique_idx']} {t['technique']:<32} | {a}")
        return

    client, plan_model, dlg_model = make_client(args.provider)

    # Qwen keeps the original file names; other providers get their own files
    # (e.g. data/sad_dialogues_gpt-4o.jsonl) so the two runs never mix or skip each other.
    global PLANS_OUT, DIALOGUES_OUT, DIALOGUES_CSV
    if args.provider != "qwen":
        tag = re.sub(r"[^A-Za-z0-9._-]+", "-", dlg_model)
        if args.provider == "claude-cli" and not tag.startswith("claude"):
            tag = f"claude-{tag}"  # e.g. sonnet -> claude-sonnet
        PLANS_OUT = PLANS_OUT.with_name(f"{PLANS_OUT.stem}_{tag}{PLANS_OUT.suffix}")
        DIALOGUES_OUT = DIALOGUES_OUT.with_name(f"{DIALOGUES_OUT.stem}_{tag}{DIALOGUES_OUT.suffix}")
        DIALOGUES_CSV = DIALOGUES_CSV.with_name(f"{DIALOGUES_CSV.stem}_{tag}{DIALOGUES_CSV.suffix}")
    print(f"writing to {PLANS_OUT.relative_to(BASE)} and {DIALOGUES_OUT.relative_to(BASE)}")

    plan_key = lambda r: (r["row_id"], r["technique_idx"])
    dlg_key = lambda r: (r["row_id"], r["technique_idx"], r["attitude"])
    plans = load_done(PLANS_OUT, plan_key)
    dialogues = load_done(DIALOGUES_OUT, dlg_key)

    for ci, c in enumerate(cases, 1):
        print(f"[{ci}/{len(cases)}] row_id {c['row_id']}")
        for t in c["techniques"]:
            pk = (c["row_id"], t["technique_idx"])
            if pk not in plans:
                prompt = fill(plan_tpl, intake_form=c["intake_form"], thought=c["thought"],
                              cbt_technique=t["technique"], rationale=t["rationale"])
                plan = chat(client, plan_model, prompt)
                rec = {"row_id": c["row_id"], "technique_idx": t["technique_idx"],
                       "technique": t["technique"], "rationale": t["rationale"],
                       "model": plan_model, "status": "ok" if plan else "failed", "plan": plan}
                append(PLANS_OUT, rec)
                if not plan:
                    print(f"  plan {t['technique']}: EMPTY, skipping its dialogues")
                    continue
                plans[pk] = rec
                print(f"  plan {t['technique']}: done")
            if args.only_plans:
                continue

            for att in ATTITUDES:
                dk = (c["row_id"], t["technique_idx"], att)
                if dk in dialogues:
                    continue
                prompt = fill(dlg_tpl, intake_form=c["intake_form"], thought=c["thought"],
                              cbt_technique=t["technique"], counseling_plan=plans[pk]["plan"],
                              attitude=att, attitude_description=attitudes[att])
                for attempt in range(1, MAX_ATTEMPTS + 1):
                    raw = chat(client, dlg_model, prompt)
                    utts, problems = parse_dialogue(raw)
                    if not problems:
                        break
                    print(f"  dialogue {t['technique']} / {att}: attempt {attempt} rejected: {problems}")
                rec = {
                    "row_id": c["row_id"], "technique_idx": t["technique_idx"],
                    "technique": t["technique"], "attitude": att, "model": dlg_model,
                    "status": "ok" if not problems else "failed", "problems": problems,
                    "warnings": warnings_for(utts, t["technique"]),
                    "n_exchanges": sum(u["speaker"] == "Counselor" for u in utts),
                    "attempts": attempt, "dialogue": utts, "raw": raw,
                }
                append(DIALOGUES_OUT, rec)
                if rec["status"] == "ok":
                    dialogues[dk] = rec
                print(f"  dialogue {t['technique']} / {att}: {rec['status']} "
                      f"({rec['n_exchanges']} exchanges){' WARN ' + str(rec['warnings']) if rec['warnings'] else ''}")

    if args.only_plans:
        return

    # ---------- completeness: every intake must have 9 dialogues ----------
    incomplete = {}
    for c in cases:
        have = [k for k in dialogues if k[0] == c["row_id"]]
        if len(have) != N_TECHNIQUES * len(ATTITUDES):
            missing = [(t["technique"], a) for t in c["techniques"] for a in ATTITUDES
                       if (c["row_id"], t["technique_idx"], a) not in dialogues]
            incomplete[c["row_id"]] = missing
    total = sum(1 for k in dialogues if k[0] in {c["row_id"] for c in cases})
    print(f"\n{total}/{len(cases) * 9} dialogues ok")
    if incomplete:
        print("Intakes without all 9 dialogues (re-run the script to retry):")
        for rid, miss in incomplete.items():
            print(f"  row_id {rid}: missing {miss}")
    else:
        print("Every intake has 9 dialogues (3 techniques x 3 attitudes).")

    rows = [{
        "row_id": r["row_id"], "technique_idx": r["technique_idx"], "technique": r["technique"],
        "attitude": r["attitude"], "n_exchanges": r["n_exchanges"],
        "warnings": "; ".join(r["warnings"]),
        "dialogue": "\n".join(f"{u['speaker']}: {u['text']}" for u in r["dialogue"]),
    } for r in sorted(dialogues.values(), key=lambda r: (r["row_id"], r["technique_idx"], ATTITUDES.index(r["attitude"])))]
    pd.DataFrame(rows).to_csv(DIALOGUES_CSV, index=False, encoding="utf-8-sig")
    print(f"Saved {DIALOGUES_CSV.relative_to(BASE)}")


if __name__ == "__main__":
    main()

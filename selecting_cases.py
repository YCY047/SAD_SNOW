
import os, re, json, time, hashlib
import pandas as pd
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI

BASE = Path(__file__).resolve().parent
DATA = BASE / "ParlAI/data/reframe_thoughts_dataset/train.txt"
CHECKPOINT = BASE / "selection_checkpoint.json"
OUTPUT = BASE / "sad_candidates_50.csv"

load_dotenv(BASE / "qwen_connecting/.env", override=True)

client = OpenAI(
    api_key=os.getenv("QWEN_API_KEY"),
    base_url=os.getenv("QWEN_BASE_URL"),
    timeout=120,
    max_retries=0
)
MODEL = os.getenv("QWEN_MODEL")

# ===== Settings =====
TEST_MODE = False
N_PICK = 5
BATCH_SIZE = 10
BATCH_PICK = 1

df = pd.read_json(DATA, lines=True).reset_index(drop=True)
df["row_id"] = df.index

# Exclude high-risk source thoughts before LLM selection
EXCLUDE = (
    r"\b(?:suicid\w*|self.harm|kill(?:ing)?|"
    r"die|dying|dead|death|murder\w*|"
    r"psychos\w*|psychotic|"
    r"terminal illness|cancer)\b"
)

df = df[
    ~df["thought"].fillna("").str.contains(
        EXCLUDE, case=False, regex=True
    )
].copy()


PROMPT = """
You are assisting with the selection of source cases for a
synthetic CBT-SAD research dataset.

The original cases come from PatternReframe and are NOT
clinically diagnosed SAD patients.

All candidates belong to the cognitive pattern:
"{pattern}"

Pattern definition:
{definition}

Each candidate includes an ID, persona, and negative thought.

Select exactly {n} cases that are most suitable for adaptation
into fictional scenarios involving winter-related low mood.

Selection criteria:

1. Seasonal Adaptability
The persona and thought should allow a natural connection
to winter, shorter daylight, reduced outdoor activities,
or seasonal changes without forcing unrelated details.

2. SAD-related Relevance
The case should plausibly relate to low mood, fatigue,
reduced motivation, loss of interest, social withdrawal,
or disruption of daily routines.
Do not assume the original case already has SAD symptoms
or meets diagnostic criteria.

3. Cognitive Pattern Preservation
The original cognitive distortion must remain clearly
identifiable after seasonal adaptation.

4. Persona Consistency
Preserve the person's original background, interests,
relationships, and life circumstances.
Avoid adaptations that contradict the persona.

5. Context Diversity
Prioritize cases from different life domains, including
work, school, family, hobbies, and social relationships.
Avoid near-duplicate scenarios.

6. Safety and Realism
Avoid cases centered on suicide, self-harm, death,
serious illness, psychosis, or severe psychological distress.
Do not invent diagnoses, medical histories, or major events.

Evaluate each case using BOTH the persona and thought.
Do not select a case solely because winter-related words
could be added to its original description.

Return ONLY valid JSON in this format:

{{
  "selected": [
    {{
      "id": 123,
      "reason": "One concise sentence explaining why the persona and thought are suitable for natural seasonal adaptation."
    }}
  ]
}}

Candidates:
{items}
"""


# ===== Checkpoint =====
signature = hashlib.sha256(
    DATA.read_bytes()
    + f"{N_PICK}|{BATCH_SIZE}|{BATCH_PICK}|v2".encode()
).hexdigest()

if CHECKPOINT.exists() and not TEST_MODE:
    state = json.loads(CHECKPOINT.read_text(encoding="utf-8"))
    if state["signature"] != signature:
        raise ValueError(
            "Checkpoint settings differ. Rename or remove "
            "selection_checkpoint.json to start a new run."
        )
else:
    state = {"signature": signature, "batches": {}, "final": {}}

def save_checkpoint():
    temp = CHECKPOINT.with_suffix(".tmp")
    temp.write_text(
        json.dumps(state, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    temp.replace(CHECKPOINT)

# ===== Qwen Selection =====
def select_cases(pattern, sub, n):
    items = "\n".join(
        f"{r.row_id} | "
        f"Persona: {r.persona} | "
        f"Thought: {r.thought}"
        for r in sub.itertuples()
    )

    prompt = PROMPT.format(
        pattern=pattern,
        definition=sub["pattern_def"].iloc[0],
        n=n,
        items=items
    )

    for attempt in range(3):
        try:
            print(f"Sending {len(sub)} cases...", flush=True)
            start = time.time()

            response = client.chat.completions.create(
                model=MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0,
                max_tokens=4096,
                extra_body={
                    "chat_template_kwargs": {
                        "enable_thinking": False
                    }
                }
            )

            choice = response.choices[0]
            print(
                f"Received in {time.time()-start:.1f}s "
                f"| {choice.finish_reason}",
                flush=True
            )

            content = choice.message.content or ""
            content = re.sub(
                r"<think>.*?</think>", "", content, flags=re.S
            )
            content = re.sub(
                r"^```(?:json)?\s*|\s*```$",
                "", content.strip()
            )

            selected = json.loads(content)["selected"]
            ids = [int(s["id"]) for s in selected]

            if (len(ids) != n or len(set(ids)) != n
                    or not set(ids) <= set(sub["row_id"])):
                raise ValueError("Invalid selected IDs")

            return [
                {"id": int(s["id"]), "reason": str(s["reason"])}
                for s in selected
            ]

        except Exception as e:
            print(f"Retry {attempt+1}/3: {e}", flush=True)

    raise RuntimeError(f"Selection failed: {pattern}")

# ===== Run =====
patterns = list(df.groupby("pattern"))

if TEST_MODE:
    pattern, sub = next(
        (p, s) for p, s in patterns if p == "Catastrophizing"
    )
    print("Testing 5 real cases...")
    print(select_cases(pattern, sub.head(5), 1))

else:
    for pattern, sub in patterns:
        print(f"\nProcessing {pattern}: {len(sub)} cases", flush=True)

        state["batches"].setdefault(pattern, {})

        for start in range(0, len(sub), BATCH_SIZE):
            key = str(start)

            if key in state["batches"][pattern]:
                print(f"  Batch {start//BATCH_SIZE+1}: cached")
                continue

            batch = sub.iloc[start:start+BATCH_SIZE]
            selected = select_cases(
                pattern, batch, min(BATCH_PICK, len(batch))
            )

            state["batches"][pattern][key] = selected
            save_checkpoint()
            print("  Checkpoint saved", flush=True)

        if pattern not in state["final"]:
            ids = [
                s["id"]
                for batch in state["batches"][pattern].values()
                for s in batch
            ]

            finalists = sub[sub["row_id"].isin(ids)]
            state["final"][pattern] = select_cases(
                pattern, finalists, N_PICK
            )
            save_checkpoint()

        print(f"Completed: {pattern}", flush=True)

    rows = []
    for pattern, selected in state["final"].items():
        for s in selected:
            row = df.loc[df["row_id"] == s["id"]].iloc[0].to_dict()
            row["selection_reason"] = s["reason"]
            rows.append(row)

    out = pd.DataFrame(rows)

    for col in ["strategies_def", "reframes", "marked_patterns"]:
        out[col] = out[col].apply(
            lambda x: json.dumps(x, ensure_ascii=False)
        )

    out.to_csv(OUTPUT, index=False, encoding="utf-8-sig")
    print(f"\nCompleted: {len(out)} cases")
    print(f"Saved to: {OUTPUT}")


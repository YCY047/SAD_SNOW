# CACTUS original script-generation prompts (English)

Source: Lee et al., *CACTUS: Towards Psychological Counseling Conversations using Cognitive Behavioral Theory*, Findings of EMNLP 2024, Appendix Figures 16–19.
The paper prints these prompts as images; they were transcribed word for word, original typos included ("ans", "Generated the type", "informations").

## Pipeline

```
PatternReframe: persona + thought + patterns + reframes
   │
   ├─ 1_intake_form_generation.md   (Fig. 16)  → intake form
   ├─ 2_cbt_technique_selection.md  (Fig. 17)  → 3 CBT techniques
   │        for each of the 3 techniques:
   ├─ 3_counseling_planning.md      (Fig. 18)  → technique name + step-by-step plan
   │        for each of the 3 attitudes:
   └─ 4_dialogue_generation.md      (Fig. 19)  → one ~20-turn dialogue
```

One intake form → 3 techniques × 3 attitudes = 9 dialogues
(confirmed in the released training set LangAGI-Lab/cactus).

## Variables

| File | Variable | Filled with |
|---|---|---|
| 1 | `{example}` | One full worked example (persona/thought/patterns + intake form). The paper does not print it. |
| 1 | `{persona}` `{thought}` `{patterns}` | PatternReframe fields |
| 2 | `{thought}` `{pattern}` `{reframes}` | PatternReframe fields (reframes = the reframed thoughts) |
| 3 | `{intake_form}` | Output of step 1 |
| 3 | `{cbt_technique}` | ONE technique from step 2's output |
| 4 | `{situation}` | The intake form |
| 4 | `{plan}` | Output of step 3 |
| 4 | `{attitude}` | One paragraph from `attitude_instructions.md` |

## Notes

- Name, gender and age are left out of the step-1 output on purpose (the prompt says so). The paper adds them afterwards, with names drawn at random from a directory.
- `attitude_instructions.md` is copied verbatim from the `attitude_instruction` field of the official test file (`resource/dataset/evaluation.json` in github.com/coding-groot/cactus). The paper describes the same behaviours (Table 8) for dataset generation, but its exact generation-time wording is not published.
- Models used in the paper: GPT-3.5 for steps 1–3 and GPT-4o for step 4 (script mode).
- Filtering after step 4 (not a prompt here): keep 20–35 turns, require `Counselor:`/`Client:` prefixes, then score 6 CTRS items (0–6) and drop dialogues averaging below 5.0.
- Step 3's example intake form uses different headings (`<Reason for Seeking Therapy>` and others) from what step 1 produces. That mismatch is in the original.

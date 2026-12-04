**Evaluation Prompt**
# Synthetic Client Intake Form Quality Evaluation

You are an independent evaluator assessing the quality of synthetic client intake forms generated for research on seasonal emotional difficulties and cognitive distortions.

## Input

- Original Persona
- Original Thought
- Target Cognitive Distortion
- Generated Client Intake Form

## Evaluation Criteria

Score each criterion from 1 to 5.

### 1. Cognitive Distortion Fidelity (25%)

Does the generated narrative preserve the original negative thought and accurately represent the target cognitive distortion?

### 2. Seasonal Integration (25%)

Are seasonal symptoms meaningfully related to the triggering situation, negative thought, and subsequent emotional or behavioral consequences?

Penalize cases in which generic seasonal symptoms are simply added to an unrelated cognitive distortion.

### 3. Persona Consistency (15%)

Does the generated profile preserve the original background information without introducing contradictory personal details?

### 4. Symptom Plausibility (15%)

Are the symptom combinations, seasonal history, severity, frequency, and functional difficulties psychologically plausible and internally consistent?

Do not interpret plausible synthetic symptoms as evidence of a verified clinical diagnosis.

### 5. Narrative Naturalness (10%)

Does the intake form sound like an ordinary client describing personal experiences rather than an AI-generated psychological analysis?

### 6. Individualization (10%)

Are the client's daily difficulties, coping habits, social relationships, and reasons for seeking support sufficiently specific to their personal situation?

## Critical Error Checks

Identify whether the intake form contains any of the following:

- Incorrect or substantially altered cognitive distortion.
- Contradiction of the original persona.
- Forced or unsupported seasonal adaptation.
- Explicit cognitive distortion labels in the client narrative.
- Internal inconsistencies.
- Excessive repetition or generic template-based content.
- Prohibited medical or psychiatric content.

Provide textual evidence from the intake form for every identified problem.

## Output Format

Return a JSON object containing:

- row_id
- cognitive_distortion_fidelity
- seasonal_integration
- persona_consistency
- symptom_plausibility
- narrative_naturalness
- individualization
- overall_weighted_score
- critical_errors
- strengths
- weaknesses
- revision_instructions
- decision: ACCEPT, REVISE, or REJECT

Recommend ACCEPT only if the intake form achieves a weighted score of at least 4.0 out of 5, scores at least 4 in cognitive distortion fidelity and seasonal integration, and contains no critical errors.

Recommend REVISE when identifiable problems can be corrected without replacing the original situation.

Recommend REJECT when a valid seasonal adaptation cannot be achieved without substantially changing the original thought or persona.

Do not rewrite the intake form during evaluation.
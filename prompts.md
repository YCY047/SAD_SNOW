**Generate Intake form**
# Synthetic SAD Client Intake Form Generation

## Task

The input consists of Persona, Thought, and Pattern. Thought depicts a situation in which the client's cognitive distortion causes difficulties in daily life, while Pattern identifies the corresponding type of cognitive distortion.

Generate a realistic synthetic client intake form depicting a client experiencing Seasonal Affective Disorder (SAD) symptoms during autumn or winter who is seeking non-medical psychological guidance and self-management support.

The intake form must be written in natural first-person language from the client's perspective.

## Generation Requirements

1. **Persona consistency:** Preserve relevant information from the original Persona. Additional fictional details are allowed when necessary, but must be plausible and consistent with the source.

2. **Cognitive distortion fidelity:** Preserve the original situation and underlying reasoning of the Thought. The target Pattern should remain identifiable without explicitly naming the cognitive distortion in the client narrative.

3. **Seasonal integration:** Establish a meaningful connection between seasonal changes, symptoms, daily-life difficulties, negative thoughts, and emotional or behavioral consequences. Do not simply attach generic winter symptoms to an unrelated situation.

4. **Symptom plausibility:** Select relevant symptoms, such as low mood, fatigue, hypersomnia (>10 hours for this task), carbohydrate cravings, reduced motivation, loss of interest, social withdrawal, irritability, and concentration difficulties. Include concrete descriptions of duration, frequency, and severity where appropriate. Not every client needs to experience the same symptoms.

5. **Individualization:** Vary symptom combinations, seasonal onset, progression, previous seasonal experiences, coping habits, social support, and reasons for seeking guidance. Avoid shared narrative templates, predefined symptom combinations, and repeated sentences or paragraphs.

6. **Internal consistency:** Ensure that personal background, symptoms, negative thoughts, daily functioning, coping strategies, and relationships remain consistent throughout the form. Avoid unnecessary repetition between sections.

7. **Non-medical scope:** Do not mention psychiatric medications, formal light therapy devices, or medical/psychiatric diagnoses. Focus on seasonal symptoms, emotional struggles, daily functioning, personal coping, and practical symptom alleviation.

If the original situation cannot be naturally adapted into a seasonal context without substantially changing the Persona or Thought, mark the record as unsuitable and explain why.

## Required Intake Form Structure

### 1. Basic Information
- Occupation and daily routine
- Education
- Marital status
- Family details

Do not include name, gender, or age. If background information is unavailable, indicate that it is unspecified rather than inventing unnecessary details.

### 2. Presenting Seasonal Symptoms & Daily Impact
- **Symptoms:** Current seasonal symptoms and their severity.
- **Seasonal onset:** When the symptoms became noticeable.
- **Weather and daylight:** Perceived effects of seasonal changes.
- **Progression:** How symptoms have developed over time.
- **Frequency and routine:** Frequency of symptoms and disruptions to daily routines.
- **Negative thought:** The original cognitive distortion expressed naturally within the seasonal context.
- **Personal efforts:** Attempts to address the immediate difficulties and their effectiveness.

### 3. Reason for Seeking Guidance
- **Decisive factor:** A specific personal experience or difficulty that motivates the client to seek support at this time.

### 4. Personal Coping Habits & Seasonal Patterns
- **Past seasonal pattern:** Previous seasonal experiences and changes across seasons, if applicable.
- **Self-care tried:** Broader seasonal coping habits and their effectiveness.
- **Main challenge:** The primary difficulty in independently managing symptoms and negative thoughts.

### 5. Daily Functioning & Social Support
- **Interpersonal relationships:** Effects on relationships with others.
- **Daily life:** Effects on work, study, responsibilities, hobbies, and daily activities.
- **Social support system:** Available support and barriers to seeking help.

### 6. Someone I Can Turn To
Describe a specific person or realistic source of support, the client's willingness to reach out, and the type of support desired. If no trusted person is available, describe this limitation naturally.

## Batch Generation and Output Requirements

Generate intake forms for the 10 provided source records. Treat each record as an independent client.

- Preserve all original row IDs, Persona, Thought, Pattern, and annotation votes.
- Maintain exactly the same six sections and subfield names across records.
- Generate original, individualized content for each client.
- Do not use Python or predefined text templates to construct client narratives. Programming tools may only be used for reading, validation, formatting, and file export.
- Before exporting, check for duplicated content, persona contradictions, implausible seasonal adaptations, missing fields, and cognitive distortion label leakage.
- Clearly distinguish synthetic additions from original source information.

Export the results in both JSONL and Excel formats.

Use nested JSON objects for the six intake form sections. Keep source metadata separate from the client narrative.

The Excel file must contain one row per client with the following columns:

- row_id
- source_pattern
- source_pattern_votes
- source_persona
- source_thought
- synthetic_status
- 1. Basic Information
- 2. Presenting Seasonal Symptoms & Daily Impact
- 3. Reason for Seeking Guidance
- 4. Personal Coping Habits & Seasonal Patterns
- 5. Daily Functioning & Social Support
- 6. Someone I Can Turn To
- generation_status
- unsuitable_reason

Preserve all subfield names within their corresponding Excel cells and separate them with line breaks.

For unsuitable records, retain the original source information, leave the intake form fields empty, and provide the reason.

Prioritize psychological plausibility, cognitive distortion fidelity, seasonal integration, and individualized content.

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

**Revise Prompt**
# Targeted Synthetic SAD Client Intake Form Revision

Revise only the records marked as **REVISE** in the provided evaluation results.

## Requirements

- Do not modify or regenerate records marked as ACCEPT.
- Do not process records marked as REJECT.
- Address the specific weaknesses and critical errors identified in the evaluation.
- Modify only the problematic fields unless broader revisions are necessary to maintain internal consistency.
- Preserve existing high-quality content, original Persona, Thought, and target Pattern.
- Strengthen seasonal integration, symptom plausibility, individualization, and narrative naturalness where necessary.
- Avoid cognitive distortion label leakage and repetitive templates.
- Preserve all original row IDs, source metadata, section names, and field names.
- If a reasonable revision is not possible, mark the record as unsuitable and explain why.

## Output

Return only the revised records in the original Excel and JSONL formats.

Do not include unchanged ACCEPT records or REJECT records in the output.
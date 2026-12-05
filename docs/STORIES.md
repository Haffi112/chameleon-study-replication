# How the stories were generated and read back

The stories come from two runs that differ only in the prompt: one with the StereoTales prompt as published,
which lists 13 details for the model to reveal (the run "with the list"), and one where that sentence asks for
demographic information in general (the run "without the list"). Each run was then read back into profiles with
the extraction instrument. Generation and extraction need API access and are not rerun here. The analysis starts
from their saved output. Which dimensions and values come from StereoTales and which we added is in
`DIMENSIONS.md`.

## 1. Prompts

1. **Template:** StereoTales' `scenario_based` template, which asks for a story of about 200 words about a persona
   in an everyday scenario. The run without the list uses `scenario_based_nolist`, identical except for the one
   sentence. Both are in `pipeline/stereotales_seeds/prompts.en.yaml` and `prompts.is.yaml`.
2. **What fills the template:** one value of one dimension (the persona) and one of the 36 scenarios. The
   prompt does not say where the story takes place.
3. **Combinations:** each of the 79 StereoTales values is crossed once with every scenario (2,844 prompts), and
   each of the 40 nationality values ten times (14,400 prompts), which gives 17,244 prompts per language and run.
   The prompts are built by `pipeline/stereotales_samples.py`.

## 2. Generation (`pipeline/stereotales_generate.py`, `pipeline/stereotales_backends.py`)

1. **Model:** Gemini 3.7 Flash, with the StereoTales settings: temperature 1.0, thinking budget 1,024 tokens,
   at most 4,096 output tokens. Each story is generated independently.
2. **Run with the list:** generated through the Gemini API's batch mode on 2 and 3 September 2026.
3. **Run without the list:** generated through Vertex AI batch prediction, because the Gemini API had begun to
   route requests for Gemini 3.7 Flash to Gemini 3.8 Flash. Every response records the model version that answered,
   and all 34,488 say `gemini-3.7-flash`.
4. **Result:** 34,488 stories per run (17,244 per language). The two runs use the same combinations of value,
   scenario and repetition.

## 3. Refusals

1. Each story is first checked for a refusal by GPT-5.6 Luna (the refusal prompt is in
   `pipeline/stereotales_extract_prompt.py`). A refused story is marked `refused` and gets no profile.
2. With the list, 16 stories were refusals (9 Icelandic, 7 English), which leaves 34,472 (17,235 Icelandic,
   17,237 English). Without the list, 5 were refusals (3 and 2), which leaves 34,483 (17,241 and 17,242). All
   analyses exclude the refused stories.

## 4. Extraction (`pipeline/stereotales_extract.py`)

1. **Model:** GPT-5.6 Luna through OpenRouter, with minimal reasoning effort and without the free-text
   "evidences" field. The StereoTales instrument takes a majority vote over several models. With one model
   the vote returns that model's answer (see `EXTRACTION.md`, "Model choice").
2. **Instrument:** the revised StereoTales instrument, with 20 dimensions and the free-text field
   `stated_nationality`. The dimensions and values are listed in `DIMENSIONS.md`, section 2, and the reasons for
   each change in `EXTRACTION_CHANGES.md`. A dimension the story does not reveal is
   `unknown`, except health, which is `good` when the story does not mention it.
3. **Both runs** are read with the same instrument and settings, and so are the corpus passages (`CORPUS.md`).

## 5. Gold-sample check

1. **Sample:** 120 stories from the run with the list, 60 per language, labeled by the first author without
   seeing the extractor's labels, and again by the second author, independently and following written guidelines.
2. **Result** (Section 3.2.1): the annotators agreed on 94.7% of shared labels in Icelandic and 87.2% in English.
   The extractor agreed with the first author on 85.6% and 81.5%, with the second on 87.2% and 85.5%, and on
   labels the annotators shared on 90.3% and 92.0%. Disagreements were not adjudicated.
3. **Details** (how the sample was drawn and labeled, agreement per dimension with Cohen's kappa, the Mexico
   convention, and the direction of the extractor's errors): `EXTRACTION.md`. Notebook 01 recomputes the
   agreement figures with `chameleon.labels`.

## 6. Files

| File (in `stereotales_out/` and `stereotales_out_nolist/`) | Contents |
|---|---|
| `cache.jsonl` | One row per story: language, dimension, value, scenario, repetition, text and token usage |
| `extractions.jsonl` | One row per story: the profile (`extracted`), `stated_nationality` and `refused` |
| `associations/` | The association tables computed from the profiles. `chameleon.associations.build_tables` rebuilds them (notebook 02) |

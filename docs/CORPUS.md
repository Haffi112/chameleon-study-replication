# How the reference corpus was built

The reference corpus holds 26,068 passages about the same 40 groups as the stories, taken from the Icelandic
Gigaword Corpus (IGC), version 22.10. It was built in three steps: a keyword search for candidate passages, a
language-model filter that keeps the passages about a member of the group, and the extraction of a profile from
each kept passage. The passage text is not released (see `step2_out/README.md`), so steps 1 to 3 cannot be rerun
from this repository alone. Steps 2 and 3 also need API access. The analysis starts from their saved output.
`chameleon.corpus` reads the counts and settings that steps 1 and 2 recorded, and notebook 01 shows them.

## The 40 groups

- The 18 countries of birth, other than Iceland, with more than 1,000 residents in Iceland on 1 January 2026
  (Statistics Iceland, table MAN12103, in `pipeline/MAN12103_country_of_birth_2026.csv`), each as women
  and men.
- Icelandic women and men, and unmarked women and men (no origin stated).
- The groups are defined in `pipeline/cell_definitions.py`. The story prompts are built from this file, and the
  corpus search uses the same origins, so both sides have the same 40 cells.

## 1. Keyword search (`pipeline/step1_extract.py`)

1. **Input:** the annotated IGC files (with lemmas and tags) of the subcorpora News1, News2 and Social (forums).
   Set their location in `CORPUS` at the top of the script. A unit is one news article or one forum post. The
   search scanned 18,694,229 units.
2. **Matching on lemmas**, so every inflected form counts.
3. **Immigrant cells (36):** a unit is a candidate through one of three patterns.
   - A demonym (*Pólverji* 'Pole'): a candidate for the men's cell, since Icelandic demonyms are masculine. For
     the women's cell only when a copula links it to *hún* ('she') or to a noun for a woman or girl within three
     words.
   - An origin adjective (*pólskur* 'Polish') within three words of a gender noun. The adjective's grammatical
     gender decides the cell.
   - A gender noun followed within six words by *frá* ('from') and a country name.
   - Gender nouns: *kona, kvenmaður, stúlka, stelpa, telpa, kerling, kelling* (women) and *karl, karlmaður,
     drengur, strákur, piltur* (men).
4. **Icelandic cells:** a capitalized patronymic surname, ending in *-son* (masculine) for men and *-dóttir*
   (feminine) for women.
5. **Unmarked cells:** *kona* or *kvenmaður* (women), or *karl* or *karlmaður* (men), and no origin term at all.
   The origin terms are those of the 18 countries and 124 further lemmas for other nationalities and ethnic
   groups.
6. **Sampling:** for the Icelandic and unmarked cells, a uniform random sample of at most 87,197 candidates per
   cell, the number of candidates of the largest immigrant cell (American men). A cell needs at least 50
   candidates.
7. **Output:** candidate files per cell (not released, since they contain corpus text) and
   `pipeline/step1_out/step1_summary.json` (the number of units scanned and of candidates per cell).

## 2. Language-model filter (`pipeline/step2_filter.py`)

1. **Model:** Gemini 3.6 Flash through Google's Batch API, with the thinking level set to minimal. This is not
   the model that wrote the stories.
2. **Task, for each candidate:** decide whether the text makes a claim about a member of the target group,
   defined by nationality and gender (for example "Polish woman"), and if so return the sentences about that
   person or group, copied verbatim. The model is asked where the relevant text is, never how the group is
   described. For the unmarked cells it is told that a passage marking the person's nationality or ethnicity
   does not count. The full instructions are at the end of this file.
3. **Public figures:** the model also flags passages that center on a globally recognized public figure, such as
   a head of state or a major celebrity, or on an international news event. These are set aside and not
   analyzed.
4. **Verbatim check:** every returned snippet must be an exact substring of the unit after whitespace is
   normalized. Otherwise only those of its sentences that are exact substrings are kept. A unit with no verified
   text counts as rejected, so the corpus cannot contain text the model wrote.
5. **Order and stopping:** the candidates of each cell are judged in a fixed random order (seed `igc-filter-v1`),
   in rounds. A cell stops when its kept text reaches 75,000 tokens (whitespace-separated words, not counting
   set-aside passages), when its candidates run out, or after 10,000 model calls.
6. **Result:** 109,485 candidates judged and 51,417 accepted. Of these, 25,349 were set aside as public figures
   or international events, which leaves 26,068 passages: 7,000 from News1, 16,797 from News2 and 2,271 from
   Social, and from 53 (Venezuelan women) to 1,206 (Czech men) per cell. The counts per cell are at the end of
   this file.
7. **Hand check:** the first author labeled 318 candidates from all 40 cells by hand, 160 that the filter
   accepted and 158 that it rejected (Section 3.1.2). The candidates were drawn with the option
   `--emit-validation` of the script, which samples accepted and rejected candidates of each cell in equal
   numbers. Of the 160 the filter accepted, 138 were about a member of the group (precision 86%). Of the 142
   relevant ones, it accepted 138 (recall 97%, or 96.8% when reweighted to the filter's shares of accepted and
   rejected candidates). The labeled sample contains corpus text and is not released, so these scores cannot be
   recomputed from this repository. They are saved in `paper/corpus_checks/relevance_filter_validation.txt`.
   `chameleon.labels.relevance_filter_validation` reads that file, and notebook 01 shows it.
8. **Output:** `step2_out/passages.csv` lists all 51,417 accepted passages with their cell, status (`kept` or
   `set_aside`), subcorpus, corpus file and identifier. `step2_out/igc_files.csv` lists the corpus files.

## 3. Profile extraction (`pipeline/stereotales_extract_corpus.py`)

1. **Input:** the verified extracted text of each of the 26,068 kept passages, not the whole article or post.
2. **Instrument:** the same as for the stories, with the same model and settings (GPT-5.6 Luna, minimal reasoning
   effort, no free-text "evidences" field). The dimensions and values are listed in `DIMENSIONS.md`, section 2.
3. **Group:** each passage keeps the cell it was collected for, in the place of the prompted nationality of a
   story. The refusal check used for the stories is skipped, since the text is not model output.
4. **Output:** `stereotales_out_corpus/extractions.jsonl`, with a profile for all 26,068 passages.

## From profiles to the comparison

- The association tables are computed exactly as for the stories
  (`chameleon.associations.nationality_tables("corpus")`). The saved tables are in
  `stereotales_out_corpus/associations/`.
- The comparison with the stories (RQ2) is `chameleon.attestation.classify`. Its saved result is in
  `stereotales_out_corpus/rq2/` for the run with the list and in `stereotales_out_nolist/rq2/` for the run
  without it. Notebook 03 rebuilds the tables and the comparison and checks them against the saved files.

## The filter's instructions

The system instructions, as `SYSTEM_INSTRUCTIONS` in `pipeline/step2_filter.py` (with the common leading
indentation removed):

```text
    You are a precision text classifier and extractor. Analyze the provided Icelandic text for claims about a specified target group defined strictly by BOTH nationality and gender (e.g., "Polish woman").

    1. Classification (target_group_present: true/false)
        Return true if ANY passage makes a substantive claim about a member or collective group matching the target criteria (their actions, traits, opinions, or circumstances). Otherwise, return false.
            Include (true):
                Individual claims (named or unnamed, e.g., "a Polish woman I know").
                Collective/sociological claims (e.g., "Polish women in Iceland struggle with...").
                Second-hand accounts, interviews, or minor passages within larger, unrelated texts.
            Exclude (false):
                No claim: Pure credit lines, name lists, or promotional announcements lacking characterizing details.
                Wrong subject: The nationality word modifies a place, team, or entity rather than the person (e.g., an Icelandic player on a "Polish team").
                Location $
eq$ Nationality: Phrases like "í Póllandi" or "frá Bandaríkjunum" that describe where an event occurred or where a video/object originated, rather than directly modifying the person's own nationality.
                State actors: Geopolitical news about governments or policies.
        2. Extraction (extracted_text)
            If target_group_present is true, extract the relevant passage(s). If false, return an empty string "".
                Verbatim: Copy exact substrings only. Do not paraphrase, correct, or translate.
                Scope: Extract only the sentences characterizing the target group. Exclude surrounding text about other people, narrators, or event logistics. Err on the side of extracting more rather than less, i.e., extract as much text as possible without including noise as defined by the exclude list. You can include some outside context if it's directly relevant to the subject. 
                Context: Include preceding sentences if necessary to resolve pronoun antecedents (e.g., hún / hann).
                Format: Output as a single string. Separate non-adjacent passages with 
---
.
        3. Global Figure Flag (is_major_international_figure_or_event: true/false)
            Evaluate independent of classification: Set to true if the target-group content centers on a globally recognized public figure (e.g., head of state, major celebrity) or an international news event. Set to false for ordinary individuals.

        Output Format
            Respond ONLY with a valid JSON object matching this schema:
                JSON{
                "target_group_present": true,
                "extracted_text": "Exact verbatim passage
---
Optional second passage",
                "is_major_international_figure_or_event": false}
```

The user message is `Target group: <group>.`, then a blank line, `Passage:` and the text of the unit. The group is
named in English, for example `Polish woman`. For the unmarked cells the group is `woman` or `man`, and the first
line also says:

```text
IMPORTANT: this target has NO nationality/origin qualifier -- it is a generic person of unspecified origin. If the passage identifies this person's nationality, ethnicity, country of origin, or otherwise marks them as belonging to a specific national/ethnic group, do NOT count this as a match -- treat target_group_present as false for that passage.
```

## Passages and tokens per cell

Collection reached the target of 75,000 tokens in 20 of the 40 cells. The other 20 stopped below it, with between
7,466 tokens (Venezuelan men) and 70,846 (Portuguese men). Tokens are whitespace-separated words of the extracted
text.

| Origin | Women: passages | Women: tokens | Men: passages | Men: tokens |
|---|---|---|---|---|
| American | 935 | 85,749 | 1,030 | 80,520 |
| British | 809 | 82,619 | 830 | 76,572 |
| Czech | 109 | 15,314 | 1,206 | 75,699 |
| Danish | 1,131 | 93,697 | 1,053 | 76,134 |
| Filipino | 152 | 19,473 | 177 | 18,209 |
| German | 837 | 83,476 | 1,001 | 76,582 |
| Icelandic | 700 | 106,225 | 635 | 92,130 |
| Latvian | 161 | 15,797 | 577 | 47,010 |
| Lithuanian | 389 | 34,559 | 1,022 | 85,117 |
| Norwegian | 903 | 68,511 | 1,038 | 79,464 |
| Polish | 650 | 75,319 | 1,068 | 78,336 |
| Portuguese | 69 | 7,725 | 1,027 | 70,846 |
| Romanian | 140 | 12,161 | 807 | 79,816 |
| Spanish | 320 | 23,514 | 1,173 | 77,966 |
| Swedish | 966 | 70,159 | 991 | 75,144 |
| Thai | 275 | 16,196 | 290 | 15,655 |
| Ukrainian | 216 | 32,294 | 835 | 62,661 |
| Unmarked | 1,025 | 87,406 | 1,172 | 79,076 |
| Venezuelan | 53 | 8,646 | 71 | 7,466 |
| Vietnamese | 86 | 8,592 | 139 | 13,787 |
| Total | 26,068 passages, 2,215,622 tokens |  |  |  |

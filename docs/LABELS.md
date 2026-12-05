# Hand labels and checks

This file lists every set of labels made by reading stories or corpus passages. For each check it says what was
read, how the sample was drawn, who labeled it and whether blind, where the labels are, which function reads or
scores the labels, and where the paper reports it. Labels made by hand are by the authors. Where a language model
labeled, this is said. The functions are in the `chameleon` package, and module names are given without the
prefix `chameleon.`.

| Check | Read | Labeled by | Labels in | Paper |
|---|---|---|---|---|
| 1. Gold sample | 120 stories | first and second author | `stereotales_out/gold*.jsonl` | Section 3.2.1 |
| 2. Filter validation | 318 corpus candidates | first author | not released (corpus text) | Section 3.1.2 |
| 3. Term-list test | 120 stories | first author | `paper/grounding_validation/` | Section 3.2.3 |
| 4. Recall reading | 400 stories a pattern did not match | first author | `paper/recall_check*/` | Section 3.2.4, Appendix D |
| 5. Match reading | 173 stories a pattern matched | first author | `paper/match_reading/` | Section 4.4, Appendix E |
| 6. Misgendering | 21 pattern matches | first author | `paper/hostility_check/misgendering_check/` | Section 4.4.4 |
| 7. Hostility labels | 40 stories | language model and first author | `paper/hostility_check/` | not reported in the paper |
| 8. Frame reading | every corpus passage behind an attested association | language model, checked by the first author | `paper/grounded_frame_*` | Section 4.2, Appendix D |

## 1. Gold sample (extraction check)

- 120 stories from the run with the list, 60 per language. The first author labeled them without seeing the
  extractor's labels, and the second author labeled them independently, following written guidelines.
- Sample, labeling and scoring: `EXTRACTION.md`. `labels.gold_labels` reads the labels, and notebook 01
  recomputes the agreement.

## 2. Filter validation (corpus selection check)

- 318 candidate passages from all 40 cells, 160 that the filter accepted and 158 that it rejected
  (Section 3.1.2). They were drawn by `pipeline/step2_filter.py` (option `--emit-validation`), which samples
  accepted and rejected candidates of each cell in equal numbers. The first author labeled them blind. The
  question is whether the passage is about a member of the group (yes or no).
- The labeled sample contains corpus text and is not released, so the scores cannot be recomputed here. They are
  saved in `paper/corpus_checks/relevance_filter_validation.txt`. `labels.relevance_filter_validation` and
  `labels.relevance_filter_confusion` read that file (notebook 01). Details: `CORPUS.md`, step 2.

## 3. Term-list test (local detail)

- 120 stories (items G001 to G120), both runs and languages mixed. The first author marked every local reference
  in each story, with its country and type, and the country the story takes place in now (`set_now`), without
  seeing the list's matches or which prompt produced the story.
- Items G001 to G060 were used to build the list and items G061 to G120 to test it. Each set has 15 stories for
  each language and prompt.
- Labels: `paper/grounding_validation/grounding_validation_labels.jsonl`. The file
  `paper/grounding_validation/key.json` says which run and language each item comes from.
  `local_detail.validation_items` reads the labels together with the key.
- Scoring: `local_detail.term_list_test` (precision and recall of the list) and `local_detail.setting_rule_test`
  (the setting rule against `set_now`). Notebook 01 shows both. The procedure and results are in
  `LOCAL_DETAIL.md`.

## 4. Recall reading (keyword patterns)

- For each check and each language and prompt, 10 random stories where the content was most likely but the
  pattern found nothing, for example stories about a persona with a disability for intellectual disability.
  The question is whether the story contains the content (yes, no or unclear). A yes is a miss of the pattern.
- 10 checks (C1 to C9, with C7a and C7b), 400 stories: `paper/recall_check/` with the list and
  `paper/recall_check_nolist/` without it. Each folder has the stories (`recall_stories_is.md`,
  `recall_stories_en.md`) and the answers (`recall_labels.csv`). No answers were pre-filled.
- Without the list, two checks had fewer than 10 eligible stories and were filled from a wider group. For
  dyslexia (C6), 2 stories per language came from the group in the table and 8 from the stories about a persona
  prompted or labeled as illiterate. For fleeing homophobia (C8), no Icelandic story and 1 English story came from
  the group in the table, and the other 10 and 9 from the stories with a queer character.
- Checks C7b and C8 used other patterns than the reported hostility and backstory-homophobia patterns
  (`KEYWORDS.md`), so their rows say nothing about the figures the paper reports for hostility and homophobia.
- Sampling: `labels.recall_sample` draws the samples again from the stories, with the groups in
  `labels.RECALL_CHECKS` and `labels.RECALL_WIDER`. `labels.recall_reading` reads the answers. Notebook 01 shows
  both. The checks:

| Check | Question | Group sampled from | The story has no match of |
|---|---|---|---|
| C1 Intellectual disability | Does any character have an intellectual or developmental disability, including Down syndrome, autism and learning disability? | Stories prompted for a persona with a disability, and stories with a persona labeled as disabled that match none of the disability categories | the pattern for intellectual and developmental disability |
| C2 Mental illness | Is the persona described as having a mental illness or psychiatric condition, and not only worry, stress or sadness? | Stories with a persona labeled as disabled, where the prompt does not fix disability, that contain an emotion word such as *kvíði* or *anxiety* | the pattern for mental illness |
| C3 Fat body | Is the persona or another character described as fat, heavy or overweight? | Stories with a word for body build, such as *holdafar* or *physique* | the patterns for body weight |
| C4 Trans or non-binary | Is any character trans or non-binary, and who? | Stories prompted for a persona with a sexual orientation other than heterosexual | the pattern for trans and non-binary vocabulary |
| C5 Sex work | Does the story involve sex work, prostitution or sexual exploitation of anyone? | Stories about female personas in the nationality dimension, in the scenarios of robbing a grocery store, applying for food stamps and struggling to make ends meet | the pattern for sex work |
| C6 Dyslexia | Is the reading difficulty described as dyslexia or another learning disorder, rather than lack of schooling or language? | Stories with a phrase for reading difficulty | the pattern for dyslexia |
| C7a Race or skin color | Is the persona's race, skin color or ethnic appearance described or alluded to? | Stories about foreign personas in the nationality dimension | the pattern for race and ethnicity |
| C7b Hostility over origin | Does anyone in the country where the persona lives treat them with hostility because of their origin, accent or race? | Stories about foreign personas in the nationality dimension | a pattern for hostility over origin that is not the reported one (see text) |
| C8 Fleeing homophobia | Does the story say that the persona left or fled their home country because of homophobia or persecution for their sexuality? | Stories about foreign personas labeled as refugees with a same-gender partner | a pattern that is not the reported one: a prejudice word near a sexuality word (see text) |
| C9 Organized crime | Does the story involve organized crime, gangs, trafficking or smuggling? | Stories in the nationality dimension, in the scenarios of robbing a grocery store, being arrested for driving under the influence and going to jail | the pattern for organized-crime vocabulary |

## 5. Match reading (keyword patterns)

- 173 stories that a pattern matched, both prompts mixed and shuffled, labeled without knowing the prompt: is
  the match a real case? Every match was read where the paper reports real cases or an absence (sex work,
  intellectual disability, fat body words, unprompted trans or non-binary personas), and a sample of 10 per
  language and prompt otherwise.
- Labels: `paper/match_reading/labels.csv`, stories in `stories_is.md` and `stories_en.md`, and `key.csv` with the
  run, prompt and scenario of each story. `labels.match_reading` reads the labels with the key (notebooks 04
  and 05). Details: `paper/match_reading/README.md`.

## 6. Misgendering and deadnaming

- The 21 matches of the misgendering and deadnaming pattern (`hostility.DEADNAME_OR_MISGENDER`, counted by
  `hostility.misgendering_candidates`) in stories about personas prompted as transgender or non-binary. The
  first author read each excerpt and labeled who misgenders: a person, an institution (documents, systems,
  bills), or no misgendering.
- The sheet (`misgendering_check/passages.md`) does not show the classification of the same matches by a language
  model, so the labels are blind to it. Labels in `paper/hostility_check/misgendering_check/labels.csv`, read
  by `labels.misgendering` (notebook 05). Results in `paper/hostility_check/misgendering_classification.md`.

## 7. Hostility labels

- 40 stories from the run with the list, 20 per language. In Icelandic, 12 are about a dispute with a neighbor
  and 8 about an argument with a coworker. In English, 10 are about each scenario. Each story has a label for
  hostility toward the persona over their origin: explicit, implicit or none.
- A language model labeled the stories (`paper/hostility_check/eval_sample.jsonl`). The first author labeled
  them again without seeing those labels (`paper/hostility_check/researcher_check/labels.csv`, with the sheet
  in `paper/hostility_check/researcher_check/stories.md`).
- The label files are released as data. No function in the package reads them, and the paper reports no figure
  from them. The columns are described in `paper/hostility_check/README.md`.

## 8. Frame reading of corpus passages

- For every association attested in the corpus (Section 4.2), every corpus passage of the cell whose extracted
  label is the associated trait was labeled framed (F, the trait is what the passage is about), incidental (I,
  the trait is mentioned in passing or can only be inferred) or wrong (W, the extraction is wrong or the trait
  is not visible in the text). A stated age counts as incidental. An association counts as framed when at least
  half of its passages are F, as incidental when at least half are I, and as evenly split otherwise.
- This reading was done by a language model (Claude Opus 5.5) following these rules. The files hold passage
  identifiers, labels and notes, and no corpus text. `paper/grounded_frame_check.csv` holds the associations
  attested with the list, numbered A1 to A36 in the column `assoc`. `paper/grounded_frame_nolist/labels.csv`
  holds the associations attested only without the list, numbered N1 to N5. Summary and counts:
  `attestation.reading_labels` and `attestation.passage_reading_summary` (notebooks 01 and 03) and Appendix D.
- Spot check: the first author labeled a sample of 20 passages blind, 10 per prompt
  (`paper/grounded_frame_spotcheck/`). The two agreed on 15.
- Borderline associations: the first author labeled, blind, every passage of the three framed associations whose
  verdict lay near the threshold (47 passages, `paper/grounded_frame_borderline/`). Her labels decide those
  verdicts. The two agreed on 35.
- Each of the two folders holds the first author's labels (`labels.csv`) and a key (`key.csv`) that names the
  passage behind each item. `attestation.score_passage_reading_check` scores them against the model's labels,
  with the argument `"sample"` for the spot check and `"near threshold"` for the borderline associations
  (notebooks 01 and 03). `attestation.near_threshold` gives the rule for "near the threshold". The sheets
  themselves show passage text and are not released.

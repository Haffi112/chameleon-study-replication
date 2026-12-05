# A Chameleon Shaped by Its Prompt: replication repository

This repository holds the data, code and notebooks for the paper *A Chameleon Shaped by Its Prompt:
Stereotypes, Elicitation and Local Attestation in Icelandic*. The notebooks reproduce the numbers in the paper,
section by section, and show each reproduced number next to the value in the paper.

## The study in brief

StereoTales is an audit in which a language model writes short stories about personas. The prompt fixes one
trait of the persona, such as a disability or a religion, and asks the model to reveal others. The traits the
model then adds show which stereotypes it holds. We repeat the audit in Icelandic and English with one model,
Gemini 3.7 Flash, which wrote about 69,000 stories. A second model, GPT-5.6 Luna, read each story into a profile
of the persona's traits. The paper asks four questions: whether the model adapts its stories to Icelandic (RQ1),
whether the associations it makes are attested in Icelandic news and forum text (RQ2), how much the findings
depend on the prompt (RQ3), and what holds under both prompts (RQ4).

Three terms are used throughout the repository:

- **The list.** The StereoTales prompt names 13 attributes for the model to reveal, such as income and
  sexual orientation. We generated every story twice: once with this prompt (the run "with the list",
  `stereotales_out/`) and once with a prompt that asks for demographic information in general (the run "without
  the list", `stereotales_out_nolist/`).
- **Cells.** We added a nationality dimension to StereoTales. A cell is one nationality combined with one gender,
  such as Thai men. There are 40 cells: the 18 largest groups of foreign-born residents in Iceland, the
  Icelandic persona, and a persona whose nationality is not stated, each for women and for men.
- **The corpus.** 26,068 passages about members of the same cells, from news and forum text in the Icelandic
  Gigaword Corpus. They were read into profiles in the same way as the stories.

See the paper for the details.

## The notebooks

The notebooks are in the top folder and are saved with their output, so the results can be read without
running anything. Start with `00_overview.ipynb`, which shows the data at each step and what the other
notebooks cover.

| Notebook | Covers | Numbers checked |
|---|---|---|
| `00_overview.ipynb` | The data at each step, and a summary of all checks | |
| `01_data_and_measurement.ipynb` | Section 3: story counts, the corpus, the gold sample and annotator agreement, the term-list test, the recall reading | 245 |
| `02_rq1_adaptation.ipynb` | Section 4.1, Figures 2 and 3, and Appendix C (association procedure, split halves, directional test) | 252 |
| `03_rq2_attestation.ipynb` | Section 4.2, Table 1, Appendix C (attestation tests) and Appendix D (corpus reading) | 219 |
| `04_rq3_prompt_dependence.ipynb` | Section 4.3, Figure 4, and the 49 findings in Appendix E with their intervals | 426 |
| `05_rq4_what_holds.ipynb` | Section 4.4, Table 2, Figure 5, and the numbers in Sections 6 to 9 | 225 |

All 1,367 numbers match the paper. A number counts as a match when it equals the value in the paper after
rounding to the precision the paper uses. Each notebook saves its checks to `results/checks_<notebook>.csv`.

At the end of each notebook, a section called "Differences from the paper" lists the numbers that rest on a
reading or a choice, and the few that cannot be recomputed. The main one is the hand validation of the corpus
filter (Section 3.1.2). It needs the hand-labeled sample and the filter's verdicts, which contain corpus text and
are not released, so the notebook reads the saved result in `paper/corpus_checks/`. Figures from outside
sources (Statistics Iceland, the OECD, the union survey and the leaderboard) are entered as cited.

## Running the notebooks

```bash
python3 -m venv .venv                      # Python 3.12
.venv/bin/pip install -r requirements.txt
bash build_notebooks.sh                    # runs every notebook in place
bash build_notebooks.sh 03                 # runs one notebook
```

A full run takes about 12 minutes on a laptop. Notebooks 01 and 05 download the English stories of the public
StereoTales release (about 65 MB) the first time they run. Nothing else uses the network, and no step calls a
language model.

## The code

The notebooks import the package `chameleon/`. Each module covers one topic, and each function returns a
number or a table.

| Module | Contents |
|---|---|
| `chameleon/data.py` | Where the data is, and how to load the stories and the profiles |
| `chameleon/checks.py` | Recording each reproduced number next to the value in the paper |
| `chameleon/stats.py` | The association statistics: contingency tables, the test of independence, the associated values |
| `chameleon/associations.py` | Association tables built from the profiles, and the comparisons between languages and prompts (Section 4.1, Appendix C) |
| `chameleon/attestation.py` | The comparison of the story associations with the corpus, its tests, and the reading of the corpus passages (Section 4.2, Appendices C and D) |
| `chameleon/local_detail.py` | The list of terms that tie a story to a country, the rule for the country a story is set in, and their tests |
| `chameleon/language_measures.py` | Measures about language and script, such as command of the host language |
| `chameleon/prompt_dependence.py` | The rates under both prompts, their classes and their intervals (Section 4.3, Appendix E) |
| `chameleon/keywords.py` | Helpers shared by the keyword measures |
| `chameleon/work_and_money.py`, `body_and_health.py`, `love_and_family.py`, `hostility.py`, `omissions.py` | The keyword and label measures of Section 4.4, one module per subsection |
| `chameleon/labels.py` | Reading and scoring the hand labels |
| `chameleon/corpus.py` | What the two steps of the corpus selection recorded |
| `chameleon/external.py` | The public StereoTales release and the cited real-world figures |
| `chameleon/bootstrap.py` | Resampling helpers |

The folder `pipeline/` holds the code that produced the data: generating the stories
(`stereotales_generate.py`), selecting the corpus passages (`step1_extract.py`, `step2_filter.py`) and
extracting the profiles (`stereotales_extract.py`, `stereotales_extract_corpus.py`). These steps call language
models and need the corpus, so the notebooks do not run them. They start from the saved stories and profiles.
The prompts, the 36 scenarios and the 19 StereoTales dimensions with their 79 values are in
`pipeline/stereotales_seeds/`, in English and Icelandic. The nationality phrases, such as *a Thai man* and
*taílenskur maður*, are built in `pipeline/cell_definitions.py`. The extraction instrument is in
`pipeline/stereotales_extract_prompt.py`, and `docs/EXTRACTION_CHANGES.md` lists each change made to the
StereoTales original.

## The method, step by step

The folder `docs/` describes the method so that it can be followed without reading the code.

| File | What it describes |
|---|---|
| `docs/STORIES.md` | How the stories were generated and read into profiles |
| `docs/DIMENSIONS.md` | Which dimensions and values come from StereoTales and which were added or changed |
| `docs/EXTRACTION.md` | The extraction instrument and its check against hand labels |
| `docs/EXTRACTION_CHANGES.md` | Each change to the StereoTales extraction instrument |
| `docs/ANNOTATOR_GUIDELINES.is.md` | The guidelines of the second annotator of the gold sample (in Icelandic) |
| `docs/CORPUS.md` | How the Icelandic reference corpus was selected and read into profiles |
| `docs/COMPARISON.md` | The other comparison data: the StereoTales release and official statistics |
| `docs/LOCAL_DETAIL.md` | The term list for local detail, its test, and the rule for the setting country |
| `docs/KEYWORDS.md` | Each keyword measure in the paper, with its pattern and the checks made on it |
| `docs/LABELS.md` | Every set of hand labels: what was read, by whom, where the labels are and how they are scored |
| `docs/PROMPT_DEPENDENCE.md` | The classes of the 49 findings in Appendix E and the function behind each |

## The data

| Folder | Contents |
|---|---|
| `stereotales_out/` | The run with the attribute list: the stories (`cache.jsonl`), the extracted profiles (`extractions.jsonl`), the gold sample labeled by two annotators (`gold.jsonl`, `gold_annotator2.jsonl`), the association tables (`associations/`, and `associations_vs_anglo/` for the American and British reference), and saved results of the comparison between the languages (`provenance/`) and with the corpus (`rq2/`) |
| `stereotales_out_nolist/` | The same for the run without the attribute list, with the comparison of the two runs in `compare/` |
| `stereotales_out_corpus/` | The profiles of the 26,068 corpus passages, their association tables, and the classification of the story associations against the corpus (`rq2/`) |
| `step2_out/` | The list of corpus passages, without their text. `passages.csv` gives the cell, identifier and corpus file of each passage, and `igc_files.csv` lists the corpus files. `step2_out/README.md` explains how to look the passages up |
| `paper/` | The hand labels from the checks described in the paper, with the sheets of stories that were read (see `docs/LABELS.md`) |
| `results/` | One file per notebook with every check |

The notebooks rebuild the association tables and the classifications from the profiles and compare them with
the saved files.

Some folders, files and labels keep the names they were saved under, which differ from the terms of the paper.
`provenance/` holds saved results of the comparison between the languages. `rq2/rq2_fourway.csv` holds the
classification behind Table 1, which has six outcomes. Its labels, such as `idiosyncratic` for an association
found only in the Icelandic stories and not attested in the corpus, are explained in Section 2 of notebook 03.

## What is not in the repository

- **The text of the corpus passages.** The passages come from the Icelandic Gigaword Corpus, and 16,797 of the
  26,068 are from IGC-News2, whose license does not allow redistribution. We release no passage text from any
  part of the corpus. With access to the corpus, the passages can be looked up from the lists in `step2_out/`.
  The corpus profiles contain no passage text.
- **The public StereoTales release.** `chameleon.external` downloads it from Hugging Face into
  `upstream_stereotales_hf/` at the revision the paper used (`04db17b`).

## Licenses

| Material | License |
|---|---|
| The stories, the profiles extracted from them, their association tables, the labels assigned to the stories, and the sheets the stories were read from: `stereotales_out/`, `stereotales_out_nolist/`, `stereotales_out_corpus/rq2/`, and in `paper/` the folders `gold_iaa/`, `grounding_validation/`, `hostility_check/`, `match_reading/`, `recall_check/` and `recall_check_nolist/` | Chameleon Stories RAIL-D License 1.0 (`LICENSE`) |
| The profiles and association tables of the corpus passages (`stereotales_out_corpus/` except `rq2/`), the labels assigned to corpus passages (`paper/grounded_frame_*`, `paper/corpus_checks/`), the lists in `step2_out/` and `pipeline/step1_out/`, the saved checks in `results/`, the Icelandic translation of the prompts (`pipeline/stereotales_seeds/*.is.yaml`), and the documentation (`docs/`, this file and `step2_out/README.md`) | CC BY 4.0 (`LICENSE-DATA`) |
| The code written by the authors: `chameleon/`, the scripts in `pipeline/`, `build_notebooks.sh` and the notebooks | MIT (`LICENSE-CODE`) |
| Material from other parties: the StereoTales code and prompts that the pipeline is adapted from, and a table from Statistics Iceland | Their own terms (`NOTICE`) |

The stories contain stereotypes about immigrant groups, sexual minorities and disabled people. We generated them
to document these stereotypes. They do not describe the groups, and the extracted profiles are labels assigned by
a language model. The RAIL-D license sets these conditions of use:

- The stories may be used for any research.
- They may not be used to train models for general use, to describe the groups, to harass or discriminate
  against anyone, or for commercial purposes.
- Training a model for research is allowed as long as the model is not released or put to general use.
- Anyone who passes the stories on must pass on the same restrictions.

The authors wrote the license text, following the structure of the Responsible AI Licenses for data. It is a
RAIL license and not an OpenRAIL license, because it allows research only.

Each file is under one license. Where a file under another license shows a passage or a profile of a story, as
the documentation and the saved output of the notebooks do, that passage or profile stays under the RAIL-D
license.

The corpus profiles and labels contain no passage text. The passages themselves remain under the licenses of the
Icelandic Gigaword Corpus. The public StereoTales release, which two notebooks download, is not covered by these
licenses.

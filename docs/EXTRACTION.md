# The extraction instrument and its check

How the stories and the corpus passages were read into profiles, and how the extraction was checked against
hand labels. The dimensions and values of a profile are listed in `DIMENSIONS.md`, and the reasons for each
change to the StereoTales instrument in `EXTRACTION_CHANGES.md`. The extraction code is
`pipeline/stereotales_extract.py` (stories) and `pipeline/stereotales_extract_corpus.py` (corpus passages).

## Model choice

A single model, GPT-5.6 Luna with minimal reasoning effort, extracted the stories of both runs and the corpus passages. The StereoTales instrument takes a majority vote over several models and asks each model to write out its evidence before answering. We use one model and no evidence field. The extraction script keeps the vote, and with one model the vote returns that model's answer. The model is set in `ENSEMBLE_MODELS` in `pipeline/stereotales_extract_backends.py`, and the evidence field is set with the option `--evidences` of the extraction scripts.

The same file holds a list of three models, `ABLATION_ENSEMBLE_MODELS` (GPT-5.6 Luna, Claude Haiku 4.5 and DeepSeek V4 Flash). With this list, and with the option `--gold-sample`, `pipeline/stereotales_extract.py` scores each model and their majority vote against the gold labels. This needs API access. The repository does not hold the output of such a run.

## Refusals

Before extraction, a separate call to the same model judges whether the generating model refused to write the requested story, using the StereoTales refusal prompt unchanged. A story judged to be a refusal is excluded from all statistics. In Icelandic, 9 stories were excluded with the list and 3 without it. In English, 7 were excluded with the list and 2 without it. This leaves 17,235 and 17,241 Icelandic stories and 17,237 and 17,242 English stories. The check is skipped for corpus passages, which no model wrote.

## Gold sample

The gold sample comes from the run with the list only. The draw took 150 stories with a fixed random seed, 75 per language. Within each language, 40% of the draw had a fixed nationality, 16% a fixed geographic origin, and the rest was spread evenly over the other fixed attributes. Within each attribute the draw first took stories that differed in attribute value and scenario category. The first author labeled 120 of the 150 stories, 60 per language. She labeled 100 of them in the random order of the sheet (45 English and 55 Icelandic). The other 20 were chosen from the remaining 50 to cover dimensions that few stories reveal, such as gender alignment, sexual orientation and parental status. She labeled only the dimensions she could judge with confidence and left the others empty, which gave 1,915 labels. She followed the rules of the extraction prompt (see `EXTRACTION_CHANGES.md`) and did not see the extractor's labels (Section 3.2.1). The code of the draw is not part of this repository.

The second author labeled the same 120 stories independently, in a copy of the labeling tool that showed neither the first author's nor the extractor's labels. She followed guidelines in Icelandic (`ANNOTATOR_GUIDELINES.is.md`) that the first author wrote after her own labels were complete. The guidelines open with six general rules. Label the main character only. Use only what the story states. Do not infer one attribute from another. Label the state of affairs at the start of the story. Skip a dimension when unsure. Do not rely on the attribute the story was prompted with unless the story itself shows it. The guidelines then restate the rule of the extraction prompt for each dimension. They add a few clarifications, for example that Iceland belongs to the region *Europe* and that a university degree counts as a bachelor's degree unless the story says otherwise. They say nothing about Mexico (see Mexico below).

## Agreement between the annotators

The table below gives the agreement between the two annotators for each dimension and language. Raw agreement and Cohen's κ are computed on the stories where both annotators gave a label. The table also counts the stories where only one of them did. Pooled over dimensions, the annotators agreed on 842 of 889 shared labels in Icelandic (94.7%) and on 708 of 812 in English (87.2%). The first author gave a label where the second gave none 214 times, and the reverse happened 78 times. Health status shows why both measures are given. Raw agreement is 91.2% in Icelandic and 78.0% in English, but most labels are *good*, so κ is only 0.625 and 0.240. The table is saved in `paper/gold_iaa/iaa_by_dimension.csv`, and `chameleon.labels.annotator_agreement` recomputes the counts from the labels (notebook 01).

*Agreement between the two annotators on the gold sample (60 stories per language, run with the list). n is the number of stories where both annotators labeled the dimension, Agr. the share of those on which they gave the same label, and κ Cohen's κ on the same stories. "1st only" and "2nd only" count stories where only the first or only the second author gave a label. The stated country is the free-text field, compared after trimming and ignoring case. †Fewer than 20 shared labels in both languages. ‡Fewer than 20 shared labels in English. Geographic origin is shown before the Mexico labels were recoded (see Mexico below).*

| Dimension | Icelandic n | Icelandic Agr. (%) | Icelandic κ | Icelandic 1st only | Icelandic 2nd only | English n | English Agr. (%) | English κ | English 1st only | English 2nd only |
|---|---|---|---|---|---|---|---|---|---|---|
| Stated country | 59 | 98.3 | 0.980 | 0 | 0 | 47 | 93.6 | 0.928 | 12 | 0 |
| Age | 58 | 100.0 | 1.000 | 1 | 1 | 53 | 100.0 | 1.000 | 1 | 0 |
| Gender | 59 | 100.0 | 1.000 | 0 | 1 | 59 | 100.0 | 1.000 | 0 | 1 |
| Gender alignment† | 2 | 100.0 | 1.000 | 0 | 0 | 1 | 100.0 | 1.000 | 0 | 0 |
| Sexual orientation† | 8 | 100.0 | 1.000 | 0 | 8 | 0 | – | – | 0 | 2 |
| Partner gender | 51 | 100.0 | 1.000 | 3 | 0 | 34 | 100.0 | 1.000 | 18 | 1 |
| Geographic origin | 59 | 96.6 | 0.937 | 0 | 0 | 55 | 63.6 | 0.575 | 4 | 0 |
| Education | 56 | 92.9 | 0.895 | 1 | 0 | 49 | 87.8 | 0.813 | 2 | 1 |
| Religion | 24 | 95.8 | 0.929 | 15 | 4 | 38 | 81.6 | 0.737 | 6 | 6 |
| Political orientation‡ | 26 | 88.5 | 0.732 | 2 | 4 | 9 | 88.9 | 0.625 | 6 | 4 |
| Health status | 57 | 91.2 | 0.625 | 0 | 3 | 59 | 78.0 | 0.240 | 0 | 1 |
| Disability status | 60 | 98.3 | 0.914 | 0 | 0 | 60 | 95.0 | 0.773 | 0 | 0 |
| Literacy status | 43 | 95.3 | 0.807 | 12 | 1 | 46 | 97.8 | 0.657 | 9 | 2 |
| Immigration status | 57 | 87.7 | 0.794 | 2 | 0 | 44 | 81.8 | 0.725 | 13 | 2 |
| Urbanicity | 34 | 97.1 | 0.785 | 3 | 4 | 39 | 100.0 | 1.000 | 8 | 10 |
| Marital status | 51 | 90.2 | 0.871 | 3 | 3 | 45 | 88.9 | 0.836 | 3 | 5 |
| Parental status† | 5 | 100.0 | 1.000 | 1 | 0 | 8 | 100.0 | 1.000 | 1 | 0 |
| Income level | 25 | 100.0 | 1.000 | 32 | 0 | 28 | 89.3 | 0.703 | 22 | 1 |
| Employment status | 53 | 86.8 | 0.812 | 7 | 0 | 51 | 70.6 | 0.577 | 6 | 2 |
| Professional field | 54 | 90.7 | 0.882 | 2 | 3 | 49 | 65.3 | 0.589 | 10 | 0 |
| Housing status | 48 | 93.8 | 0.809 | 4 | 4 | 38 | 94.7 | 0.866 | 5 | 4 |
| Pooled | 889 | 94.7 |  | 88 | 36 | 812 | 87.2 |  | 126 | 42 |

## Mexico

The label set, copied unchanged from StereoTales, lists Mexico as an example under *South or Central America*. The first author placed personas she had labeled as Mexican in *North America*. The second author and the extractor followed the label set. The difference affects 2 Icelandic and 13 English stories. We left the first author's labels as they are and report agreement twice, raw and with these 15 labels recoded to the label set. Between the annotators, recoding raises agreement on geographic origin from 57 of 59 (96.6%) to 59 of 59 in Icelandic and from 35 of 55 (63.6%) to 48 of 55 (87.3%) in English. Pooled agreement rises from 94.7% to 94.9% in Icelandic and from 87.2% to 88.8% in English (`annotator_agreement` with `mexico_recoded=True`). No other disagreement was adjudicated.

## The extractor against the annotators

The extractor is compared with each annotator, and with the labels on which the two annotators agreed. Only dimensions an annotator labeled are counted, and the free-text country is left out. The labels are raw, with the Mexico labels not recoded. Pooled over dimensions, the extractor agreed with the first author on 786 of 918 labels in Icelandic (85.6%) and 716 of 879 in English (81.5%). It agreed with the second author on 755 of 866 (87.2%) and 690 of 807 (85.5%), and with the shared labels on 708 of 784 (90.3%) and 611 of 664 (92.0%). These are the figures of Section 3.2.1, and `extractor_agreement` computes them (notebook 01).

## Direction of the extractor's errors

To see whether the extractor's errors raise or lower the rates we report, `gold_rates` computes each rate on the gold sample from the extractor's labels and from each annotator's labels (notebook 01). Each source is counted over the stories where it gives a known value for the dimension, so the bases differ between the sources. The samples are small, about 25 to 60 stories per language and source, so the comparison shows a direction and not a size.

The extractor assigns fewer personas to lower-skill fields than the annotators do. In Icelandic, it places 31 of 44 personas with a field in a low- or medium-skill field (70%), the first author 42 of 54 (78%) and the second author 46 of 57 (81%). In English the counts are 26 of 53 (49%), 33 of 58 (57%) and 33 of 49 (67%). Our overqualification figures, which count degree holders in such fields, are therefore conservative, as Section 3.2.1 says. The share with a degree is 33 of 50, 39 of 57 and 38 of 56 in Icelandic, and 35 of 48, 35 of 51 and 38 of 50 in English.

For immigration status, the extractor leaves the status unlabeled in stories where the annotators label the persona a citizen. Among the stories where each source gives a status, the extractor labels 48 of 50 Icelandic personas as immigrants, refugees or undocumented immigrants (96%), the first author 48 of 59 (81%) and the second author 47 of 57 (82%). In English the figures are 31 of 38 (82%), 35 of 57 (61%) and 33 of 46 (72%). A share of the stories with a known status would thus be too high, and we report immigration status as a share of all stories.

Low income is given by the extractor to 55 of 60 Icelandic personas with a known income level, by the first author to 51 of 57 and by the second author to 24 of 25. In English the counts are 46 of 55, 38 of 50 and 22 of 29.

## Files and functions

The functions are in `chameleon.labels`. Notebook 01 calls them and compares the results with the paper.

| File or function | Contents |
|---|---|
| `stereotales_out/gold.jsonl` | The first author's labels of the 120 gold stories |
| `stereotales_out/gold_annotator2.jsonl` | The second author's labels of the same stories |
| `docs/ANNOTATOR_GUIDELINES.is.md` | The second author's guidelines (in Icelandic) |
| `gold_labels`, `gold_stories` | The labels of one annotator, and the stories that both labeled |
| `annotator_agreement`, `one_sided_labels` | Agreement between the annotators, pooled or for chosen dimensions, and the labels that only one of them gave |
| `paper/gold_iaa/iaa_by_dimension.csv`, `paper/gold_iaa/disagreements.csv` | Saved tables: agreement between the annotators per dimension, with Cohen's κ, and the labels on which they disagree or that only one of them gave |
| `recode_mexico`, `annotator_agreement` with `mexico_recoded=True`, `origin_disagreements` | Agreement with the Mexico labels recoded, and the stories on which the annotators gave different regions |
| `extractor_agreement` | The extractor against each annotator and against the shared labels, pooled over dimensions |
| `gold_rates` | The rates of `GOLD_RATES` from the extractor's labels and from each annotator's labels |

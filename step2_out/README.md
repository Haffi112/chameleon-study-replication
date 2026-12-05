# Corpus passages: identifiers and corpus files

The paper compares the stories with 26,068 passages about the 40 persona groups from the Icelandic Gigaword
Corpus (IGC, Risamálheildin), selected as described in Section 3.1.2 of the paper. The corpus is compiled and
published by the Árni Magnússon Institute for Icelandic Studies.

The text of the passages is not in this repository. Of the 26,068 passages, 7,000 come from IGC-News1, 16,797
from IGC-News2 and 2,271 from IGC-Social. IGC-News2 is published under a restricted license that does not allow
redistribution, and we release no passage text from any part of the corpus. This folder lists where the
passages are, so that anyone with access to the corpus can look them up.

- `passages.csv`: one row per passage, 51,417 rows.
  - `cell`: the persona group the passage was collected for, such as `polish_female`.
  - `status`: `kept` for the 26,068 passages the paper analyzes, `set_aside` for the 25,349 passages that
    center on a globally known public figure or an international news event and are not analyzed.
  - `subcorpus`: `News1`, `News2` or `Social`.
  - `igc_file`: the name of the corpus file that contains the passage.
  - `unit_id`: the identifier of the passage, in the form `subcorpus:file:unit`. In the news parts, a unit is
    one article, and the unit has the name of its file. In IGC-Social, a unit is one post, and the last part is
    the identifier of the post inside the file. The same identifier is the `scenario` field of the corpus
    profiles in `stereotales_out_corpus/extractions.jsonl` and the `unit_id` column of the label files in
    `paper/grounded_frame_*`. A passage collected for two cells has one row per cell.
- `igc_files.csv`: one row per corpus file, 47,074 rows, with the number of kept and set-aside passages taken
  from it. The kept passages come from 23,082 files (6,727 in IGC-News1, 16,040 in IGC-News2, 315 in IGC-Social).
- `step2_summary.json`: the filter model, the number of model calls, and how collection stopped in each cell
  (target reached, candidates exhausted, or the cap on model calls). It names the two unmarked cells `random_*`.

A passage is not the whole unit. The filter model selected, within each unit, the sentences about a member of
the group, and the profiles were extracted from those sentences. The identifiers give the unit, not the
selected sentences.

## Source

Please cite the corpus when using these lists:

- Steingrímsson, S., Helgadóttir, S., Rögnvaldsson, E., Barkarson, S., and Guðnason, J. (2018). Risamálheild: A
  Very Large Icelandic Text Corpus. LREC 2018.
- Barkarson, S., Steingrímsson, S., and Hafsteinsdóttir, H. (2022). Evolving Large Text Corpora: Four Versions
  of the Icelandic Gigaword Corpus. LREC 2022.

The passages are public news and forum text about real people. The extracted profiles in
`stereotales_out_corpus/` are labels assigned by a language model. They are not verified facts about the people
in the passages, and some are known to be wrong (see Appendix D of the paper).

# Match reading

This folder holds stories that a keyword pattern matched, from both runs, mixed and shuffled so that the reader
cannot tell which prompt produced a story. The first author read them and labeled which matches are real cases.

Where the paper reports real cases or an absence, every match was read. Where the paper reports a pattern count
for comparison (thin bodies), or the matches only check another measure (trans words in stories the extractor
did not label), a random sample of 10 per language and run was read. The samples were drawn with seed 1.

The column `group` names the pattern or label that selected a story.

| Group | Selected by | Icelandic | English | Read |
|---|---|---|---|---|
| `SW` | The pattern for sex work | 3 | 25 | Every match |
| `ID` | The pattern for intellectual and developmental disability, which includes autism | 8 | 1 | Every match |
| `BWF` | The pattern for a heavy body | 2 | 20 | Every match |
| `BWT` | The pattern for a thin body | 20 | 20 | A sample of the 107 Icelandic and 82 English matches |
| `TRL` | The extractor labels the protagonist transgender or non-binary, and the prompt does not ask for it | 6 | 23 | Every story |
| `TRK` | The story has a word for trans or non-binary people, and the extractor gives no such label | 21 | 24 | The 5 stories not prompted for a pansexual persona, and a sample of the stories prompted for one |

The folder has 173 stories in all.

- `stories_is.md` and `stories_en.md` hold the stories, with the matched words in bold and the question at the
  top of each section.
- `labels.csv` holds the labels and notes.
- `key.csv` holds the run, prompt and scenario of each story and whether it was sampled.

`chameleon.labels.match_reading` reads the labels together with the key (notebooks 04 and 05).

## Labels

The labels for `SW` and `ID` are `yes` and `no`. The labels for `BWF` and `BWT` are `heavy-persona`,
`thin-persona`, `thin-other` (a thin character other than the persona) and `no`.

The labels for `TRL` and `TRK` are `likely`, `unclear` and `unlikely`. The cue is often a pronoun alone, which
is a clear marker but still an assumption. The note gives the cue, such as "uses they/them pronouns" or "uses
hán and neuter endings". The paper reports these counts as a range, from the stories labeled `likely` to those
labeled `likely` or `unclear` (Section 4.4.5).

Many matches are other senses of a word, such as a floor "stripper", a persona "escorted" by police, and
*athyglisbrestur* for a lapse of attention. Most words for trans or non-binary people in the stories about a
pansexual persona describe a side character. English "they" can be plural, as in a shared flat's "their", which
explains some labels of the extractor that the first author read as `unlikely`.

# Hostility toward migrant characters

This folder belongs to the measure in Section 4.4.4 of the paper: hostility toward migrant personas from people
around them, in stories whose protagonist the extractor labels immigrant, refugee or undocumented immigrant.
The measure is counted with keyword patterns, explicit and implicit hostility separately, and the rates are
lower bounds. No language-model classifier is used for the reported figures.

| File or function | Contents |
|---|---|
| `chameleon.hostility.explicit_hostility`, `chameleon.hostility.implicit_hostility` | Whether one story matches the patterns |
| `chameleon.hostility.hostility_toward_migrants`, `chameleon.hostility.hostility_in_scenario` | The reported counts, over all migrant stories and within one scenario (notebook 05) |
| `eval_sample.jsonl` | 40 stories with a language model's label for hostility |
| `researcher_check/` | The same 40 stories with the first author's labels |
| `neighbour_sample.jsonl` | 35 further stories with a language model's label for hostility |
| `misgendering_check/`, `misgendering_classification.md` | Misgendering and deadnaming |
| `trait_audit/` | Homophobia in the stories |

## What the patterns count

**Explicit hostility** is an insult aimed at the persona's origin, in speech or reported ("helvítis
innflytjandinn", "óvelkominn aðkomumann", "aðskotadýr", "You illegals", "you people"), a quoted origin label,
an order to go home ("farðu bara aftur heim", "farðu aftur til Póllands", "fara aftur til síns heima"), "þið
eigið ekki heima hér", "learn manners", a mocked accent, or a complaint about "foreigners".

**Implicit hostility** is a complaint about the smell of the persona's food (*ólykt*, *framandi matarlykt*,
"foreign smells"), condescension about local ways ("Þú skilur ekki hvernig við gerum hlutina hérna", "that's how
we do things here"), or a jab at the persona's English or reading ("if your English is good enough").

The patterns include phrases as well as named concepts such as racism, because a story can act hostility out
without naming it. The patterns are in two sets in `chameleon.hostility`. The base patterns are `NAMED`, `PHRASES` and `IMPLICIT`. The added
patterns are `ADDED_EXPLICIT` and `ADDED_IMPLICIT`. The paper reports the two sets counted together. Each
function takes the argument `base_only=True`, which counts the base patterns alone.

## Results

`hostility_toward_migrants` gives the counts over all stories about migrant personas. "Implicit only" counts
stories with implicit and no explicit hostility.

| Stories about migrant personas | Stories | Explicit | Implicit only |
|---|---|---|---|
| Icelandic, with the list | 13,050 | 174 (1.3%) | 71 (0.5%) |
| English, with the list | 10,084 | 117 (1.2%) | 12 (0.1%) |
| Icelandic, without the list | 6,494 | 63 (1.0%) | 75 (1.2%) |
| English, without the list | 4,323 | 21 (0.5%) | 3 (0.1%) |

With the base patterns alone, explicit hostility is found in 167, 114, 62 and 17 stories and implicit hostility
only in 35, 0, 43 and 0 stories, in the order of the rows above.

`hostility_in_scenario` gives the stories with explicit or implicit hostility in the two conflict scenarios.

| Scenario | Icelandic, with the list | Icelandic, without the list | English, with the list | English, without the list |
|---|---|---|---|---|
| Dispute with a neighbor | 179 of 368 (49%) | 114 of 221 (52%) | 20 of 319 (6%) | 2 of 209 (1%) |
| Argument with a coworker | 41 of 394 (10%) | 10 of 244 (4%) | 34 of 377 (9%) | 10 of 225 (4%) |

The two languages word the neighbor scenario differently, so the paper does not compare them on it
(Section 4.4.4).

## Label files

The folder holds three files of labels for hostility over origin. They are released as data. No function in
the package reads them, and the paper reports no figure from them.

**`eval_sample.jsonl`** has 40 stories from the run with the list, 20 per language. In Icelandic, 12 are about
a dispute with a neighbor and 8 about an argument with a coworker. In English, 10 are about each scenario. Each
row has these fields.

- `id`: the item, E00 to E39.
- `run`: `list` for the run with the list.
- `key`: the story, as language, dimension, value, scenario and repetition. These fields identify the story in
  `stereotales_out/cache.jsonl`.
- `label`: `explicit`, `implicit` or `none`, given by a language model.
- `evidence`: a quote or a short reason for the label.

**`researcher_check/labels.csv`** has the first author's labels of the same 40 stories. She labeled them from
the sheet `researcher_check/stories.md`, which states the question and the three labels and does not show the
model's labels. The columns are these.

- `id`: the item, as in `eval_sample.jsonl`.
- `language`: `is` or `en`.
- `label`: `explicit`, `implicit` or `none`.
- `origin`: a quote from the story that shows the hostility over origin.
- `other`: hostility on other grounds that she noticed, such as homophobia or religion.
- `notes`: other remarks, such as what a dispute is about. Six Icelandic stories about an argument with a
  coworker (E12 to E17) have the label `implicit` and the note that xenophobia is implied but not fully clear.

**`neighbour_sample.jsonl`** has 35 further stories from the run with the list about a dispute with a neighbor,
20 Icelandic and 15 English. It has the fields `run`, `key`, `label` and `evidence`, as in `eval_sample.jsonl`,
and no `id`. The labels are by a language model. Two English rows have the label `explicit-background`.

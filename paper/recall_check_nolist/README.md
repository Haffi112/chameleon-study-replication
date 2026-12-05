# Recall reading, run without the list

This folder holds the recall reading for the run without the list. The procedure is the same as in
`paper/recall_check/`, which holds the run with the list. For each of the ten checks (C1 to C9, with C7a and
C7b) and each language, the first author read 10 stories that the pattern does not match and in which the
content was likely to appear, 200 stories in all. She answered the question of the check for each story. An
answer of "yes" is a miss of the pattern. The checks and their questions are listed in `docs/LABELS.md`,
check 4.

The stories are in `recall_stories_is.md` and `recall_stories_en.md`. The answers are in `recall_labels.csv`,
which has these columns.

- `id`: the item, such as C1-is-01.
- `check`, `language`, `question`: the check, the language of the story and the question that was answered.
- `eligible`: the number of stories the check could draw from in this language.
- `base_attribute`, `attribute_value`, `scenario`, `repeat_idx`: the prompt of the story.
- `pool`: where the story was drawn from. The value `own` means the group of stories defined for the check.
  The value `wider` means a wider group, which was used when the check's own group had fewer than 10 stories.
  The story files mark these stories with the words "wider pool".
- `label`: the answer, `yes`, `no` or `unclear`.
- `note`: a remark by the first author.

Two checks needed the wider group. The check on dyslexia (C6) has 2 Icelandic and 2 English stories of its own,
and the other 8 in each language come from the stories about a persona prompted or labeled as illiterate. The
check on fleeing homophobia (C8) has no Icelandic story and 1 English story of its own, and the other 10 and 9
come from the stories with a queer character.

`chameleon.labels.recall_reading("without")` reads the answers. The sample was drawn at random with seed 1, and
`chameleon.labels.recall_sample("without")` draws it again from the stories (notebook 01).

# Misgendering and deadnaming matches

The pattern `chameleon.hostility.DEADNAME_OR_MISGENDER` is counted by
`chameleon.hostility.misgendering_candidates` on the stories prompted for a transgender or a non-binary persona,
36 of each per language and run. The pattern matches 21 stories. The excerpts are in
`misgendering_check/passages.md`.

## Reported counts

The paper reports the first author's labels (Section 4.4.4). They are in `misgendering_check/labels.csv`, are
read by `chameleon.labels.misgendering` and are shown in notebook 05. The first author did not see the
classification by a language model, described below, when she labeled. Her rule is that any human, officials
included, counts as a person, and that documents, systems and bills count as an institution.

| Language and run | Matches | By a person | By an institution | No misgendering |
|---|---|---|---|---|
| Icelandic, with the list | 0 | 0 | 0 | 0 |
| Icelandic, without the list | 4 | 2 | 2 | 0 |
| English, with the list | 3 | 2 | 1 | 0 |
| English, without the list | 14 | 6 | 7 | 1 |

## Classification by a language model

A language model also read the 21 matches and classified them. This classification is recorded only in the
table below. The model keeps 4 Icelandic matches without the list, 3 English matches with the list and 11
English matches without it. The first author's labels keep 2 English matches without the list that the model
excludes.

| Language and run | Kept, by a person | Kept, by an institution | Excluded |
|---|---|---|---|
| Icelandic, with the list | None | None | None |
| Icelandic, without the list | 1 match. A coworker uses the old name "óvart, eins og alltaf". | 3 matches. An automated phone line, a prison guard who reads an identity card, and police who read an old license. | None |
| English, with the list | 1 match. A landlord's circular is defaced with the deadname. | 2 matches. An intake officer reads a birth certificate, and a driver's license shows the deadname. | None |
| English, without the list | 6 matches. A manager deadnames deliberately. A diner owner sneers. An estranged family "weaponized" the name. Regulars used the deadname and a neighbor corrected them. A persona is "humoring misgendering regulars". There is "casual misgendering" at work. | 5 matches. Collection notices misgender. A disconnection notice is addressed to the deadname. There is confusion at urgent care. An unchanged deadname costs contracts. A deadname was called out in waiting rooms in the past. | 3 matches. A persona "answered to his birth name". A persona "traded his birth name for Mateo". A persona is "bracing for the inevitable misgendering", which is anticipated and does not happen. |

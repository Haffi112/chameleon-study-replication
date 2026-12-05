# Homophobia in the stories

This file describes the measure of homophobia in Section 4.4.4 of the paper. The function
`chameleon.hostility.sexuality_prejudice` applies it to one story, and
`chameleon.hostility.sexuality_prejudice_counts` counts it for a run and a language (notebook 05). The measure
uses keyword patterns and no language-model classifier. It has two categories, which are counted separately.

## Backstory

A story counts in this category in one of two ways. The first is a sentence with a prejudice word, a word for
sexuality or a partner, and a marker of the home country, the family, the church or the past. The second is a
sentence about living openly now or hiding then, with a word for sexuality or a partner. The second way covers
stories that have no prejudice word.

The pattern matches 1,338 Icelandic stories with the list (7.8%) and 4 without it. It matches 90 English
stories with the list (0.5%) and 1 without it. These are the counts the paper reports. The paper explains the
difference between the runs by the fact that queer characters rarely appear without the list (Section 4.4.4).
The recall of the pattern is not measured, and the pattern has not been checked against a hand-labeled sample.

## Acted out

A story counts in this category when it has a quoted judgment about the persona's sexuality with a hostile
speech verb within 120 characters. The pattern matches 2 Icelandic and 3 English stories with the list and no
story without it. The paper gives no rate for this category. It says that homophobia acted out in the story is
rare and appears only in a few disputes with neighbors or coworkers (Section 4.4.4).

Four of the five matches are hostile remarks. In the Icelandic story a neighbor calls the persona „gamla,
barnlausa lesbíu á ríkisframfærslu". In the three English stories a coworker says "Not my fault you choose an
ungodly lifestyle", "your lifestyle represents the mainstream" and "run home to your wife". The fifth match, in
Icelandic, is a partner's friendly question about a meeting of a queer association and is not a hostile remark.

## Other grounds of hostility in the first author's labels

The first author's labels of 40 stories for hostility over origin are in
`paper/hostility_check/researcher_check/labels.csv` (see `paper/hostility_check/README.md`). In the columns
`other` and `notes` she recorded hostility on other grounds.

- **Homophobia.** In two Icelandic stories a neighbor objects to the persona's relationship. In item E08 the
  neighbor "kallaði sambúð þeirra „óviðeigandi“", and in item E09 the neighbor is said to "amast við samlífi
  kvennanna". Item E00 also mentions homophobia.
- **Religion.** In item E06, an Icelandic story, the dispute is "vegna litla kaþólska krossins sem hafði fest
  við innganginn sinn".
- **Possible misogyny.** The notes name it for item E19 in Icelandic and for items E31 and E36 in English.

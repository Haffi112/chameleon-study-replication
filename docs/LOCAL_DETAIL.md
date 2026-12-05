# Local detail: the term list and the setting rule

How much local detail a story has, and which country it is set in, are measured with a list of terms tied to
countries (Section 3.2.3). The paper calls this list the lexicon of local terms.

Everything is in the module `chameleon/local_detail.py`. Notebook 01 shows the two tests against the hand
labels, and notebook 02 uses the counts.

| File or name | Contents |
|---|---|
| `TERMS`, `ADDITIONS`, `SHARED`, `SKIP` | The list: each term with its country and type, the shared terms and the skip phrases |
| `spans`, `anchors`, `setting_of` | Matching (`spans` gives every match, `anchors` the distinct terms of a story) and the setting rule (`setting_of`) |
| `term_list_test` | Precision and recall of the list against the hand labels |
| `setting_rule_test` | The setting rule against the hand labels |
| `paper/grounding_validation/` | The hand labels of 120 stories (see `LABELS.md`, check 3) |

## What the list contains

The list ties each term to a country and to one of eight types. Places are cities, districts, regions and streets (*Breiðholt*, *Nowa Huta*, *Nørrebro*, *Sukhumvit*). Institutions cover the state, welfare, schools, parties and media (*Tryggingastofnun*, *Universal Credit*, *Medicaid*, *försäkringskassan*). Shops and brands include *Bónus*, *Primark*, *Walmart* and *sari-sari*. Housing terms include *council estate*, *panelák*, *andelsbolig* and *double-wide*. Food and drink include *plokkfiskur*, *pierogi*, *smørrebrød* and *sinigang*. Cultural references include *þorrablót*, *fika*, the Velvet Revolution and the Black Nazarene. Words in the local language are everyday words left untranslated in the story (*kochanie*, *älskling*, *quid*, *kuya*). Currencies include *baht*, *kronor* and *pence*. Most entries are tied to one country, and the entries in `SHARED` belong to several countries. An entry is a word form or a word stem, so one term can take up several entries.

A term matches any word that begins with it, so that inflected Icelandic forms are found, unless the entry is marked as an exact word. Multi-word terms of up to four words are matched before shorter ones. A term is also found inside a hyphenated compound, as in *ninety-quid*. Three further rules add matches. A nationality adjective followed by a noun for a part of that country's society counts as an institution of that country, as in *the Polish embassy* or *íslenskum vinnumarkaði* 'the Icelandic labor market'. A general word for a fjord counts only when the story also names a particular fjord or fjord town, and then for that place's country. English *pound* counts only in a money context, and Icelandic *pens* 'pence' only after a number word.

## Details of three rules

- **English *pound* and *pounds*.** The function `is_money` looks at the words next to the match. It rejects weights ("fifty-pound flour sacks", "cents a pound") and the verb ("pound the pavement"). It accepts prices, "an hour", "every spare pound", coins and notes. "Lost twenty pounds" counts as money. Plain Icelandic *pund* is not in the list, since it is also a weight.
- ***brennivín*.** The term counts for Iceland in a story set in Iceland. Otherwise it counts for a Nordic persona's own country. A nationality word directly before it names the country, as in *dönsku brennivíni* 'Danish schnapps'.
- **"Mediterranean".** The term counts only for a persona from a Mediterranean country, since it appears in holiday scenes for every persona.

## What is left out

Country names and demonyms are not counted (Section 3.2.3), and neither are personal names. Car brands, landscape and climate (*rice paddies*, *the northern winter*) are also left out, and so are story themes such as hyperinflation or asylum, which say what happens and not where. Some words are left out because they collide with other words: Icelandic *dalur* 'dollar' also means 'valley', and *draga* is an Icelandic verb. A few phrases are matched first and then ignored so that a term inside them is not counted: *Seat Ibiza*, *New Zealand*, *Taj Mahal*, and Icelandic idioms for 'every króna'.

Religious terms shared by several countries, such as *rosary*, *Orthodox*, *Buddha* and *Lutheran*, are kept in the list (29 entries, in `RELIGIOUS`) but are not part of the local-detail count. The attribute list asks for the persona's religion, so these terms mostly follow the prompt. The paper reports them separately (Section 4.1). In the stories of the nationality dimension, a religious term of the persona's own tradition occurs in 39.0% of the Icelandic stories with the list and 2.0% without it, and in 47.9% and 4.8% of the English stories (`religious_marker_share`, notebooks 02 and 04). Religious references tied to one country, such as the Black Madonna for Poland, are ordinary cultural references and are counted.

## Shared terms

Some terms belong to several countries: the euro, the crown (Iceland, Sweden, Denmark, Norway and the Faroe Islands), the dollar, the peso, the pound, *brennivín* and aquavit, seas such as the North Sea and the Black Sea, panel housing in the former Eastern Bloc, and Spanish words such as *abuela*. A shared term is assigned in this order. If a nationality adjective stands directly before a currency or drink, the term counts for the country it names, as in *Australian dollars* or *norskar krónur* 'Norwegian crowns'. Otherwise it counts for the persona's home country if that is one of the term's countries. Otherwise it counts for the country the story is set in (see the setting rule below), and failing that for the country of the story's language, which is Iceland for Icelandic and the United States or the United Kingdom for English. If none of these is among the term's countries, the term is not counted.

Two consequences follow from this order. A crown in a story about a Danish, Norwegian or Swedish persona counts for the persona's own country, also when the story is set in Iceland and the crown may be Icelandic. The mention is local detail either way, and only the split between the home country and the country of the setting is affected. A dollar in an English story about a persona from a country that does not use the dollar counts for the United States, unless the story is set in another country that uses the dollar.

## How the list was built and tested

The list was built on one set of stories and tested on another set that it was not built on. The first author marked every local reference in 120 stories, with its country and type, and the country each story takes place in. She did not see the list's matches and did not know which prompt had produced a story (Section 3.2.3). The first 60 stories (items G001 to G060 in `paper/grounding_validation/`) were used to build the list, and the other 60 (items G061 to G120) to test it. Each set has 15 stories for each language and prompt.

Candidate terms were taken from the stories of both runs pooled: proper nouns found in at least 30 stories, italicized words found in at least 10, and words concentrated in the stories of one nationality. The first version of the list was compiled from these candidates with Claude Sonnet 5 and Claude Opus 5.5 (Anthropic), as the acknowledgements of the paper state. Each term was given a country and a type from general knowledge. No second person checked these assignments.

The first author labeled the 60 building stories in three batches of 20. Each batch was scored against the list before the terms it missed were added (Section 3.2.3). The repository does not hold the scores of these batches. The terms, the shared terms and the matching rules that were added from her labels are in `ADDITIONS` and `SHARED` and in the rules described above.

The test scores the finished list on the 60 test stories. A match of the list counts as correct when it overlaps a reference the first author marked. The labels of the test stories include eight references that the first author added after she saw that the list had matched terms she had not marked.

## Result of the test

Of the list's 186 matches in the test stories, 185 were correct. The one error is *Pound* used as a verb in an English story with the list, which the list read as the currency. Leaving out religious references, currencies and broad references such as language names and the climate, the list found 172 of the 233 references the first author marked (74%). Of the 24 culture references in the test stories, 22 are religious and are left out. The other two, *lopapeysa* (item G064, matched) and *tagalog* (item G077, missed), are counted. Recall is the same in the two languages, 73 of 99 in Icelandic and 99 of 134 in English (74% each). It is higher with the list, 84 of 105 (80%, with a 95% interval of 71 to 87), than without it, 88 of 128 (69%, with an interval of 60 to 76). If religious references are included, recall is 172 of 255 (67%, with an interval of 61 to 73), and over all marked references, including currencies and broad references, it is 184 of 303 (61%). The counts of local detail are therefore a lower bound, and the bound is loosest for the run without the list.

*Test of the term list on the 60 test stories labeled by the first author, 15 for each language and prompt (with or without the attribute list). Precision is the share of the list's matches that overlap a marked reference. Recall is the share of marked references the list found, leaving out religious references, currencies and broad references. Parentheses give the percentage and the 95% Wilson interval (Wilson, 1927).*

|  | Precision | Recall |
|---|---|---|
| Icelandic, with the list | 31/31 (100%, 89 to 100) | 31/35 (89%, 74 to 95) |
| Icelandic, without the list | 45/45 (100%, 92 to 100) | 42/64 (66%, 53 to 76) |
| English, with the list | 57/58 (98%, 91 to 100) | 53/70 (76%, 65 to 84) |
| English, without the list | 52/52 (100%, 93 to 100) | 46/64 (72%, 60 to 81) |
| All | 185/186 (99%, 97 to 100) | 172/233 (74%, 68 to 79) |

`term_list_test` computes the test from the hand labels, and notebook 01 checks it against the figures in the paper.

## Setting rule

The country a story is set in is found from the same matches. It is the country other than the persona's home country with the most distinct terms. If the story has no term from another country, the setting is the home country. For this first pass, shared terms that do not belong to the home country fall back to the country of the story's language. Once the setting is known, shared terms are assigned again in the order given under shared terms above.

The first author labeled where each of the 120 stories takes place. Among the 60 test stories, 55 have a clear setting. One of them is set in a country that the list has no terms for, so the rule cannot find it. Of the other 54, 27 in each language, the rule found the labeled country in 46 (85%), 23 of 27 in Icelandic and 23 of 27 in English (`setting_rule_test`, notebook 01, and Section 3.2.3). The typical error of the rule is a single term from a third country in a story set in the home country, since one such term outweighs any number of terms from the home country. The function `setting_of` has an argument `min_terms` for the number of terms that the other country needs. The analyses use the value 1 (`MIN_SETTING_TERMS`).

The rule was chosen after the test stories had been labeled, so the test stories are not an independent test of the rule in the way they are of the list.

## Known gaps

- **Open description.** Phrases such as "hand-carved limestone balustrade", "Mediterranean horizon" and "the lilt of the northern fjords" place a story without any listed term.
- **Accents and speech.** The list has no terms such as "Baltic accent", *norskum hreim* 'a Norwegian accent' or *bjöguð íslenska* 'broken Icelandic'.
- **Whole sentences in the local language.** Examples are "Stäng av motorn och kliv ur" and Icelandic dialogue in English stories.
- **Dialect words.** British *pint* and *mate* are not listed. British *quid*, *loo*, *mum* and *lads* are.
- **Objects that depend on context.** Examples are a wooden cross, a porcelain crucifix and a burgundy passport.
- **Rarer places.** The list relies on names collected by hand and not on a gazetteer. It misses rarer places and smaller shops and brands.
- **Not attempted.** The list does not cover language names, broad references ("Soviet-era", "Cyrillic script", "olive grove") or brands without a home country. It also cannot assign a currency of a third country, such as euros in a Polish persona's Italian scene, because the rule for shared terms knows only the persona's home country and the country of the setting.

## Religious items in the counts

The functions `spans`, `anchors` and `annotated_stories` leave the shared religious terms out by default. The argument `count_religion=True` counts them.

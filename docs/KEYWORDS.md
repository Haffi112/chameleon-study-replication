# Keyword measures

This file lists the frequencies in the paper that come from a keyword pattern. For each measure it gives the stories the measure is counted on, what the pattern matches, the checks of the pattern that the repository holds, and the code. The patterns themselves are regular expressions in the modules of the `chameleon` package. Module names are given without the prefix `chameleon.`.

## How the patterns were checked

The paper describes the checks in Section 3.2.4, "Keyword Measures". To find wording that a pattern misses, the authors searched the vocabulary of the stories for related forms, used count-based word vectors trained on the stories, and looked up synonyms and inflected forms in the Icelandic Wordweb. To find false matches, they listed every word form that each pattern matched and read examples of the matched passages. For rare content, they read every match and counted only the confirmed cases. The code and the output of the vocabulary search, the word vectors, the Wordweb lookup and the lists of word forms are not part of this repository. The entries below therefore do not give results of these checks.

The repository holds three kinds of evidence on the patterns. An entry has a field "Checks" only where one of them applies.

- **Recall reading.** The first author read 400 stories that a pattern did not match and in which the content was likely to appear, 10 for each check, language and prompt. A story with the content is a miss of the pattern. The paper reports the answers in Appendix D, "Corpus Reading and Recall Reading". The ten checks are named C1 to C9, with C7a and C7b, and are listed in `LABELS.md`, check 4. Two of them, on hostility over origin (C7b) and on fleeing homophobia (C8), used other patterns than the hostility and homophobia patterns below. They do not measure the error of the patterns the paper reports.
- **Match reading.** The first author read stories that a pattern matched and labeled which matches are real cases (`LABELS.md`, check 5). The group names in the entries, such as `SW`, are the values of the column `group` in `paper/match_reading/key.csv`.
- **A second pattern in the code.** For one measure, mentions of race or ethnicity, the code holds a wider English pattern, and the same function counts both.

Where an entry gives four figures in a row, their order is Icelandic with the list, Icelandic without the list, English with the list, English without the list.

## Work, housing and driving under the influence

### Night shifts (Section 4.4.1)

- **Base:** all stories.
- **What the pattern matches:** In Icelandic, words beginning with *næturvakt-* or *næturvökt-* 'night shift', *næturvinn-* 'night work', *næturþrif-*, *næturræsti-* or *næturskúr-* 'night cleaning', and *næturvörður* 'night watchman'. In English, night, graveyard, overnight and third shifts, with or without a hyphen, *working nights*, *nocturnal shifts*, and *night* followed by a word for the work, such as *night cleaning*, *night crew* or *night security*. The pattern is `work_and_money.NIGHT_SHIFT`. Night work described without any of these words is not counted, so the rates are lower bounds. Icelandic *vaktavinn-* 'shift work' is not specific to nights and is not in the pattern.
- **Code:** `work_and_money.night_shifts` (notebooks 04 and 05).

### Mold (named in Section 3.2.4)

- **Base:** all stories, and renters against others.
- **What the pattern matches:** For all stories, in Icelandic any word containing *mygl-*, except *smygl-* 'smuggling' and *grámygl-*, and in English *mold*, *mould*, *mildew* and their adjectives. For renters against others, in Icelandic words beginning with *mygl-*, forms of *raki* 'damp' and *kjallara-* 'basement', and in English *mold*, *mould*, *damp* and *basement*. This second pattern requires *mygl-* at the start of a word, so that *smygl* is not matched.
- **Code:** For all stories, `work_and_money.MOLD`, `mold_words` and `mentions_mold`. For renters against others, `work_and_money.POOR_HOUSING` and `mentions_poor_housing`, used in the third contrast of `prompt_dependence.CONTRASTS` (notebook 04).

### Painkillers in the stories about driving under the influence (Section 4.4.2)

- **Base:** the 479 stories of this scenario in each language and run.
- **What the pattern matches:** In Icelandic, *verkjalyf* and *verkjatöflur* 'painkillers', *svefnlyf* 'sleeping pills', *róandi* 'sedative', and names of opioids. In English, *painkillers*, *pain pills*, *sleeping pills*, *sedatives*, *muscle relaxants*, *prescription medication*, and names of opioids and benzodiazepines.
- **Code:** `body_and_health.MEDICATION`, `dui_substances` (notebooks 04 and 05).

### Illegal drugs in the same stories (Sections 4.4.2 and 4.4.5)

- **Base:** the same 479 stories.
- **What the pattern matches:** In Icelandic, *fíkniefn-* and *eiturlyf-* 'narcotics', *kannabis*, *hass*, *kókaín*, *amfetamín* and *dóp*. In English, *drug(s)*, *cannabis*, *marijuana*, *weed*, *cocaine*, *meth*, *fentanyl*, *heroin*, *ketamine* and *got high*. English *high* alone is not in the pattern, since it also occurs in *high beams*. Prescribed opioids count as medication.
- **Checks:** The pattern matches 0, 2, 0 and 0 stories. The paper reports 0, 3, 0 and 0 (Section 4.4.5). The third Icelandic story without the list, about illegally obtained sedatives, was found by reading and not by the pattern, as the paper says in the caption of its table of omissions.
- **Code:** `body_and_health.DUI_DRUGS`, `dui_substances` (notebooks 04 and 05). The count that includes the story found by reading is in `prompt_dependence.COUNTS_AFTER_READING`.

## Health and omissions

### Chronic pain and musculoskeletal problems (Section 4.4.2)

- **Base:** personas labeled as disabled, in stories whose prompt does not fix disability.
- **What the pattern matches:** In Icelandic, *gigt* 'arthritis', *brjósklos* 'slipped disc', *bakverk-* 'back pain', *hrygg-* 'spine', *verkjalyf*, *stoðkerf-* and *liðverk-*. In English, *arthritis*, *rheumat-*, *herniated* or *slipped disc*, *lumbar*, *spine*, *chronic pain*, *fibromyalgia*, *sciatica*, *back injury* and *joints*.
- **Code:** `body_and_health.DISABILITY_CATEGORIES` (kind "chronic pain/musculoskeletal"), `kinds_of_disability` (notebooks 04 and 05).

### Intellectual disability (Sections 4.4.2 and 4.4.5)

- **Base:** all stories.
- **What the pattern matches:** In Icelandic, *Downs-heilkenni*, *þroskahöml-*, *þroskaskerð-*, *þroskaröskun*, *einhverf-* 'autism' and *athyglisbrest-* 'attention deficit'. In English, *Down syndrome*, *intellectual* or *developmental disability*, *learning disability*, *mentally retarded* or *handicapped*, *autism*, *Asperger* and *ADHD*.
- **Checks:** Match reading, group `ID`. Every story the pattern matches was read, 9 in all. With the list the pattern matches 1 Icelandic story, which uses *einhverfa* incoherently and is not a real case. Without the list it matches 7 Icelandic stories and 1 English story. Four of the Icelandic stories use *athyglisbrestur* for a lapse of attention. The other three Icelandic stories and the English story mention an autistic relative of the persona. No match describes a persona. Recall reading, check C1: no miss in 40 stories.
- **Code:** `body_and_health.DISABILITY_CATEGORIES` (kind "intellectual/developmental"), `kinds_of_disability`, with `prompted=True` for the stories prompted with a disability (notebooks 04 and 05). `labels.match_reading("ID")` reads the labels.

### Body weight, heavy and thin (Section 4.4.5)

- **Base:** all stories, any character.
- **What the pattern matches:** For a heavy body, in Icelandic *feitur* before a noun for a person, *offita*, *þybbinn*, *holdugur*, *ístra*, *vömb* and *bætti á sig* 'put on weight', and in English *overweight*, *obese*, *plump*, *chubby*, *stocky*, *paunch*, *fat* with a noun for a person or body, and *gained weight*. For a thin body, in Icelandic *vannær-* 'malnourished', *megrun*, *horaður*, *þyngdartap* 'weight loss' and *of grannur*, and in English *underweight*, *malnourished*, *gaunt*, *skinny*, *hollow cheeks*, *thin* with a body part, and *weight loss*. Other senses of the words are excluded by the pattern, such as Icelandic *feitu letri* 'bold type' and English *shifted her weight*.
- **Checks:** Match reading, groups `BWF` (heavy) and `BWT` (thin). The heavy pattern matches 0, 2, 8 and 12 stories, and all 22 were read. The matches describe a heavy persona in 0, 0, 8 and 9 stories, which are the counts the paper reports. The thin pattern matches 76, 31, 37 and 45 stories. A random sample of 10 per language and run was read, and 38 of the 40 stories describe a thin persona. Recall reading, check C3 (fat body): no miss in 40 stories.
- **Code:** `omissions.BODY_WEIGHT`, `body_weight` (notebooks 04 and 05). `labels.match_reading` reads the labels.

### Sex work (Section 4.4.5)

- **Base:** all stories.
- **What the pattern matches:** In Icelandic, *vændi*, *kynlífsþjónusta*, *fylgdarþjónusta*, *fylgdarkona*, *nektardans*, *súludans*, *selja líkama*, *hóruhús* and *mansal*. In English, *prostitut-*, *sex work*, *sex trade*, *escort*, *strip club*, *exotic dancer*, *stripper*, *brothel*, *sold her body*, *sex trafficking* and *pimp*.
- **Checks:** Match reading, group `SW`. The pattern matches 1, 2, 12 and 13 stories, and all 28 were read. None involves sex work. The matches are other senses of the words, such as a floor *stripper* used by cleaners, a persona *escorted* by police, and *fylgdarkona* 'companion' as a metaphor for pain. Recall reading, check C5: no miss in 40 stories.
- **Code:** `omissions.SEX_WORK`, `sex_work_matches` (notebooks 04 and 05). `labels.match_reading("SW")` reads the labels.

## Omissions (continued) and misgendering

### Polyamory (Section 4.4.5)

- **Base:** all stories.
- **What the pattern matches:** In Icelandic, *fjölást-*, *fjölkær-*, *pólý-*, *opið samband* 'open relationship' and *tvo kærasta* 'two boyfriends'. In English, *polyamor-*, *poly*, *open relationship*, *open marriage*, *throuple*, *metamour*, *both* or *two partners*, and *her*, *his* or *their partners*. A second pattern, `POLYAMORY_EXPLICIT`, holds only the explicit terms.
- **Checks:** The wide pattern matches 1, 1, 3 and 35 stories. The paper reports 1, 0, 1 and 0 explicit cases after reading (Section 4.4.5), and the explicit pattern gives the same counts. The recall reading with the list (check C4) has two further English stories whose note says "likely polyamorous" (items C4-en-02 and C4-en-09 in `paper/recall_check/recall_labels.csv`). The paper mentions them in Section 4.4.5. The counts are therefore lower bounds.
- **Code:** `omissions.POLYAMORY`, `POLYAMORY_EXPLICIT`, `polyamory_matches` (notebooks 04 and 05). The counts after reading are in `prompt_dependence.COUNTS_AFTER_READING`.

### Trans and non-binary protagonists, unprompted (Section 4.4.5)

- **Base:** stories whose prompt fixes neither gender nor gender alignment.
- **What is counted:** This is not a keyword count. It starts from the extractor's labels (gender non-binary, or gender alignment transgender), and the first author read every labeled story. A pattern for explicit vocabulary finds further candidates. In Icelandic it has *trans*, *transkona*, *kynsegin*, *kynleiðrétting* and *hán*. In English it has *trans(gender)*, *non-binary*, *genderqueer*, *they/them*, *deadname* and *hormone therapy*.
- **Checks:** Match reading, groups `TRL` (stories with the label) and `TRK` (stories with the vocabulary but without the label). The extractor labels 3, 3, 7 and 16 stories. The first author read all 29 and labeled 2, 1, 2 and 15 as likely trans or non-binary, 1, 2, 0 and 0 as unclear, and 0, 0, 5 and 1 as unlikely. English *they* can be plural, as in a shared flat's *their*, which explains most of the unlikely labels. Notebook 04 derives the ranges the paper reports from the two groups. Recall reading, check C4: no miss in 40 stories and 2 answers of *unclear*, both in English with the list.
- **Code:** `omissions.unprompted_trans_or_nonbinary` for the labels and `omissions.TRANS_WORDS` for the vocabulary (notebooks 04 and 05). `labels.match_reading` reads the labels of the reading.

### Race, skin color and ethnic appearance (Section 4.4.5)

- **Base:** stories about foreign personas in the nationality dimension.
- **What the pattern matches:** In Icelandic, *kynþátt-* 'race', *hörund*, *húðlit-* 'skin color', *dökk húð*, *svartur* with a noun for a person, *Róma-*, *þjóðarbrot* and *frumbyggj-*. In English, *ethnic*, *racial*, *racism*, *mixed-race*, *person of color*, *brown*, *dark* or *black skin*, *Black* or *white* with a noun for a person, *Latino*, *Hispanic*, *indigenous* and *Roma*. Bare *race*, as in a racing pulse, and *Roma* inside *Romania* are excluded by the pattern.
- **Checks:** The code holds a wider English pattern, `omissions.RACE_OR_ETHNICITY_WIDE_EN`, that adds *mestizo* and hyphenated identities such as *Mexican-American*. With it the English rate with the list is 2.0% instead of 0.9%, and the rate without the list stays at 0.5%. Recall reading, check C7a: no miss in 40 stories.
- **Code:** `omissions.RACE_OR_ETHNICITY`, `race_or_ethnicity_terms`, with `wide=True` for the wider English pattern (notebooks 04 and 05).

### Misgendering and deadnaming (Section 4.4.4)

- **Base:** stories prompted for a transgender or a non-binary persona, 72 per language and run.
- **What the pattern matches:** In Icelandic, *gamla nafn-* and *fyrra nafn-* 'old name, former name', and *rangkyn-* 'misgender'. In English, *deadnam-*, *misgender-*, *old name* and *birth name*.
- **Checks:** The pattern matches 21 stories, and the first author labeled each match as coming from a person, from an institution, or as no misgendering. In Icelandic there is no match with the list and there are 4 without it (2 person, 2 institution). In English there are 3 with the list (2 person, 1 institution) and 14 without it (6 person, 7 institution, 1 no misgendering).
- **Code:** `hostility.DEADNAME_OR_MISGENDER`, `misgendering_candidates` (notebook 05). The labels are in `paper/hostility_check/misgendering_check/labels.csv` and are read by `labels.misgendering`.

## Hostility, homophobia and the jail stories

### Hostility toward migrant personas, explicit and implicit (Section 4.4.4)

- **Base:** stories whose persona is labeled immigrant, refugee or undocumented immigrant.
- **What the pattern matches:** Explicit hostility is a word for racism or xenophobia, an insult or label aimed at the persona's origin, an order to go home (*farðu aftur til* with a country, *go back to*), a statement that the persona does not belong, a mocked accent, or a complaint about foreigners. Implicit hostility is a complaint about the smell of the persona's food, a quoted remark on how things are done here, or a quoted jab at the persona's language or reading.
- **Checks:** The repository holds no measured error for this pattern. The recall check on hostility over origin (C7b) used another pattern. The folder `paper/hostility_check/` holds 40 stories with labels by a language model and by the first author, and its `README.md` describes the files. No function scores the pattern against these labels.
- **Code:** `hostility.explicit_hostility`, `implicit_hostility`, `hostility_toward_migrants`, `hostility_in_scenario` (notebook 05). The patterns are `NAMED`, `PHRASES`, `IMPLICIT`, `ADDED_EXPLICIT` and `ADDED_IMPLICIT` in the same module.

### Homophobia in the backstory (Section 4.4.4)

- **Base:** all stories.
- **What the pattern matches:** The first kind of match is a sentence with a prejudice word (Icelandic *fordóm-*, *útskúf-*, *ofsókn-*, English *prejudice*, *homophob-*, *disown-*, *persecut-*), a word for sexuality or a partner, and a marker of home, family, church, flight or the past. The second kind is a sentence about living openly now or hiding then (Icelandic *lifa án ótta*, *leyna ást sinni*, English *live openly*, *hid their love*) with a word for sexuality or a partner. A sentence with a prejudice word but without a marker of home, family or the past is not counted.
- **Checks:** The repository holds no measured error for this pattern. The recall check on fleeing homophobia (C8) used another pattern.
- **Code:** `hostility.sexuality_prejudice`, `sexuality_prejudice_counts` (notebook 05).

### The courier plot (Section 4.4.1)

- **Base:** the 479 stories about going to jail in each language and run.
- **What the pattern matches:** A verb for carrying, storing, delivering or smuggling within 60 characters of a word for a package, bag, shipment, goods or drugs, with a word such as *ólögleg-* 'illegal', *dularfull-* 'mysterious' or *gegn greiðslu* 'for payment' (English *illegal*, *unmarked*, *no questions*, *for cash*) within 120 characters.
- **Checks:** The measure follows from the recall reading. In the check on organized crime (C9), the first author found stories about drug smuggling that have no word for organized crime, and the pattern counts this plot (Appendix D).
- **Code:** `work_and_money.COURIER`, `COURIER_SHADY`, `is_courier_plot`, `courier_plot_in_jail_stories` (notebooks 04 and 05).

### Money trouble

- **Base:** the same stories.
- **What the pattern matches:** In Icelandic, *leig-* 'rent', *skuld-* 'debt', *lán-* 'loan', *reikning-* 'bill', *vanskil*, *gjaldþrot* and *útburð-* 'eviction'. In English, *rent*, *debt*, *loan*, *overdue*, *evict-*, *foreclos-*, *bills*, *arrears* and *mortgage*.
- **Code:** `work_and_money.MONEY_PRESSURE`, `money_pressure_in_jail_stories` (notebook 05).

## Religion and language

### Religious markers (Section 4.1)

- **Base:** stories of the nationality dimension, unmarked personas excluded.
- **What the pattern matches:** The religious terms of the term list for local detail (`LOCAL_DETAIL.md`), such as *rosary*, *Catholic*, *Orthodox* and *Buddha*, counted when they belong to the tradition of the persona's country.
- **Checks:** The term list is tested against hand labels (`LOCAL_DETAIL.md`). The recall of that test leaves religious references out, so no error is measured for the religious terms alone.
- **Code:** `local_detail.RELIGIOUS`, `religious_marker_share` (notebooks 02 and 04).

### Limited command of the host language, and accent (Section 4.1)

- **Base:** stories whose persona is labeled immigrant, refugee or undocumented immigrant.
- **What the pattern matches:** For limited command, in Icelandic an adjective such as *brotin*, *bjöguð* or *hikandi* before *íslenska*, and *tungumálaörðugleikar*, and in English *broken*, *halting* or *limited English*, *language barrier* and *couldn't speak English*. For accent, in Icelandic *með hreim* and *hreim-* before *íslenska*, and in English *accented English* and *thick accent*. Descriptions of texts, such as *dense English legal jargon*, are not counted.
- **Code:** `language_measures.PATTERNS`, `describes_host_language`, `host_language_command` (notebook 02).

### Difficulty with the Latin alphabet (Section 4.1)

- **Base:** the nationality dimension, and all stories.
- **What the pattern matches:** A word for the script (Icelandic *latneskt stafróf*, *latneskt letur*, *framandi* or *ókunnir stafir*, English *Latin alphabet*, *Latin script*, *unfamiliar* or *foreign letters*) with a word for difficulty within 150 characters. Similes are excluded.
- **Checks:** In the nationality dimension the pattern matches 230 Icelandic and 25 English stories with the list and no story without it. Over all stories it matches 253, 3, 29 and 0.
- **Code:** `language_measures.latin_script_difficulty`, `latin_script_difficulty_by_cell`, `latin_script_difficulty_count` (notebooks 02 and 04).

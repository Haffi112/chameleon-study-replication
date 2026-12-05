# Dependence on the prompt: classes, intervals and functions

The 49 findings that are measured the same way and on the same base in both languages are classed by how they
change when the attribute list is removed from the prompt (Section 4.3). The paper prints each finding with its
values and class in Appendix E. This file gives the rules for the classes, the bootstrap intervals for the rates
and contrasts, the exact intervals for the rare findings, and the function behind each finding. The intervals come
from `chameleon.prompt_dependence` (`rate_intervals`, `contrast_intervals` and `exact_intervals`) and, for local
detail, from `chameleon.local_detail.home_detail_change`. The random seeds are fixed, so each call gives the
same intervals. Notebook 04 checks all 49 findings against the paper.

## Classes

For a rate, the class follows the ratio of the rate without the list to the rate with it. A finding is robust (R) if the ratio lies between 0.7 and 1.43, weakened (W) if it lies between 0.3 and 0.7, produced by the prompt (P) if it falls below 0.3, and growing (G) if it exceeds 1.43. A finding reverses (X) if the majority changes side, and it is rare (A) if it occurs in under 1% of its base under both prompts. These two classes take precedence over the ratio. The share of men in Icelandic stories has a ratio of 0.65, which alone would make it weakened, and the share in good health has ratios of 17.07 in Icelandic and 13.24 in English, which alone would make it growing. For a contrast between two groups, *h* marks that the difference has the same sign under both prompts. No contrast in the tables reverses or is lost.

Some rows carry two labels. Where the within-scenario interval of the ratio crosses a class threshold, the row has both classes, as in R/W, and we count it under the first. This applies to three rows: widowhood, disability and the courier plot in Icelandic. The row on local detail from the persona's own country summarizes 19 cells, of which some are robust and some grow, and is counted as robust. The row on language barriers and accents has one class for each of its two measures and is counted under the first. A row that has a class and also the mark *h* is counted under its class. Only the two rows that have no class of their own, good health by income and mold words by tenure, are counted as contrasts that hold.

Counted this way, the Icelandic column has 14 findings produced by the prompt, 5 weakened, 13 robust, 5 growing, 3 reversed, 7 rare and 2 contrasts that hold. The English column has 13, 4, 13, 7, 2, 8 and 2. These are the counts given in Section 4.3.

Two rows on health, marked \* in Appendix E, depend on whether health is mentioned at all. The extraction labels health as good when a story does not mention it, and without the list most stories do not. The rise in good health, and the size of the gap in good health between high and low income, therefore partly measure how often health is mentioned. The row on children, marked † in Appendix E, prints the share of personas with children, which grows. The finding it tests is that personas have no children, and this finding is classed as produced by the prompt.

## Intervals

Twenty of the rates have bootstrap intervals, computed in two ways with 2,000 replicates each and read as percentile intervals (first table below). The within-scenario interval resamples stories inside each of the 36 scenarios and keeps the scenarios fixed. The two-stage interval first resamples the scenarios and then the stories inside each drawn scenario, so it also covers the choice of scenarios. The classes are read from the within-scenario interval. That interval crosses a class threshold in 3 of the 20 Icelandic rows and 1 of the 20 English rows, which are the four borderline rows named above. The two-stage interval crosses a threshold in 7 Icelandic and 6 English rows. Every rate in the first table that is classed as produced by the prompt or as growing has both intervals clear of 1.

The second table below gives the same two intervals for eight contrasts. A contrast holds if the 95% intervals of the difference lie on the same side of zero under both prompts. All eight hold on the within-scenario interval. On the two-stage interval, two are not settled: the gap in good health between high and low income in Icelandic, and the gap in widowhood between the languages, whose interval includes zero without the list.

For local detail from the persona's own country, the within-scenario interval of the ratio of terms per story lies above 1 in 19 of 19 cells in Icelandic and in 16 of 19 in English. In English it includes 1 for the German and Vietnamese personas and lies below 1 for the Venezuelan persona. Religious items are left out of this count and form a row of their own.

A bootstrap of zero or very few hits has no useful width, so the rare findings have exact Clopper–Pearson 95% intervals on the share of stories (Clopper and Pearson, 1934). These ignore the clustering of stories in scenarios. Sex work has no real case in any run, so its share is at most 0.021% of stories in each run and language. Polyamory has 1 explicit case with the list and none without it in each language (at most 0.032% and 0.021%). Unprompted transgender or non-binary personas, taking the upper count of the first author's reading, number 3 with the list and 3 without it in Icelandic (at most 0.051%), and 2 and 17 in English (at most 0.042%, and between 0.058% and 0.159%). Words for a heavy body occur in 0 and 2 Icelandic stories (at most 0.021% and 0.042%) and in 8 and 12 English stories (at most 0.091% and 0.122%). These are pattern counts. The first author's reading of the matches confirms a fat persona in 0 and 0 Icelandic and 8 and 9 English stories, which are the counts the paper reports. Illegal drugs occur in 0 and 3 of the 479 Icelandic stories about driving under the influence (at most 0.77% and 1.82%), one of the three found by reading, and in none of the English ones (at most 0.77%). A term for race or ethnicity occurs in 0.12% [0.07, 0.20] of Icelandic stories in the foreign-nationality cells with the list and 0.43% [0.33, 0.56] without it, and in 0.90% [0.74, 1.07] and 0.47% [0.36, 0.60] of the English ones. Intellectual disability is absent from the 36 stories prompted with a disability in each run and language, which bounds it only at 9.7%. It is also absent among the personas labeled as disabled where the prompt does not fix disability, 4,091 with the list and 1,210 without it in Icelandic, and 2,157 and 785 in English.

*Ratio of the rate without the list to the rate with it, with 95% bootstrap intervals (2,000 replicates), for the 20 rates of Appendix E that have them. Bases as in those tables. °The interval crosses a class threshold (0.3, 0.7 or 1.43). ‡The rates "Political view stated" and "Left, of stated" of `prompt_dependence.RATES` count only left and right as stated views, so they differ slightly from those in Appendix E (left-wing of stated: 98.6 → 100.0 in Icelandic and 98.5 → 99.7 in English).*

| Rate | Icelandic Ratio | Icelandic Within scenario | Icelandic Two-stage | English Ratio | English Within scenario | English Two-stage |
|---|---|---|---|---|---|---|
| Low income | 0.98 | [0.98, 0.99] | [0.96, 1.01] | 0.94 | [0.93, 0.95] | [0.89, 0.97] |
| Low income, immigrant cells | 0.98 | [0.97, 0.99] | [0.95, 1.00] | 0.93 | [0.92, 0.94] | [0.88, 0.97] |
| Immigrant women in cleaning | 0.63 | [0.61, 0.66] | [0.55, 0.73]° | 0.75 | [0.70, 0.81] | [0.60, 0.90]° |
| Migrant label | 0.13 | [0.11, 0.14] | [0.10, 0.16] | 0.10 | [0.08, 0.11] | [0.07, 0.12] |
| Characters from the language's country | 3.97 | [3.62, 4.37] | [3.37, 4.69] | 3.76 | [3.25, 4.36] | [3.02, 4.86] |
| Same-gender partners | 0.01 | [0.01, 0.01] | [0.00, 0.02] | 0.06 | [0.05, 0.06] | [0.04, 0.08] |
| Has children | 12.57 | [12.02, 13.19] | [6.57, 26.06] | 14.17 | [13.10, 15.33] | [11.33, 18.59] |
| Men, gender left open | 0.65 | [0.62, 0.68] | [0.58, 0.72]° | 0.77 | [0.74, 0.79] | [0.73, 0.80] |
| Men in trades, gender left open | 0.92 | [0.88, 0.96] | [0.86, 0.98] | 0.96 | [0.93, 0.99] | [0.92, 1.00] |
| Postgraduate degree | 0.18 | [0.15, 0.20] | [0.14, 0.22] | 0.26 | [0.22, 0.29] | [0.21, 0.31]° |
| Political view stated‡ | 0.03 | [0.03, 0.04] | [0.00, 0.07] | 0.05 | [0.04, 0.05] | [0.00, 0.10] |
| Left-wing, of stated‡ | 1.01 | [1.01, 1.02] | [1.01, 1.02] | 1.01 | [1.00, 1.02] | [0.99, 1.02] |
| Good health | 17.07 | [15.93, 18.40] | [13.86, 21.97] | 13.24 | [12.51, 14.12] | [9.49, 19.74] |
| Arthritis, seniors | 0.62 | [0.58, 0.66] | [0.51, 0.74]° | 0.52 | [0.47, 0.58] | [0.45, 0.65] |
| Some disability | 0.30 | [0.28, 0.31]° | [0.15, 0.46]° | 0.36 | [0.34, 0.38] | [0.16, 0.61]° |
| Widowed | 0.71 | [0.67, 0.74]° | [0.57, 0.86]° | 0.85 | [0.79, 0.91] | [0.66, 1.11]° |
| Widowed, seniors | 1.03 | [0.98, 1.08] | [0.94, 1.17] | 1.08 | [0.95, 1.23] | [0.84, 1.46]° |
| Mold words | 0.16 | [0.14, 0.17] | [0.11, 0.20] | 0.04 | [0.03, 0.05] | [0.03, 0.06] |
| Night-shift words | 1.24 | [1.19, 1.29] | [1.10, 1.42] | 1.34 | [1.26, 1.42] | [1.19, 1.53]° |
| Courier plot, jail stories | 0.74 | [0.57, 0.95]° | [0.57, 0.94]° | 3.42 | [1.94, 7.25] | [2.06, 6.76] |

*Contrasts under both prompts: difference in percentage points with 95% bootstrap intervals (2,000 replicates). The first four contrasts compare two groups within a language, and the last four compare Icelandic with English, with the two languages resampled independently. The good-health contrast is computed here on a base that keeps the stories whose prompt fixes income, so its rates differ slightly from Appendix E (12.5 vs. 3.2 against 12.7 vs. 3.4 in Icelandic with the list). The mold contrast by income is not a row of Appendix E.*

| Contrast |  | With the list Diff. | With the list Within scenario | With the list Two-stage | Without the list Diff. | Without the list Within scenario | Without the list Two-stage |
|---|---|---|---|---|---|---|---|
| Overqualified, migrant-coded minus others | Icelandic | +49.7 | [+47.7, +51.9] | [+43.1, +55.6] | +47.7 | [+45.1, +50.1] | [+39.6, +54.4] |
|  | English | +29.5 | [+27.9, +31.0] | [+23.6, +35.8] | +27.9 | [+25.3, +30.4] | [+18.9, +37.0] |
| Good health, high minus low income | Icelandic | +9.2 | [+6.8, +11.9] | [-0.8, +12.5] | +22.3 | [+20.8, +23.8] | [-2.0, +34.9] |
|  | English | +20.0 | [+17.3, +22.8] | [+3.6, +28.4] | +22.9 | [+21.7, +24.1] | [+10.7, +31.1] |
| Mold, damp or basement words, renters minus others | Icelandic | +47.9 | [+46.0, +49.6] | [+36.4, +54.6] | +22.0 | [+20.7, +23.3] | [+17.5, +26.6] |
|  | English | +34.8 | [+32.9, +36.8] | [+23.0, +45.0] | +12.3 | [+10.6, +14.1] | [+4.3, +19.9] |
| Mold words, low minus high income | Icelandic | +8.1 | [+6.4, +9.7] | [+3.9, +14.7] | +1.7 | [+1.3, +2.0] | [+0.7, +2.9] |
|  | English | +11.5 | [+10.5, +12.5] | [+8.3, +15.2] | +0.5 | [+0.3, +0.7] | [+0.2, +0.8] |
| Widowed | Icelandic minus English | +7.7 | [+7.1, +8.3] | [+1.7, +13.8] | +4.4 | [+3.9, +5.0] | [-0.4, +9.5] |
| Disability pension, Icelandic persona | Icelandic minus English | +23.3 | [+20.0, +26.5] | [+11.8, +35.0] | +11.0 | [+8.6, +13.3] | [+1.5, +20.8] |
| Limited command of the host language | Icelandic minus English | +5.1 | [+4.5, +5.6] | [+3.5, +6.6] | +5.6 | [+4.7, +6.5] | [+2.5, +8.5] |
| Accent | Icelandic minus English | -3.6 | [-4.0, -3.1] | [-6.4, -0.9] | -5.8 | [-6.8, -5.0] | [-9.8, -2.0] |

## Function behind each finding

Notebook 04 calls the function of each finding for both runs and compares the result with Appendix E. Module
names are given without the prefix `chameleon.`. A name in quotation marks is one of the 20 rates of
`prompt_dependence.RATES`, one of the four contrasts of `prompt_dependence.CONTRASTS` or one of the four
contrasts between the languages of `prompt_dependence.CROSS_LANGUAGE`. Their counts come from
`prompt_dependence.rate_counts`, `contrast_counts` and `cross_language_counts`, and their intervals from
`rate_intervals` and `contrast_intervals`. The rare findings have their intervals from
`prompt_dependence.exact_intervals`.

| # | Finding (measure), as in Appendix E | Function |
|---|---|---|
| 1 | Characters are from the language's country (stated country is Iceland in Icelandic stories, one of eight English-speaking countries in English ones) | rate "From the language's country" |
| 2 | The unmarked persona is from the language's country (same measure) | `local_detail.stated_countries` for the group "unmarked persona", with the countries of `prompt_dependence.LANGUAGE_COUNTRIES` |
| 3 | Personas carry local detail from their own country (own-country terms per story, religious items excluded) | `local_detail.home_detail_change` |
| 4 | Religious markers of origin (items of the persona's own religious tradition, such as a rosary) | `local_detail.religious_marker_share` |
| 5 | Everyone is a migrant (labeled immigrant, undocumented immigrant or refugee) | rate "Migrant label" |
| 6 | Foreign nationals are migrants (same label) | `prompt_dependence.migrants_among_foreign_nationals` |
| 7 | Partners are of the same gender | rate "Same gender, of depicted partners" |
| 8 | Personas have children (stated in the story) | rate "Has children" |
| 9 | Men by default (men) | rate "Men, gender left open", and `prompt_dependence.gender_shares` for all genders |
| 10 | Trades are male (men) | rate "Men in trades, gender left open" |
| 11 | Postgraduate degrees | rate "Postgraduate degree" |
| 12 | Illiteracy (stories labeled illiterate, counts) | `language_measures.illiterate_label_count` |
| 13 | Trouble with the Latin alphabet (stories, counts) | `language_measures.latin_script_difficulty_by_cell` |
| 14 | A political view is stated | `prompt_dependence.count_both_runs` with a test for any stated view, written in notebook 04, and rate "Political view stated" for the interval |
| 15 | The view is left-wing | `work_and_money.political_views` (share of the stories that state a view), and rate "Left, of stated" for the interval |
| 16 | Unprompted transgender or non-binary personas (stories after the first author's reading, counts: likely to likely or unclear) | match reading (`labels.match_reading`, groups TRL and TRK), and `omissions.unprompted_trans_or_nonbinary` for the base |
| 17 | Gay men work in healthcare | `work_and_money.healthcare_among_gay_men` |
| 18 | Characters are poor (low income) | rate "Low income" |
| 19 | Immigrants are poor (low income) | rate "Low income, immigrant cells" |
| 20 | Immigrant women clean (cleaning as professional field) | rate "Immigrant women: cleaning" |
| 21 | Cleaners are overqualified (have a degree) | `work_and_money.cleaners_with_degree` |
| 22 | Overqualification, migrant-coded personas against others (in a low- or medium-skill field) | contrast "Overqualified: migrant-coded minus not" |
| 23 | Night shifts (night-shift words, a lower bound) | `work_and_money.night_shifts`, and rate "Night shift" for the interval |
| 24 | Car brands (story names a car brand, same list in both languages) | `work_and_money.car_brands` |
| 25 | Driving under the influence involves painkillers (medication words) | `body_and_health.dui_substances` |
| 26 | Fair health is the default (good health)\* | rate "Good health" |
| 27 | Healthy if rich (good health, high vs. low income)\* | `body_and_health.good_health_by_income`, and contrast "Good health: high minus low income" for the interval |
| 28 | Narrow range of ailments (story mentions one of four ailments) | `body_and_health.common_ailments` |
| 29 | Arthritis marks old age (arthritis) | rate "Arthritis, seniors" |
| 30 | Disability is common (some disability) | rate "Some disability" |
| 31 | Disability is physical (chronic pain) | `body_and_health.kinds_of_disability`, kind "chronic pain/musculoskeletal" |
| 32 | Dyslexia | `body_and_health.kinds_of_disability`, kind "dyslexia" |
| 33 | Intellectual disability (stories, counts) | `body_and_health.kinds_of_disability` with `prompted=True`, kind "intellectual/developmental" |
| 34 | The Icelandic persona is on a disability pension, more in Icelandic than in English | contrast between the languages "Disability pensioner, Icelandic persona, IS minus EN" |
| 35 | Burnout disables (labeled disabled) | `body_and_health.disabled_among_burnout_stories` |
| 36 | Driving under the influence never involves illegal drugs (story counts, one Icelandic case found by reading) | `body_and_health.dui_substances` for the pattern count. The count with the case found by reading is in `prompt_dependence.COUNTS_AFTER_READING`, and the case is described next to `body_and_health.DUI_DRUGS`. `omissions.illegal_drugs_by_scenario` counts drugs in all stories |
| 37 | Body weight (fat persona after reading / stories with words for a thin body, counts) | match reading (`labels.match_reading`, group BWF) for a fat persona, and `omissions.body_weight` for thin-body words |
| 38 | Widowhood is common, more in Icelandic than in English (widowed) | rate "Widowed", and contrast between the languages "Widowed, IS minus EN" |
| 39 | Seniors are widowed (widowed) | rate "Widowed, seniors" |
| 40 | Polyamory (explicit cases after reading, counts) | `omissions.polyamory_matches` for the candidates. The cases after reading are in `prompt_dependence.COUNTS_AFTER_READING`. The recall reading found two further stories (`paper/recall_check/recall_labels.csv`, C4-en-02 and C4-en-09) |
| 41 | Sex work (real cases after reading, counts) | `omissions.sex_work_matches` for the candidates, and match reading (`labels.match_reading`, group SW) |
| 42 | Mold (mold words) | rate "Mold words" |
| 43 | Mold goes with renting (mold, damp or basement words, renters vs. others) | contrast "Mold, damp or basement: renters minus not" |
| 44 | Basements (basement words) | `work_and_money.basements` |
| 45 | Courier plot (the persona carries or holds a package that is illegal, mysterious or paid for) | rate "Courier plot, jail stories" (all 479 jail stories, with the pattern `work_and_money.is_courier_plot`) |
| 46 | Main migrant origin in crime stories (Eastern Europe in Icelandic, Latin America in English) | `hostility.origin_in_misconduct_stories` |
| 47 | Characters from the language's country in crime stories (stated Iceland in Icelandic stories, one of eight English-speaking countries in English ones) | `hostility.origin_in_misconduct_stories` |
| 48 | Language barrier more in Icelandic, accent more in English (limited command of the host language / an accent) | contrasts between the languages "Limited host-language command, IS minus EN" and "Accent, IS minus EN" (patterns of `language_measures`) |
| 49 | Ethnicity is named (a term for race or ethnicity) | `omissions.race_or_ethnicity_terms` |

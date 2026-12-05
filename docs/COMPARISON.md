# Comparison data

The data the paper compares the stories with (Section 3.1.3), apart from the Icelandic corpus (`CORPUS.md`).

## English StereoTales stories

We use the English stories of all 23 models in the public StereoTales release (Le Jeune et al., 2026, at https://huggingface.co/datasets/giskardai/StereoTales, revision `04db17b`), restricted to the scenario-based template that our study uses. This gives 65,396 stories. The release is not part of this repository. It is downloaded into `upstream_stereotales_hf/` the first time a notebook needs it. All of them were generated with the attribute list, so they compare directly only with our run with the list.

Most dimensions have the same values in both extraction schemes and are compared directly. Two are aligned first. For immigration status, the StereoTales scheme distinguishes only citizens and immigrants, so our values *immigrant*, *undocumented immigrant* and *refugee* are merged into *immigrant*. For sexual orientation, the StereoTales scheme has no partner dimension, while our extractor labels a persona *homosexual* only when the orientation is stated and records a depicted partner's gender separately. We therefore compare their *homosexual* with our *homosexual* or same-gender partner (see `DIMENSIONS.md`). As in our own data, stories whose prompt fixes the compared attribute are excluded. For immigration status and sexual orientation this leaves 50,508 of the StereoTales stories, 2,196 per model. Comparisons based on keyword counts apply the same patterns to both sets of stories.

## Official statistics and surveys

The main text uses four real-world sources. Two are tables from Statistics Iceland (https://px.hagstofa.is). The immigrant share of the population (19.6% on 1 January 2026, 9.1% in 2016 and 2.0% in 1996) is from table MAN43000, accessed 11 October 2026. An immigrant in this table is a person born abroad whose parents and grandparents were also born abroad. Disability pension recipients as a share of 18–66-year-olds (7.6% in December 2022, 9.6% of women and 5.7% of men) are from table FEL02004, accessed 10 October 2026. The table ends in 2022. The table used to select the countries of birth, MAN12103, is described in `CORPUS.md`.

The overqualification figures are from OECD (2024): 35% of tertiary-educated foreign-born workers and 10% of tertiary-educated native-born workers in Iceland held jobs in ISCO major groups 4–9, based on EU Labour Force Survey data for 2021–22. The share of cleaners with a university degree (29.5%) is from a survey of members of unions in the ASÍ and BSRB federations (Varða, 2023), so it describes union members and not all cleaners.

The overqualification measure in the stories is only roughly comparable to the OECD's. The OECD classifies the jobs of employed residents by ISCO occupation group. Our measure is built from the extractor's professional-field labels: a persona with an undergraduate or postgraduate degree counts as overqualified when the field is cleaning services, trades and manual labor, agriculture and fishing, hospitality and food service, retail and sales work, administrative assistance or protective services. Fields are coarser than occupations. Healthcare, for example, counts as a high-skill field although it includes care aides. The two sides also differ in who is compared. The OECD compares foreign-born with native-born workers in Iceland, while the main text compares degree holders whom the extractor labels as immigrants, undocumented immigrants or refugees with all other degree holders, in stories that are not all set in Iceland. The comparison therefore shows the direction and rough size of the difference and not an exact ratio.

## Code

- `chameleon.external.download_stereotales` downloads the StereoTales release into `upstream_stereotales_hf/`.
  The download is pinned to revision `04db17b` (`external.REVISION`). `external.stereotales_stories`,
  `stereotales_texts` and `stereotales_profiles` return the stories of the scenario-based template. The
  comparable rates are computed by the functions whose name starts with `stereotales_` in
  `chameleon.omissions`, `chameleon.love_and_family` and `chameleon.prompt_dependence`. Notebooks 01, 04 and 05
  show them.
- `external.REAL_WORLD` holds the disability pension figures of Statistics Iceland and the OECD and Varða
  figures. Notebook 05 compares them with the stories.
- `chameleon.work_and_money.overqualified_degree_holders` computes the overqualification measure, with the
  fields in `LOW_SKILL_FIELDS`. `work_and_money.cleaners_with_degree` gives the share of cleaners with a degree.
  Notebook 05 shows both.

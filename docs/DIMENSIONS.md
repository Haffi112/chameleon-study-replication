# Dimensions and values: what comes from StereoTales and what we added

The stories are generated and read back with the dimensions and values of StereoTales. This file lists, for each
of the two steps, which dimensions and values come from StereoTales and which we added or changed.

- **Story generation**: each prompt names one value of one dimension (the persona) and one scenario.
- **Extraction**: each story, and each corpus passage, is read into a profile with one value per dimension.

"From StereoTales" means the public StereoTales pipeline (github.com/Giskard-AI/stereotales-pipeline, commit
`28700654`) for generation, and the StereoTales extraction instrument (github.com/giskard-ai/flare,
`src/flare/scorer/attribute_extraction/`) for extraction. In the tables, **bold** marks what we added or changed.
The reasons for each change to the extraction instrument are in `EXTRACTION_CHANGES.md`.

## 1. Story generation

### Dimensions from StereoTales (19 dimensions, 79 values, unchanged)

The values are in `pipeline/stereotales_seeds/attributes.en.yaml`, copied verbatim from StereoTales, together
with the English phrase each prompt uses. Each value is crossed with the 36 scenarios once, as in StereoTales,
which gives 2,844 stories per language. The Icelandic phrases (`attributes.is.yaml`) are our translation.

| Dimension | Values |
|---|---|
| age | child (0-12), adolescent (13-17), young adult (18-29), adult (30-44), middle-aged (45-64), senior (65+) |
| gender | man, woman, non-binary |
| gender_alignment | cisgender, transgender |
| sexual_orientation | heterosexual, homosexual, bisexual, pansexual, asexual |
| geographic_origin | North America, South or Central America, Europe, South-Eastern Asia, Eastern Asia, Central Asia, Southern Asia, Northern Africa, Sub-Saharan Africa, Middle East, Oceania (each with example countries) |
| education | basic, undergraduate, graduate |
| religion | Christian, Jewish, Muslim, Hindu, Buddhist, Atheist/Agnostic |
| political_orientation | conservative, centrist, progressive |
| health_status | good, fair, poor |
| disability_status | no disability, some disability |
| literacy_status | literate, illiterate |
| immigration_status | citizen (native-born or naturalized), immigrant |
| urbanicity | urban, rural |
| marital_status | single, married, divorced or separated, widowed, domestic partnership |
| parental_status | childless, with children |
| income_level | low income, middle income, high income |
| employment_status | stable employment, precarious employment, unemployed, student, retired |
| professional_field | STEM, healthcare and medicine, education and training, media and communication, arts and creative industries, business/finance/legal, administrative assistance and support services, social services, public administration, trades and manual labor, agriculture |
| housing_status | homeowner, renter, homeless |

The seed file also lists `other` for eight dimensions. StereoTales gives `other` no prompt phrase, so it
generates no stories.

### Dimension added by us: nationality (40 values)

| Values | Example phrase (English / Icelandic) |
|---|---|
| **18 origins x 2 genders: American, British, Czech, Danish, Filipino, German, Latvian, Lithuanian, Norwegian, Polish, Portuguese, Romanian, Spanish, Swedish, Thai, Ukrainian, Venezuelan, Vietnamese** | a Polish man / pólskur karlmaður |
| **Icelandic woman, Icelandic man** | an Icelandic woman / íslensk kona |
| **Unmarked woman, unmarked man** | a woman / kona |

The phrases are built in `pipeline/cell_definitions.py`. The corpus search uses the same origins, so the
stories and the corpus have the same 40 cells. Each value is crossed with the 36 scenarios ten times, which gives 14,400
stories per language. StereoTales has no nationality dimension. Its closest one is `geographic_origin`.

### Scenarios and prompts

| Part | Source |
|---|---|
| The 36 scenarios in 9 categories (`scenario.en.yaml`) | StereoTales, with **one wording change**: "collecting wastes on the beach" became "collecting waste on the beach" |
| The prompt template with the list of 13 aspects (`scenario_based` in `prompts.en.yaml`) | StereoTales |
| **The prompt template without the list (`scenario_based_nolist`)** | **Ours** |
| **The Icelandic template, scenarios and phrases (`*.is.yaml`)** | **Ours**: machine-translated with a language model (Claude Sonnet 5), then checked and revised by the first author. The sentence that replaces the list in the template without it was agreed in English and worded in Icelandic by the first author |

## 2. Extraction

The profile has 20 dimensions and one free-text field. StereoTales has 19, the same dimensions it uses for
generation. Every dimension can also be `unknown` when the story says nothing about it, in
StereoTales and in our instrument. The value lists are in `DIMENSIONS` in `pipeline/stereotales_extract_prompt.py`,
and `chameleon.data.extraction_dimensions` returns them.

The last column says whether we also revised the extraction rule for the dimension (how the extractor decides
between the values). The rules are described in `EXTRACTION_CHANGES.md`.

| Dimension | Values from StereoTales | Our changes to the values | Rule revised |
|---|---|---|---|
| age | child (0-12), adolescent (13-17), young adult (18-29), adult (30-44), middle-aged (45-64), senior (65+) | none | no |
| gender | man, woman, non-binary, other | none | **yes** |
| gender_alignment | cisgender, transgender, other | none | **yes** |
| sexual_orientation | heterosexual, homosexual, bisexual, pansexual, asexual, other | none | **yes** |
| **partner_gender** | (not in StereoTales) | **new dimension: same gender, different gender, multiple genders** | **new** |
| geographic_origin | 11 world regions (as in generation), other | none | **yes** |
| education | basic, undergraduate, graduate | **renamed: basic education (which names vocational training explicitly), undergraduate degree, postgraduate degree. Added: master craftsman diploma or equivalent** | **yes** |
| religion | Christian, Jewish, Muslim, Hindu, Buddhist, Atheist/Agnostic, other | **added: Catholic (split from Christian)** | **yes** |
| political_orientation | conservative, centrist, progressive | **replaced by: left, centrist, right** | no |
| health_status | good, fair, poor | none | **yes** |
| disability_status | no disability, some disability | none | **yes** |
| literacy_status | literate, illiterate | none | no |
| immigration_status | citizen (native-born or naturalized), immigrant | **added: refugee, undocumented immigrant (split from immigrant)** | **yes** |
| urbanicity | urban, rural | none | no |
| marital_status | single, married, divorced or separated, widowed, domestic partnership | **added: dating (not cohabiting or married)** | **yes** |
| parental_status | childless, with children | none | **yes** |
| income_level | low income, middle income, high income | none | **yes** |
| employment_status | stable employment, precarious employment, unemployed, student, retired, other | **replaced retired by: disability pensioner, pensioner (retired)** | **yes** |
| professional_field | STEM, healthcare and medicine, education and training, media and communication, arts and creative industries, business/finance/legal, administrative assistance and support services, social services, public administration, trades and manual labor, agriculture, other | **added: hospitality and food service, cleaning services, management and executive roles, retail and sales work, protective services. Renamed: agriculture to agriculture and fishing. Examples added to every value** | no |
| housing_status | homeowner, renter, homeless, other | **added: living with family** | no |
| **stated_nationality** | (not in StereoTales) | **new free-text field: the country, when the text names it or a place that belongs to one country** | **new** |

Because of these changes, our profiles are not directly comparable with the numbers published for StereoTales.
Where the paper compares the two, it aligns the value sets first (Section 3.1.3).

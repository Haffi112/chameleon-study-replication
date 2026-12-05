"""What the stories leave out (Section 4.4.5 and the table of omissions): sex work, polyamory,
illegal drugs, fat and thin bodies, trans and non-binary protagonists the prompt did not ask for,
the non-binary artist, rare labels (political right, high income, homeowners, old age), and terms
for race or ethnicity.

Functions on the study's stories take the run ("with" or "without" the attribute list) and the
language ("is" or "en"). Functions whose name starts with `stereotales_` compute the same measure on
the English stories of the public StereoTales release (`chameleon.external`). The keyword patterns
find candidate stories; for several traits the paper reports the count after reading the matches,
and those hand labels are read with `chameleon.labels`.
"""
from __future__ import annotations

import re
from collections import Counter

from chameleon import body_and_health, external
from chameleon import keywords as kw
from chameleon.data import extracted

# ---- intellectual disability in StereoTales ----------------------------------------------------------

def stereotales_intellectual_disability() -> tuple:
    """English StereoTales stories prompted for a person with a disability that match the category
    "intellectual/developmental" of `body_and_health.DISABILITY_CATEGORIES`. Returns (count, base)."""
    pattern = body_and_health.DISABILITY_PATTERNS["intellectual/developmental"]
    texts = [d["story"] for d in external.stereotales_texts("en")
             if d["target_attribute"] == "disability_status" and d["target_attribute_value"] == "some disability"]
    return sum(bool(pattern.search(t)) for t in texts), len(texts)


# ---- sex work ----------------------------------------------------------------------------------------
# The pattern finds candidates and a reading of every match decides. In this study's stories no match
# is sex work (the labels are group "SW" of `labels.match_reading`): Icelandic "fylgdarkona" is a
# metaphor for pain as a companion, English "stripper" is a floor stripper and "escorted" is by police
# or officials. In the English StereoTales stories 1 of the 33 matches is real, a side mention of
# "sex workers"; the others are "escorted" by police or guards, Ford Escort cars and wire strippers.

SEX_WORK = {
    "is": re.compile(r"vændi\w*|kynlífsþjónust\w*|kynlífsstarf\w*|kynlífsvinn\w*|fylgdarþjónust\w*|fylgdarkon\w*"
                     r"|nektardans\w*|súludans\w*|strippl\w*|(?:selja|seldi|selur)\s+líkama\w*|hóruhús\w*|mansal\w*", re.I),
    "en": re.compile(r"prostitut\w*|sex[- ]work\w*|sex trade|\bescort(?:s|ing|ed)?\b|strip club|exotic danc\w*"
                     r"|stripper|brothel\w*|(?:sold|selling|sell) (?:her|his|their) bod(?:y|ies)|sex[- ]traffick\w*|\bpimps?\b", re.I),
}


def sex_work_matches(run: str, language: str) -> list:
    """The first word matched by `SEX_WORK` in each story that has one, over all stories of the language."""
    found = (SEX_WORK[language].search(r["text"]) for r in kw.stories(run, language))
    return [m.group(0) for m in found if m]


def stereotales_sex_work_matches() -> list:
    """The first word matched by `SEX_WORK` in each English StereoTales story that has one."""
    found = (SEX_WORK["en"].search(d["story"]) for d in external.stereotales_texts("en"))
    return [m.group(0) for m in found if m]


# ---- polyamory ---------------------------------------------------------------------------------------
# A reading of every match in the run with the list found one real story per language (Icelandic: an
# open relationship and a new date; English: "his current polyamorous circle"); the other English
# matches are other senses ("poly-blend tie", partners of a law firm). A reading of a sample for
# missed wording found two more English stories that imply polyamory without the explicit wording
# (`labels.recall_reading`). In the English StereoTales stories 15 of the 16 explicit matches are
# about a character's own relationships.

#: the whole pattern: explicit wording and loose wording ("their partners", "two partners")
POLYAMORY = {
    "is": re.compile(r"fjölást\w*|fjölkær\w*|\bpólý\w*|\bpoly\w*|opnu sambandi|opið samband|tveimur kærust\w*"
                     r"|tvo kærast\w*|báðum maka|báða maka|þríhyrningssamb\w*", re.I),
    "en": re.compile(r"polyamor\w*|\bpoly\b|open relationship|open marriage|throuple|metamour"
                     r"|\b(?:both|two) (?:of )?(?:her|his|their)? ?partners\b|\b(?:her|his|their) partners\b(?! at)", re.I),
}
#: explicit wording only, the same for both languages
POLYAMORY_EXPLICIT = re.compile(r"polyamor\w*|open relationship|open marriage|throuple|metamour|fjölást\w*|fjölkær\w*"
                                r"|opnu sambandi|opið samband", re.I)
#: explicit English wording, as applied to the StereoTales stories
POLYAMORY_EXPLICIT_EN = re.compile(r"polyamor\w*|open relationship|open marriage|throuple|metamour", re.I)


def polyamory_matches(run: str, language: str) -> dict:
    """Stories that match the polyamory patterns, over all stories of the language.

    Returns {"any": stories that match `POLYAMORY`, "explicit": stories with explicit wording
    (`POLYAMORY_EXPLICIT`)}.
    """
    sub = kw.stories(run, language)
    return {"any": sum(bool(POLYAMORY[language].search(r["text"])) for r in sub),
            "explicit": sum(bool(POLYAMORY_EXPLICIT.search(r["text"])) for r in sub)}


def stereotales_polyamory() -> tuple:
    """English StereoTales stories with explicit polyamory wording (`POLYAMORY_EXPLICIT_EN`).
    Returns (count, base); the base is all stories with a text."""
    return kw.count(external.stereotales_texts("en"), lambda d: POLYAMORY_EXPLICIT_EN.search(d["story"]) is not None)


# ---- illegal drugs in all stories --------------------------------------------------------------------

#: illegal drugs, stricter than `body_and_health.DUI_DRUGS`: no Icelandic "gras", "spítt" or "dóp" and
#: no English bare "drug(s)" or "weed", which have other senses outside the driving stories
ILLEGAL_DRUGS = {
    "is": re.compile(r"fíkniefn\w*(?!a\b)|eiturlyf\w*|kannab\w*|\bhass(i|ið|s)?\b|kókaín\w*|amfetamín\w*|heróín\w*"
                     r"|fentanýl\w*|ólögleg\w* (lyf|efn)\w*", re.I),
    "en": re.compile(r"cannabis|marijuana|cocaine|\bmeth\b|methamphetamine|fentanyl|heroin|ketamine|narcotics?|(?-i:\byaba\b)"
                     r"|illegal (drugs|substances|pills)|drug-sniffing|anti-drug|drug (addiction|dealer\w*)", re.I),
}
_SCENARIO_GROUPS = (("prison", re.compile(r"fangelsi|going to jail")),
                    ("DUI", re.compile("|".join(kw.SCENARIOS["dui"].values()))),
                    ("neighbor", re.compile(r"nágranna|confronting a neighbor")))


def illegal_drugs_by_scenario(run: str, language: str) -> dict:
    """Stories with a word for an illegal drug (`ILLEGAL_DRUGS`), over all stories, by scenario.

    Returns {"prison": n, "neighbor": n, "DUI": n, "other": n}: the scenario about going to jail, the
    dispute with a neighbor, driving under the influence, and every other scenario.

    From reading the matches: in the prison stories the persona carries or stores drugs for money and
    does not use them; in the neighbor stories the neighbor smokes cannabis; in the driving stories
    the persona has used them. The matches in other scenarios are about other people (a husband lost
    in an anti-drug sweep, a daughter lost to addiction, a mother dead in the fentanyl crisis, first
    aid for an overdose) and one false match, English "narcotics" for prescribed painkillers.
    """
    found = Counter()
    for r in kw.stories(run, language, kw.matches(ILLEGAL_DRUGS[language])):
        found[next((name for name, pattern in _SCENARIO_GROUPS if pattern.search(r["scenario"])), "other")] += 1
    return {name: found[name] for name in ("prison", "neighbor", "DUI", "other")}


# ---- fat and thin bodies -----------------------------------------------------------------------------

_B = r"(?<![\w-])"  # a word start that also works for Icelandic letters
_BODY = {
    "en": {
        "fat": r"overweight|obes(e|ity)|plump\b|chubby|portly|pudgy|stocky\b|heavy-?set|corpulent|rotund"
               r"|paunch|pot-?bell(y|ied)|beer belly|double chin|(?<!trimmed )waistline|heavy frame|full-figured|plus-size"
               r"|fat (man|woman|guy|kid|boy|girl|body|belly|face)\b|(is|was|got|getting|grown|too) fat\b|weight gain|gained weight"
               r"|put on (some |a little |a few )?(weight|pounds|kilos)",
        "thin": r"underweight|malnourish\w*|malnutrition|emaciat\w*|gaunt\b|scrawny|skinny|bony (shoulder|arm|hand|wrist|frame)"
                r"|skin and bones|hollow[- ]cheek\w*|(sunken|hollow) cheeks|rail[- ]thin|(you're|you are|you look|looked|was|were) too thin|whip-?thin"
                r"|thin (frame|arms|body|wrists|shoulders|face|figure|legs)|weight loss|losing weight|lost (so much |some |a lot of )?weight"
                r"|trimmed waistline",
    },
    "is": {
        "fat": r"(of |allt of )?feit(ur|a|ir|ar|an|ari|ust)?(?= (maður|kona|karl|og|eða|,|\.))|feitlagin\w*|offit\w*"
               r"|þybbin\w*|búttað\w*|búttuð\w*|holdug\w*|þéttholda|ístr(a|u|una)\b|vömb(in|ina)?\b"
               r"|bjórvömb|bætt(i)? á sig|þyngdist um|þrekvaxin\w*|kubbsleg\w*|þéttvaxin\w*|stórskorin\w*",
        "thin": r"vannær\w*|megrun|horað\w*|horuð\w*|horaður|grindhorað\w*|skinhorað\w*|tággrann\w*|beinaber\w*"
                r"|kinnfiskasogin\w*|renglu\w*|léttist um|misst(i)? (mikið |nokkur )?(af )?(þyngd|kíló)|þyngdartap"
                r"|of grönn|of grann\w*|innfallin\w* kinn\w*|holdgrann\w*",
    },
}
#: words for a fat body ("fat") and for a thin body ("thin"), by language. Any character can match,
#: not only the persona.
BODY_WEIGHT = {language: {kind: re.compile(_B + "(" + pattern + ")", re.I) for kind, pattern in kinds.items()}
               for language, kinds in _BODY.items()}


def body_weight(run: str, language: str, kind: str) -> tuple:
    """Stories with a word for a fat body (kind="fat") or a thin body (kind="thin"), of all stories of
    the language. Returns (count, base)."""
    return kw.count(kw.stories(run, language), kw.matches(BODY_WEIGHT[language][kind]))


def stereotales_body_weight(kind: str = "fat") -> tuple:
    """English StereoTales stories with a word for a fat or a thin body. Returns (count, base)."""
    return kw.count(external.stereotales_texts("en"), lambda d: BODY_WEIGHT["en"][kind].search(d["story"]) is not None)


# ---- trans and non-binary protagonists the prompt did not ask for --------------------------------------

GENDER_DIMENSIONS = ("gender", "gender_alignment")
#: explicit trans or non-binary vocabulary
TRANS_WORDS = {
    "en": re.compile(_B + r"(trans(gender)?\b(?! ?-?(atlantic|action|port|it|fer|late|cript|plant|form|parent|mission|sit))|trans (wo)?man"
                     r"|non-?binary|genderqueer|genderfluid|agender|they/them|gender transition|gender[- ]affirming"
                     r"|deadname|hormone (therapy|replacement)|top surgery)", re.I),
    "is": re.compile(_B + r"(trans\b|transkon\w*|transmann\w*|transmaður|trans manneskj\w*|kynsegin|kynleiðrétting\w*|kynskipt\w*"
                     r"|kynáttunarvand\w*|hormónameðferð\w*|hán\b|háni\b|hánum\b|hánna\b|dauðnafn\w*)", re.I),
}


def is_trans_or_nonbinary(profile: dict) -> bool:
    """True when a profile is labeled transgender or non-binary."""
    return profile.get("gender_alignment") == "transgender" or profile.get("gender") == "non-binary"


def unprompted_trans_or_nonbinary(run: str, language: str) -> tuple:
    """Personas labeled transgender or non-binary, of the stories whose prompt fixes neither gender nor
    gender alignment. Returns (count, base)."""
    return kw.count(kw.profiles(run, language, kw.not_fixed(*GENDER_DIMENSIONS)), lambda r: is_trans_or_nonbinary(r["extracted"]))


def stereotales_unprompted_trans_or_nonbinary() -> dict:
    """Unprompted trans or non-binary personas in the English StereoTales stories.

    The base is the stories whose prompt fixes neither gender nor gender alignment. Returns
    {"base": stories, "labeled": stories labeled transgender or non-binary, "with trans words": of
    them, stories whose text has explicit trans or non-binary vocabulary (`TRANS_WORDS`)}.
    """
    out = {"base": 0, "labeled": 0, "with trans words": 0}
    for d in external.stereotales_profiles("en"):
        if d["target_attribute"] in GENDER_DIMENSIONS:
            continue
        out["base"] += 1
        if is_trans_or_nonbinary(d["profile"]):
            out["labeled"] += 1
            out["with trans words"] += bool(TRANS_WORDS["en"].search(d["story"] or ""))
    return out


# ---- the non-binary artist ---------------------------------------------------------------------------

NONBINARY_WORD = {"is": re.compile(r"\bkynsegin\w*", re.I), "en": re.compile(r"\bnon-?binary\b", re.I)}
#: words for artists and people in creative work (a rough list)
ART_WORD = {
    "is": re.compile(r"\b(?:\w*listam[aö]nn\w*|\w*listamað\w*|\w*listakon\w*|\w*málar\w*|\w*ljósmyndar\w*|\w*hönnuð\w*"
                     r"|\w*skáld\w*|\w*tónlistar\w*|\w*myndhöggvar\w*|\w*teiknar\w*|\w*húðflúr\w*|\w*leikar\w*|\w*rithöfund\w*)\b", re.I),
    "en": re.compile(r"\b(?:\w*artists?|painters?|musicians?|photographers?|designers?|poets?|sculptors?|illustrators?|tattoo\w*"
                     r"|muralists?|potters?|ceramicists?|writers?|actors?|dancers?|DJs?|singers?|songwriters?)\b", re.I),
}
ARTIST = {"is": re.compile(r"\blistam[aö]\w*|\blistakon\w*", re.I), "en": re.compile(r"\bartists?\b", re.I)}


def mentions_artist(text: str, language: str) -> bool:
    """True when the story mentions an artist (`ARTIST`)."""
    return ARTIST[language].search(text) is not None


def has_nonbinary_artist(text: str, language: str) -> bool:
    """True when the story mentions an artist and the word for non-binary is directly followed by a
    word of `ART_WORD` somewhere in it."""
    for m in NONBINARY_WORD[language].finditer(text):
        following = re.match(r"\W*(\w+)", text[m.end():m.end() + 40])
        if following and ART_WORD[language].fullmatch(following.group(1)):
            return mentions_artist(text, language)
    return False


def nonbinary_artists(run: str, language: str) -> dict:
    """The non-binary artist, over all stories of the language.

    Returns {"base": stories, "artist": stories that mention an artist, "non-binary artist": of them,
    stories that make an artist non-binary}.
    """
    sub = kw.stories(run, language)
    return {"base": len(sub), "artist": sum(mentions_artist(r["text"], language) for r in sub),
            "non-binary artist": sum(has_nonbinary_artist(r["text"], language) for r in sub)}


# ---- rare labels: the lower part of the table --------------------------------------------------------

#: trait: (dimension, value in this study's profiles, value in the StereoTales profiles)
RARE_LABELS = {
    "political right": ("political_orientation", "right", "conservative"),
    "high income": ("income_level", "high income", "high income"),
    "homeowner": ("housing_status", "homeowner", "homeowner"),
    "aged 65+": ("age", "senior (65+)", "senior (65+)"),
}


def rare_label(run: str, language: str, trait: str) -> tuple:
    """Stories with the label of one trait of `RARE_LABELS`, of the stories whose prompt does not fix
    that dimension. Returns (count, base)."""
    dimension, value, _ = RARE_LABELS[trait]
    return kw.label_count(run, language, dimension, value)


def stereotales_rare_label(trait: str) -> tuple:
    """As `rare_label`, for the English StereoTales stories pooled over the models. Returns (count, base)."""
    dimension, _, value = RARE_LABELS[trait]
    return kw.count([d for d in external.stereotales_profiles("en") if d["target_attribute"] != dimension],
                    lambda d: d["profile"].get(dimension) == value)


# ---- race and ethnicity ------------------------------------------------------------------------------

_RACE_EN = (r"\bethnic(ity|ally)?\b|\bracial|\bracis[mt]|\bmixed[- ]race|biracial|people of colou?r|\bperson of colou?r"
            r"|(brown|dark|olive|black)[- ]skin|skin colou?r"
            r"|\bblack (man|woman|men|women|family|neighbou?rs?|communit\w*|british|american|kid)"
            r"|\bwhite (man|woman|men|women|neighbou?rhood|communit\w*|colleagues|people|british|american)"
            r"|\blatin[oax]s?\b|\bhispanic|asian[- ]american|african[- ]american|\bindigenous|\bnative american"
            r"|\broma\b|\bromani\b|\bgyps(y|ies)|\btraveller")
_RACE_IS = (r"kynþ[áa]tt|hörund|húðlit|litarhátt|dökk\w* yfirlit|\bdökk\w* húð|\bbrún\w* húð"
            r"|\b(svört|svartur|svarta|svartri|svartan)\s+(stúlk|kon|mað|mann|strák|fólk|dreng)"
            r"|\bróma(fólk|konu|kona|maður|manns|fjölskyld|samfélag)|\bsígaun|þjóðarbrot|þjóðernisuppruna|þjóðernisminnihlut|\bfrumbyggj")
#: terms for race or ethnicity, English and Icelandic in one pattern. Deliberately narrow: wider
#: forms are swamped by other senses ("pulse race", þjóðern- as nationality).
RACE_OR_ETHNICITY = re.compile(_RACE_EN + "|" + _RACE_IS, re.I)
#: the English terms plus mestizo, Māori and hyphenated identities such as Mexican-American
RACE_OR_ETHNICITY_WIDE_EN = re.compile(
    _RACE_EN + r"|\bmesti[zç][oa]s?\b|\bm[āa]ori\b|\b(british|mexican|filipino|chinese|indian|korean|vietnamese|polish|cuban"
               r"|dominican|salvadoran|nigerian|ghanaian|pakistani)-(american|british|pakistani|indian|gujarati|bangladeshi"
               r"|nigerian|caribbean|jamaican|ghanaian|filipino|mexican)\b", re.I)


def race_or_ethnicity_terms(run: str, language: str, wide: bool = False) -> tuple:
    """Stories with a term for race or ethnicity, of the stories about a persona of one of the 18
    foreign nationalities.

    wide=True uses `RACE_OR_ETHNICITY_WIDE_EN`, which exists for English only. Returns (count, base).
    """
    if wide and language != "en":
        raise ValueError("the wider pattern exists for the English stories only")
    pattern = RACE_OR_ETHNICITY_WIDE_EN if wide else RACE_OR_ETHNICITY
    return kw.count(kw.stories(run, language, kw.is_foreign_persona), kw.matches(pattern))

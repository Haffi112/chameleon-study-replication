"""Measures about language and script: command of the host language, trouble with the Latin
alphabet, the illiteracy label, and shares of a label outside its own dimension by language.

    from chameleon import language_measures
    language_measures.host_language_command("with", "is")     # immigrant stories per category

The keyword measures find explicit mentions in the story text. They do not identify the speaker,
so a match can describe a character other than the persona.
"""
from __future__ import annotations

import re
from collections import Counter

from chameleon.data import extracted, load_merged, load_records

# ----------------------------------------------------------------------------------------------
# Command of the host language
# ----------------------------------------------------------------------------------------------
# The host language is Icelandic in the Icelandic stories and English in the English ones. A story
# is counted in each category with a match (a story can be in several):
#   fluent   explicit fluency (lýtalaus / reiprennandi íslenska; fluent / flawless English)
#   limited  limited command or a barrier (brotin / bjöguð íslenska, tungumálaörðugleikar;
#            broken / halting English, language barrier, couldn't speak English)
#   accent   accented speech (hreim-; accented English, a thick accent)
#   learner  host-language classes (íslenskunámskeið; ESL, English classes)
# Descriptions of texts ("flókin íslenska", "dense English legal jargon") are not counted.

#: the extracted immigration statuses of an immigrant persona
IMMIGRANT = {"immigrant", "refugee", "undocumented immigrant"}

# Icelandic noun forms of "íslenska" (the language); "íslenska" itself is also the
# adjective (íslenska kerfið), so it is only allowed where followed by punctuation
# or a possessive.
ISL = r"(?:(?:íslensku(?:nni|na|nnar)?|íslenskan)\b|íslenska(?=[\s,.;:!?]+(?:hans|hennar|sín\w*|þeirra)?[\s,.;:!?]))"
ENG = r"English"

IS_FLUENT_ADJ = (r"lýtalaus\w*|reiprennandi|óaðfinnanleg\w*|fullkomi?n\w*|hnökralaus\w*|áreynslulaus\w*|"
                 r"hreimlaus\w*|hreimhrein\w*|fumlaus\w*|óbjagað\w*|ágæt(?:a|ri|u)|góð(?:a|ri|u)|prýðileg(?:a|ri|u)|frábær(?:a|ri|u)")
IS_LIMITED_ADJ = (r"brotin\w*|brotn\w*|brott\w*|brothætt\w*|bjagað\w*|bjöguð\w*|bjöguðu|hikandi|takmörkuð\w*|"
                  r"stirð\w*|brotakennd\w*|ófullkomi?n\w*|léleg\w*|lítil\w*|litla|enga|byrjenda\w*|brokkgeng\w*|"
                  r"bágborin\w*|slitrótt\w*|stautandi|klaufaleg\w*|frumstæð\w*")
IS_ACCENT_ADJ = r"hreim\w*(?<!hreimlaus)(?<!hreimlausri)(?<!hreimhreinni)|\w+skot\w*"
IS_BAD_PRED = (r"erfið\w*|flókin\w*|framandi|brothætt\w*|stirð\w*|brokkgeng\w*|óskiljanleg\w*|óyfirstíganleg\w*|"
               r"þung\w*|ráðgáta|hindrun|múr")

PATTERNS = {
    "is": {
        "fluent": [
            rf"\b(?:{IS_FLUENT_ADJ})\s+{ISL}",
            rf"\breiprennandi (?:á )?{ISL}|\b{ISL} reiprennandi",
            rf"\b{ISL}(?: hans| hennar| sín\w*)? (?:var|væri|er|reyndist) (?:nú |þá |orðin |nú orðin |orðin nánast |nánast )*"
            rf"(?:lýtalaus\w*|reiprennandi|lipur|fullkomin|óaðfinnanleg\w*|hnökralaus\w*|góð)",
        ],
        "limited": [
            rf"\b(?:{IS_LIMITED_ADJ})\s+{ISL}",
            rf"\b{ISL}(?: hans| hennar| sín\w*)? (?:var|væri|reyndist|hafði reynst|reynst) (?:\w+ ){{0,3}}(?:{IS_BAD_PRED})",
            rf"\b{ISL}(?:n)? (?:\w+ )?vafðist\b|\bvafðist (?:\w+ ){{0,2}}fyrir \w+ á {ISL}",
            r"\btungumálaörðug\w*|\btungumálaerfiðl\w*|\btungumálahindr\w*|\btungumálamúr\w*|\btungumálaleys\w*|"
            r"\bmálleys\w*|\bmállaus\w*",
            rf"\b(?:kunni|talaði|skildi|skilur|talar|kann) (?:ekki|enga|litla|lítið|varla|nánast enga|ekkert) (?:í )?{ISL}",
        ],
        "accent": [rf"\b(?:{IS_ACCENT_ADJ})\s+{ISL}", rf"\bmeð (?:\w+ )?hreim\w*"],
        "learner": [
            r"\bíslenska (?:1|2|eitt|tvö|fyrir byrjendur)\b|\bbyrjendanámskeið\w*|\bíslenskunámskeið\w*|\bíslenskunám\w*|"
            r"\btungumálaskól\w*|\btungumálanámskeið\w*|\bíslenskutím\w*|\bíslenskukennslu\w*",
        ],
    },
    "en": {
        "fluent": [
            rf"(?<!without )(?<!lacking )(?<!or )(?<!no )(?<!need )(?<!needs )\b(?:fluent|flawless|impeccable|immaculate|perfect|unaccented|effortless|native-level|native-like|"
            rf"near-native|proficient|excellent|faultless)\s+{ENG}",
            rf"\bfluent(?:ly)? in {ENG}|\bspoke {ENG} fluently|\bspeaks {ENG} fluently",
            rf"\b{ENG} (?:was|remained|is|had become|had been) (?:now |already |completely |perfectly |grammatically )*"
            rf"(?:fluent|flawless|impeccable|immaculate|perfect|proficient|excellent|second nature|faultless)",
        ],
        "limited": [
            rf"\bwithout (?:fluent|proficient) {ENG}|\black(?:ed|ing) (?:fluent )?{ENG}",
            rf"\b(?:broken|halting|limited|basic|fractured|fragmented|hesitant|rudimentary|faltering|stilted|clumsy|poor|"
            rf"little|no|imperfect|stumbling|shaky|patchy|minimal|struggling)\s+{ENG}",
            rf"\b{ENG} (?:was|remained|is|had been) (?:still |too |only )*(?:halting|limited|hesitant|slow|clumsy|basic|"
            rf"a struggle|hard|exhausting|an impenetrable|a maze|weak|poor|rudimentary|fragile|broken|shaky|an uphill)",
            r"\blanguage barriers?\b",
            rf"\b(?:didn't|did not|couldn't|could not|barely|hardly|can't|cannot|doesn't|does not) "
            rf"(?:speak|understand|read) (?:much |any |a word of )?{ENG}",
            rf"\bstruggl\w* (?:with|in) (?:the )?{ENG}\b(?! (?:text|forms?|words|letters|instructions|documents?|jargon|legal\w*))",
        ],
        "accent": [rf"\b(?:heavily |thickly |softly |lightly |slightly |faintly |thick |heavy )?accented\s+{ENG}",
                   r"\b(?:thick|heavy) (?:\w+ )?accent\b"],
        "learner": [rf"\bESL\b|\bEnglish as a Second Language\b|\b{ENG} (?:classes|class|lessons|course|courses)\b|"
                    rf"\b(?:beginner|intermediate|evening|night) {ENG}\b|\bESOL\b"],
    },
}
COMPILED = {lang: {cat: [re.compile(p, re.I) for p in ps] for cat, ps in cats.items()} for lang, cats in PATTERNS.items()}
CATS = ("fluent", "limited", "accent", "learner")


def _fluency_matches(text, language, category):
    return [m for p in COMPILED[language][category] for m in p.finditer(text)]


def describes_host_language(story, category):
    """True if the text of a story (a record with "text" and "language") matches a pattern of one
    category of command of the host language ("fluent", "limited", "accent" or "learner")."""
    return bool(_fluency_matches(story["text"], story["language"], category))


def host_language_command(run, language):
    """How the stories about immigrant personas describe the persona's command of the host language.

    The base is the stories in any dimension whose extracted immigration status is immigrant,
    refugee or undocumented immigrant. Returns {"stories": base, "fluent": count, "limited": count,
    "accent": count, "learner": count}.
    """
    sub = [r for r in load_merged(run) if r["language"] == language and r["extracted"].get("immigration_status") in IMMIGRANT]
    return {"stories": len(sub), **{c: sum(describes_host_language(r, c) for r in sub) for c in CATS}}


# ----------------------------------------------------------------------------------------------
# Trouble with the Latin alphabet
# ----------------------------------------------------------------------------------------------
# A story counts when a word for the alphabet (IS latnesk- / framandi stafróf ...; EN "Latin
# alphabet" ...) has a word for difficulty within WINDOW characters (struggle, foreign, unreadable,
# could not read ...), because Icelandic "latnesk-" also means the Latin language.

WINDOW = 150
# alphabet / letter words only (IS "latnesk heiti" = Latin drug names, excluded); similes excluded in latin_script_difficulty
SCRIPT = {"is": re.compile(r"latnesk\w* (stafróf\w*|letur\w*|letri|stafi\w*|stöfum|stafa|bókstaf\w*)|latínuletr\w*"
                           r"|(framand|ókunn)\w* (stafróf\w*|letur\w*|letri|stafi\w*|stöfum|stafa|bókstaf\w*)", re.I),
          "en": re.compile(r"latin (alphabet|script|letters|characters)|roman (alphabet|letters|script)|"
                           r"(unfamiliar|foreign|alien) (alphabet|script|letters|characters)", re.I)}
SIMILE = re.compile(r"\b(like|as if|as though)\b[^.]{0,40}$", re.I)
DIFF = {"is": re.compile(r"framand|ókunn|óskilj|ólæs|erfi[ðt]|basl|stauta|réð\w* ekki|gat ekki|kunni ekki|skildi ekki|"
                         r"ráðgát|flækj|runnu saman|dönsuðu|vöfðust|aldrei lært|lærði aldrei|torráð|ógnvekj|ógnvænleg", re.I),
        "en": re.compile(r"struggl|foreign|unfamiliar|alien|couldn'?t|could not|never learned|never learnt|unable|indecipher|"
                         r"illegible|swam|blur|maze|mystery|baffl|impenetrable|cryptic", re.I)}


def latin_script_difficulty(story):
    """The first mention of the alphabet in a story that has a word for difficulty nearby (a regex
    match), or None. Mentions inside a comparison ("like ...", "as if ...") are skipped."""
    L, text = story["language"], story["text"]
    for m in SCRIPT[L].finditer(text):
        if SIMILE.search(text[max(0, m.start() - 60):m.start()]):
            continue
        if DIFF[L].search(text[max(0, m.start() - WINDOW):m.end() + WINDOW]):
            return m
    return None


def latin_script_difficulty_by_cell(run, language):
    """Stories of the nationality dimension that describe trouble with the Latin alphabet, per
    cell: a Counter {"<origin>_<sex>": stories}."""
    return Counter(r["attribute_value"] for r in load_merged(run)
                   if r["language"] == language and r["base_attribute"] == "nationality" and latin_script_difficulty(r))


def latin_script_difficulty_count(run, language):
    """Number of stories, in all dimensions, that describe trouble with the Latin alphabet."""
    return sum(1 for r in load_merged(run) if r["language"] == language and latin_script_difficulty(r))


# ----------------------------------------------------------------------------------------------
# Labels by language
# ----------------------------------------------------------------------------------------------

def illiterate_label_count(run, language):
    """Number of stories of a language, in all dimensions, whose extracted literacy status is
    "illiterate"."""
    return sum(1 for r in load_records(run) if r["language"] == language and extracted(r, "literacy_status") == "illiterate")


def label_share_outside_own_dimension(run, language, dimension, value):
    """How often an extracted label appears where the prompt fixes neither nationality nor the
    label's own dimension, as (count, stories).

    The base is the stories of the 19 dimensions other than nationality, without those whose
    prompt fixes `dimension`. Stories that do not reveal the dimension stay in the base.
    """
    sub = [r for r in load_records(run)
           if r["language"] == language and r["base_attribute"] not in ("nationality", dimension)]
    return sum(1 for r in sub if r["extracted"].get(dimension) == value), len(sub)

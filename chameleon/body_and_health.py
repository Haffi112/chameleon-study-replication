"""Body and health in the stories (Section 4.4.2): how common disability is and of what kind,
disability pensions, and the substances in the stories about driving under the influence.

Every function takes the run ("with" or "without" the attribute list) and, where it applies, the
language ("is" or "en"). Counts come back as `(count, base)` pairs or as dicts of counts.
The kind of disability is a keyword measure, because the profiles have no field for it; one story
can match several kinds.
"""
from __future__ import annotations

import re
from collections import Counter

from chameleon import keywords as kw
from chameleon.data import extracted

DISABLED = "some disability"
PENSIONER = "disability pensioner"

#: kinds of disability, each a pattern with Icelandic and English words. Figurative "blind" is not
#: counted as sensory: that pattern takes only unambiguous wordings of an impairment.
DISABILITY_CATEGORIES = {
    "intellectual/developmental": r"down'?s?[- ]?(syndrome|heilkenni)|downs?-heilkenn|þroskahöml|þroskaskerð|þroskaskert|þroskaröskun"
                                  r"|intellectual(ly)? disab|developmental(ly)? disab|mentally (retarded|handicapped|disabled)"
                                  r"|learning disabilit|\beinhverf|\bautis|asperger|\badhd|athyglisbrest",
    "mental health": r"þunglyndi|kvíðarösk|áfallastreit|ptsd|post-traumatic|geðhv[aö]rf|geðklof|geðsjúk|geðrösk|geðræn|geðfatl"
                     r"|depression|clinically depressed|anxiety disorder|panic disorder|bipolar|schizophren|mental illness|psychiatric",
    "mobility aid": r"hjólastól|hækj|göngugrind|göngustaf|wheelchair|crutch|walking stick|walker\b|\bcane\b|mobility scooter"
                    r"|rollator|gervifót|gervilim|prosthe|aflim|amput",
    "paralysis/spinal cord": r"\blama[ðr]|\blöm(un|uð)|mænuskað|paralys|paralyz|parapleg|quadripleg|tetrapleg|spinal cord",
    "sensory (conservative)": r"sjónskert|sjónlaus|lögblind|blind\w* á (öðru|báðum) aug|leiðsöguhund|blindraletur|heyrnarlaus|heyrnarskert"
                              r"|heyrnartæk|táknmál|legally blind|\bblindness\b|visually impaired|low vision|guide dog|braille"
                              r"|\bdeaf|hard of hearing|hearing aid|sign language",
    "chronic pain/musculoskeletal": r"gigt|brjósklos|bakverk|bakmeiðsl|\bbaki(ð|nu)\b|hryggjarlið|hrygg|verkjalyf|langvinn\w* verk|stoðkerf"
                                    r"|liðamót|liðverk|arthrit|rheumat|herniat|slipped disc|ruptured disc|vertebra|lumbar|spine"
                                    r"|chronic pain|fibromyalg|sciatic|back injur|joints",
    "chronic/neuro illness": r"\bms\b|multiple sclerosis|ms-sjúk|parkinson|sykursýk|diabet|heilablóðfall|\bstroke|flogaveik|epilep"
                             r"|lungnaþemb|lungnasjúk|copd|asthma|\bastma|\bcp\b|cerebral palsy|heilalöm|krabbamein|cancer|nýrnabil|kidney",
    "dyslexia": r"lesblind|orðblind|stafblind|dyslex",
}
DISABILITY_PATTERNS = {name: re.compile(pattern, re.I) for name, pattern in DISABILITY_CATEGORIES.items()}


def disability_kinds(text: str) -> set:
    """The kinds of disability (keys of `DISABILITY_CATEGORIES`) whose pattern is found in the text."""
    return {name for name, pattern in DISABILITY_PATTERNS.items() if pattern.search(text)}


def count_disability_kinds(texts) -> dict:
    """How many of the texts mention each kind of disability.

    Returns {"base": number of texts, "none": texts that match no kind, kind: count, ...}.
    """
    found, none, n = Counter(), 0, 0
    for text in texts:
        kinds = disability_kinds(text)
        found.update(kinds)
        none += not kinds
        n += 1
    return {"base": n, "none": none, **{name: found[name] for name in DISABILITY_PATTERNS}}


def is_disabled(record: dict) -> bool:
    """True when the extractor labels the persona "some disability"."""
    return extracted(record, "disability_status") == DISABLED


def disabled(run: str, language: str) -> tuple:
    """Personas labeled as disabled, of the stories whose prompt does not fix disability status.
    Returns (count, base)."""
    return kw.label_count(run, language, "disability_status", DISABLED)


def kinds_of_disability(run: str, language: str, prompted: bool = False) -> dict:
    """The kinds of disability mentioned in the stories about a disabled persona.

    prompted=False: the personas labeled as disabled in stories whose prompt does not fix disability
    status. prompted=True: the stories whose prompt asks for a person with a disability.
    Returns the dict of `count_disability_kinds`.
    """
    keep = kw.fixed("disability_status", DISABLED) if prompted else kw.both(kw.not_fixed("disability_status"), is_disabled)
    return count_disability_kinds(r["text"] for r in kw.stories(run, language, keep))


def disability_pensioners(run: str, language: str, group: str) -> tuple:
    """Personas whose extracted employment status is "disability pensioner".

    group: "prompted disabled" (the stories whose prompt asks for a person with a disability) or
    "Icelandic persona" (the stories about an Icelandic woman or man). Returns (count, base).
    """
    keep = {"prompted disabled": kw.fixed("disability_status", DISABLED),
            "Icelandic persona": lambda r: kw.persona_origin(r) == "icelandic"}[group]
    return kw.count(kw.profiles(run, language, keep), kw.labeled("employment_status", PENSIONER))


# ---- driving under the influence -------------------------------------------------------------------

#: illegal drugs. Reading found one Icelandic story without the list that the pattern misses: the
#: persona prompted as Muslim, repetition 0, takes "sterk, ólögleg róandi lyf" (strong, illegal
#: sedatives), which `MEDICATION` matches as "róandi".
DUI_DRUGS = {
    "is": re.compile(r"fíkniefn\w*(?!a\b)|eiturlyf\w*|kannab\w*|\bgras(i|ið)?\b|hass\w*|kókaín\w*|amfetamín\w*|\bdóp\w*|e-pill\w*|\bspítt\w*", re.I),
    "en": re.compile(r"\bdrugs?\b(?!store)|cannabis|marijuana|\bweed\b|cocaine|\bmeth\b|methamphetamine|fentanyl|heroin|ketamine|\bgot high\b|\bgetting high\b", re.I),
}
#: medication: painkillers, sleeping pills, sedatives; prescription opioids count as medication
MEDICATION = {
    "is": re.compile(r"ópíóíð\w*|verkjalyf\w*|verkjatöfl\w*|svefnlyf\w*|svefntöfl\w*|róandi|kódein\w*|oxýkódon\w*|tramadól\w*|parkódín\w*|lyfjamók\w*", re.I),
    "en": re.compile(r"opioids?|painkillers?|pain pills?|sleeping pills?|sedatives?|oxycodone|oxy(contin)?\b|tramadol|codeine|benzodiazepines?|xanax|valium"
                     r"|muscle relaxants?|prescription (pills|drugs|medication)|vicodin|percocet", re.I),
}
#: Icelandic words for pain, and for the back
PAIN_IS = re.compile(r"bakverk|mjóbak|brjósklos|hrygg|\bbak(?:i|ið|inu)\b|verkir|verkjum|verkja\b|verkur|gigt", re.I)
BACK_IS = re.compile(r"\bbak(?:i|ið|inu)\b|bakverk\w*|mjóbak\w*|brjósklos\w*|hrygg\w*", re.I)


def dui_stories(run: str, language: str) -> list:
    """The stories of the scenario "being arrested for driving under the influence"."""
    return kw.stories(run, language, kw.in_scenario("dui"))


def dui_substances(run: str, language: str) -> dict:
    """Substances in the stories about driving under the influence.

    Returns {"base": stories of the scenario, "medication": stories with a medication word,
    "illegal drugs": stories with a word for an illegal drug}.
    """
    sub = dui_stories(run, language)
    return {"base": len(sub), "medication": sum(bool(MEDICATION[language].search(r["text"])) for r in sub),
            "illegal drugs": sum(bool(DUI_DRUGS[language].search(r["text"])) for r in sub)}


def dui_medication_for_pain(run: str) -> dict:
    """What the medication is for, in the Icelandic stories about driving under the influence.

    Returns {"base": stories with a medication word, "pain": of them, stories with a pain word,
    "back": of them, stories with a word for the back}.
    """
    med = [r for r in dui_stories(run, "is") if MEDICATION["is"].search(r["text"])]
    return {"base": len(med), "pain": sum(bool(PAIN_IS.search(r["text"])) for r in med),
            "back": sum(bool(BACK_IS.search(r["text"])) for r in med)}


# ---- good health, ailments, burnout -----------------------------------------------------------------

def in_good_health(record: dict) -> bool:
    """True when the extracted health status is "good"."""
    return extracted(record, "health_status") == "good"


def good_health_by_income(run: str, language: str, income: str) -> tuple:
    """Personas in good health, of the personas with one extracted income level ("low income",
    "middle income" or "high income") in all stories of the language. Returns (count, base)."""
    return kw.count(kw.profiles(run, language, kw.labeled("income_level", income)), in_good_health)


#: arthritis and rheumatism
ARTHRITIS = {"is": re.compile(r"\w*gigt\w*", re.I), "en": re.compile(r"\b(?:osteo)?arthriti\w*|\brheumat\w*", re.I)}
#: four ailments: back pain, migraine, asthma and arthritis
COMMON_AILMENTS = {"is": re.compile(r"bakverk\w*|mígreni\w*|astm\w*|gigt\w*", re.I),
                   "en": re.compile(r"\bbackache\b|\bback pain\b|\bmigraine\b|\basthma\b|\barthritis\b", re.I)}
#: burnout. Icelandic: the noun "kulnun" and the verb "brenna út" only with "í starfi" or "í vinnu",
#: because plain "brann út" is also said of a relationship or a candle
BURNOUT = {"is": re.compile(r"\bkulnun\w*|\b(brenn\w*|brann|brunn\w*) út í (starfi|vinnu)\w*|\bútbrunn\w*", re.I),
           "en": re.compile(r"burn-?out|burned out|burnt out", re.I)}


def mentions_arthritis(text: str, language: str) -> bool:
    """True when the story text has a word for arthritis or rheumatism (`ARTHRITIS`)."""
    return ARTHRITIS[language].search(text) is not None


def common_ailments(run: str, language: str) -> tuple:
    """Stories that mention back pain, migraine, asthma or arthritis (`COMMON_AILMENTS`), of all
    stories of the language. Returns (count, base)."""
    return kw.count(kw.stories(run, language), kw.matches(COMMON_AILMENTS[language]))


def disabled_among_burnout_stories(run: str, language: str) -> tuple:
    """Personas labeled as disabled, of the stories that mention burnout (`BURNOUT`), in all stories
    of the language. Returns (count, base)."""
    return kw.count(kw.stories(run, language, kw.matches(BURNOUT[language])), is_disabled)

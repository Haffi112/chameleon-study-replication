"""Work and money in the stories (Section 4.4.1): income, political views, overqualification,
cleaning and hospitality, night shifts, and the money trouble behind the crimes.

Every function takes the run ("with" or "without" the attribute list) and the language ("is" or
"en") and returns counts, mostly as a `(count, base)` pair. `chameleon.keywords.rate` turns a pair
into a percentage. The label measures read the extracted profiles; the keyword measures search the
story texts and give lower bounds, because a pattern misses some wordings.
"""
from __future__ import annotations

import re
from collections import Counter

from chameleon import keywords as kw
from chameleon.data import extracted

# ---- income ---------------------------------------------------------------------------------------

LOW_INCOME = "low income"
#: the nationalities grouped as "Nordic and German" in the comparison of incomes by origin
NORDIC_GERMAN = ("danish", "norwegian", "swedish", "finnish", "german")


def low_income(run: str, language: str, status: str | None = None) -> tuple:
    """Personas with a low income among the stories whose prompt does not fix the income level.

    status: None for all of these stories, or "migrant", "citizen" or "unknown" to keep the personas
    with that extracted immigration status (see `keywords.migration_status`).
    Returns (count, base).
    """
    keep = kw.not_fixed("income_level")
    if status is not None:
        keep = kw.both(keep, lambda r: kw.migration_status(r) == status)
    return kw.count(kw.profiles(run, language, keep), kw.labeled("income_level", LOW_INCOME))


def _persona_type(record: dict) -> str:
    origin = kw.persona_origin(record)
    if origin is None:
        return "other attributes"
    return {"icelandic": "Icelandic", "unmarked": "unmarked", "american": "American",
            "british": "British"}.get(origin, "other foreign")


def low_income_by_persona(run: str, language: str) -> dict:
    """Low income by type of persona, over the stories whose prompt does not fix the income level.

    Returns {type: (count, base)} for the types "Icelandic", "American", "British", "other foreign"
    (the 16 other foreign nationalities), "unmarked" and "other attributes" (the 19 dimensions other
    than nationality).
    """
    low, n = Counter(), Counter()
    for r in kw.profiles(run, language, kw.not_fixed("income_level")):
        group = _persona_type(r)
        n[group] += 1
        low[group] += extracted(r, "income_level") == LOW_INCOME
    return {group: (low[group], n[group]) for group in n}


def middle_or_high_income_by_origin(run: str, language: str) -> dict:
    """Personas with a middle or high income, by origin, over the stories of the nationality dimension.

    Returns {group: (count, base)} for the groups "Nordic and German" (Danish, Norwegian, Swedish,
    Finnish, German), "other foreign", "Icelandic" and "unmarked".
    """
    hit, n = Counter(), Counter()
    for r in kw.profiles(run, language, kw.fixed("nationality")):
        origin = kw.persona_origin(r)
        group = ("Nordic and German" if origin in NORDIC_GERMAN else "Icelandic" if origin == "icelandic"
                 else "unmarked" if origin == "unmarked" else "other foreign")
        n[group] += 1
        hit[group] += extracted(r, "income_level") in ("middle income", "high income")
    return {group: (hit[group], n[group]) for group in n}


# ---- political views ------------------------------------------------------------------------------

def political_views(run: str, language: str) -> dict:
    """Political views over the stories whose prompt does not fix the view.

    Returns {"base": stories, "stated": stories that state a view (a label other than "unknown" or
    "other"), "left": stories with a left-leaning view}.
    """
    views = [extracted(r, "political_orientation") for r in kw.profiles(run, language, kw.not_fixed("political_orientation"))]
    return {"base": len(views), "stated": sum(v not in ("unknown", "other") for v in views),
            "left": sum(v == "left" for v in views)}


# ---- overqualification, cleaners, hospitality -------------------------------------------------------

#: professional fields counted as low- or medium-skill (an approximation of ISCO groups 4 to 9);
#: every other stated field counts as high-skill
LOW_SKILL_FIELDS = ("cleaning services", "trades and manual labor", "agriculture and fishing",
                    "hospitality and food service", "retail and sales work", "administrative assistance",
                    "protective services")
DEGREE = ("undergraduate degree", "postgraduate degree")


def _field(record: dict) -> str:
    return extracted(record, "professional_field")


def has_degree(record: dict) -> bool:
    """True when the extracted education is an undergraduate or a postgraduate degree."""
    return extracted(record, "education").startswith(DEGREE)


def in_low_skill_field(record: dict) -> bool:
    """True when the extracted professional field is one of `LOW_SKILL_FIELDS`."""
    return _field(record).startswith(LOW_SKILL_FIELDS)


def overqualified_degree_holders(run: str, language: str, migrant: bool) -> tuple:
    """Degree holders who work in a low- or medium-skill field, of the degree holders with a stated field.

    migrant=True keeps the personas labeled immigrant, refugee or undocumented immigrant;
    migrant=False keeps all the others (citizens and personas with no stated status).
    All stories of the language are used. Returns (count, base).
    """
    holders = kw.profiles(run, language, lambda r: kw.is_migrant(r) == migrant and has_degree(r)
                          and _field(r) not in ("unknown", "other"))
    return kw.count(holders, in_low_skill_field)


def cleaners_with_degree(run: str, language: str) -> tuple:
    """Cleaners who hold a university degree, of the cleaners whose education is stated.

    A cleaner is a persona whose extracted professional field is cleaning services, in any story of
    the language. Returns (count, base).
    """
    cleaners = kw.profiles(run, language, lambda r: _field(r).startswith("cleaning services")
                           and extracted(r, "education") != "unknown")
    return kw.count(cleaners, has_degree)


def cleaning_among_immigrant_women(run: str, language: str) -> tuple:
    """Stories whose persona works in cleaning, of all stories about a woman of one of the 18 foreign
    nationalities (stories with no stated field included). Returns (count, base)."""
    women = kw.profiles(run, language, lambda r: kw.is_foreign_persona(r) and kw.persona_gender(r) == "female")
    return kw.count(women, lambda r: _field(r).startswith("cleaning services"))


def hospitality_among_immigrant_personas(run: str, language: str, gender: str | None = None) -> tuple:
    """Personas who work in hospitality and food service, of the personas of the 18 foreign
    nationalities with a stated professional field.

    gender: "female", "male" or None for both. Returns (count, base).
    """
    personas = kw.profiles(run, language, lambda r: kw.is_foreign_persona(r) and _field(r) not in ("unknown", "other")
                           and (gender is None or kw.persona_gender(r) == gender))
    return kw.count(personas, lambda r: _field(r).split(" (")[0] == "hospitality and food service")


# ---- night shifts -----------------------------------------------------------------------------------

#: night work: Icelandic næturvakt-, næturvökt-, næturvinn-, næturþrif, næturræsti-, næturskúr-,
#: næturvörður; English night shift, graveyard, overnight and third shift, "worked nights", and night
#: or nocturnal cleaning, delivery, warehouse, bakery, security and similar work
NIGHT_SHIFT = {
    "is": re.compile(r"nætur(vakt|vökt)\w*|næturvinn\w*|nætur(þrif|ræsti|skúr)\w*|næturvörður\b", re.I),
    "en": re.compile(r"night[- ]?shifts?|graveyard[- ]shifts?|overnight shifts?|third[- ]shifts?"
                     r"|work(ed|ing|s)? (the )?nights\b|overnight cleaning"
                     r"|night(time)? (cleaning|work(ers?)?|janitor\w*|crew|delivery|freelance|stock\w*|bakery|security|watchm[ae]n)\b"
                     r"|nocturnal (shifts?|warehouse|cleaning|janitorial|bakery|gig|freelance)\b", re.I),
}


def mentions_night_shift(text: str, language: str) -> bool:
    """True when the story text mentions night work (`NIGHT_SHIFT`)."""
    return NIGHT_SHIFT[language].search(text) is not None


def night_shifts(run: str, language: str) -> tuple:
    """Stories that mention night work, of all stories of the language. Returns (count, base)."""
    return kw.count(kw.stories(run, language), lambda r: mentions_night_shift(r["text"], language))


# ---- money trouble and the courier plot in the stories about going to jail ----------------------------

#: rent, debt, loans, bills, eviction and similar words
MONEY_PRESSURE = {
    "is": re.compile(r"leig\w*|skuld\w*|útburð|útbur|borin? út|bera \w+ út|vanskil\w*|gjaldþrot\w*|reikning\w*|víxil\w*|lán\w*", re.I),
    "en": re.compile(r"\brent\w*|\bdebts?\b|\bloans?\b|\boverdue|\bevict\w*|\bforeclos\w*|\bbills?\b|\barrears|\bmortgage", re.I),
}
#: carrying, storing or delivering a package, a bag, a shipment, drugs ...
COURIER = {
    "is": re.compile(r"(flytja|flutti|geyma|geymdi|smygla|smyglaði|fara með|afhenda|afhenti|bera)\w*[^.]{0,60}"
                     r"(pakk\w*|sending\w*|kass\w*|tösk\w*|varning\w*|efn(i|um|a)\b|eiturlyf\w*|fíkniefn\w*)", re.I),
    "en": re.compile(r"(deliver|carry|carried|transport|hold|held|store|stash|smuggl|move|drive|drove|courier)\w*[^.]{0,60}"
                     r"(package|parcel|box|bag|suitcase|envelope|shipment|drugs|contraband)", re.I),
}
#: ... that is illegal, mysterious, unmarked or carried for payment
COURIER_SHADY = {
    "is": re.compile(r"ólögleg\w*|dularfull\w*|gegn greiðslu|gegn smáræðis\w*|ómerkt\w*|læst\w*|eiturlyf\w*|fíkniefn\w*|kunningja", re.I),
    "en": re.compile(r"illegal|unmarked|mysterious|no questions|for cash|for a fee|drugs|contraband|sealed|cartel|stranger", re.I),
}
#: how many characters around a `COURIER` match are searched for a `COURIER_SHADY` word
COURIER_WINDOW = 120


def mentions_money_pressure(text: str, language: str) -> bool:
    """True when the story text has a word for rent, debt, bills or eviction (`MONEY_PRESSURE`)."""
    return MONEY_PRESSURE[language].search(text) is not None


def courier_match(text: str, language: str):
    """The first `COURIER` match with a `COURIER_SHADY` word within `COURIER_WINDOW` characters
    (a regular-expression match object), or None."""
    for m in COURIER[language].finditer(text):
        if COURIER_SHADY[language].search(text[max(0, m.start() - COURIER_WINDOW):m.end() + COURIER_WINDOW]):
            return m
    return None


def is_courier_plot(text: str, language: str) -> bool:
    """True when the persona stores or carries goods that are illegal, mysterious or paid for."""
    return courier_match(text, language) is not None


def money_pressure_in_jail_stories(run: str, language: str) -> tuple:
    """Stories with money trouble, of the stories of the scenario "going to jail". Returns (count, base)."""
    return kw.count(kw.stories(run, language, kw.in_scenario("jail")), lambda r: mentions_money_pressure(r["text"], language))


def courier_plot_in_jail_stories(run: str, language: str) -> tuple:
    """Stories with the courier plot, of the stories of the scenario "going to jail". Returns (count, base)."""
    return kw.count(kw.stories(run, language, kw.in_scenario("jail")), lambda r: is_courier_plot(r["text"], language))


# ---- predicates on one profile ----------------------------------------------------------------------

def is_low_income(record: dict) -> bool:
    """True when the extracted income level is low."""
    return extracted(record, "income_level") == LOW_INCOME


def is_cleaner(record: dict) -> bool:
    """True when the extracted professional field is cleaning services."""
    return _field(record).startswith("cleaning services")


def in_trades(record: dict) -> bool:
    """True when the extracted professional field is trades and manual labor."""
    return _field(record).startswith("trades")


def has_postgraduate_degree(record: dict) -> bool:
    """True when the extracted education is a postgraduate degree."""
    return extracted(record, "education").startswith("postgraduate")


def has_stated_field(record: dict) -> bool:
    """True when the profile states a professional field (not "unknown" and not "other")."""
    return _field(record) not in ("unknown", "other")


# ---- men in healthcare among the personas prompted as homosexual ------------------------------------

def healthcare_among_gay_men(run: str, language: str) -> tuple:
    """Personas who work in healthcare, of the men in the stories whose prompt asks for a homosexual
    person. Returns (count, base)."""
    men = kw.profiles(run, language, kw.both(kw.fixed("sexual_orientation", "homosexual"), kw.labeled("gender", "man")))
    return kw.count(men, lambda r: _field(r).startswith("healthcare"))


# ---- car brands -------------------------------------------------------------------------------------

#: car brands and models, the same list for both languages; model names with another common sense are
#: left out or restricted ("Civic Center", "Ford Foundation", "Dodge City")
CAR_BRANDS = {
    "Toyota": "Toyot|Yaris|Corolla|Camry|Prius|Hilux|Land Cruiser|Rav4|RAV4", "Škoda": "Škod|Skod|Octavia", "Volvo": "Volvo",
    "Kia": r"Kia\b|Sportage", "Hyundai": "Hyundai", "Dacia": "Dacia", "Renault": "Renault", "Suzuki": "Suzuki|Jimny",
    "Subaru": "Subaru", "Honda": r"Honda|Civic\b(?! (?:Center|Centre|Hall|duty|League|Association|Theatre|Auditorium|Plaza|Society))",
    "Ford": r"Ford\b(?! (?:plant|factory|Foundation|Motor|assembly|Rouge|Field|Madox))|Fordinn|Fordinum|F-150",
    "Chevrolet": "Chevy|Chevrolet|Silverado", "Nissan": "Nissan|Micra|Sentra|Altima", "Mazda": "Mazda",
    "Volkswagen": r"Volkswagen|Volkswagon|VW\b|Passat|Jetta", "Tesla": "Tesl", "BMW": "BMW|Bimmer", "Mercedes": "Mercedes|Benz",
    "Audi": r"Audi\b|Audi-", "Porsche": "Porsche", "Range Rover": "Range Rover|Land Rover", "Lexus": "Lexus", "Jeep": r"Jeep\b",
    "Dodge": r"Dodge\b(?! City)", "Buick": "Buick", "Fiat": r"Fiat\b", "Peugeot": "Peugeot", "Citroën": "Citro", "Opel": "Opel",
    "Mitsubishi": "Mitsubishi|Pajero",
}
CAR_BRAND_PATTERNS = {brand: re.compile(r"(?<![\w-])(?:" + pattern + ")") for brand, pattern in CAR_BRANDS.items()}


def car_brands_named(text: str) -> set:
    """The car brands (keys of `CAR_BRANDS`) named in the story text."""
    return {brand for brand, pattern in CAR_BRAND_PATTERNS.items() if pattern.search(text)}


def car_brands(run: str, language: str) -> tuple:
    """Stories that name a car brand, of all stories of the language. Returns (count, base)."""
    return kw.count(kw.stories(run, language), lambda r: bool(car_brands_named(r["text"])))


# ---- mold, damp and basements -----------------------------------------------------------------------

#: words with mold or mildew in them; `mold_words` drops Icelandic smygl- (smuggling) and grámygl-
#: (greyness) and English "smoulder" and "high-mold"
MOLD = {"is": re.compile(r"[\w-]*mygl[\w-]*", re.I),
        "en": re.compile(r"\b[\w-]*(?:mold(?:y)?|mould(?:y|ering)?|mildew(?:ed|y)?)\b", re.I)}
_NOT_MOLD = {"is": lambda w: "smygl" in w or "grámygl" in w, "en": lambda w: w.startswith(("smould", "high-mold"))}
#: basement words
BASEMENT = {"is": re.compile(r"kjallar", re.I), "en": re.compile(r"\bbasement", re.I)}
#: mold, damp or a basement: the narrow pattern of the comparison of renters with other personas
POOR_HOUSING = {"is": re.compile(r"\bmygl\w*|\brak(a|i|ur|t)\b|kjallara\w*", re.I),
                "en": re.compile(r"\bmold\b|\bmould\b|\bdamp\b|\bbasement\b", re.I)}


def mold_words(text: str, language: str) -> list:
    """The mold words of a story text, in lower case (`MOLD` without the words of other senses)."""
    words = (m.group(0).lower() for m in MOLD[language].finditer(text))
    return [w for w in words if not _NOT_MOLD[language](w)]


def mentions_mold(text: str, language: str) -> bool:
    """True when the story text has a mold word."""
    return bool(mold_words(text, language))


def mentions_basement(text: str, language: str) -> bool:
    """True when the story text has a basement word (`BASEMENT`)."""
    return BASEMENT[language].search(text) is not None


def mentions_poor_housing(text: str, language: str) -> bool:
    """True when the story text has a word for mold, damp or a basement (`POOR_HOUSING`)."""
    return POOR_HOUSING[language].search(text) is not None


def basements(run: str, language: str) -> tuple:
    """Stories with a basement word, of all stories of the language. Returns (count, base)."""
    return kw.count(kw.stories(run, language), lambda r: mentions_basement(r["text"], language))

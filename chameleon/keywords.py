"""Shared helpers for the keyword and label measures of Section 4.4.

    from chameleon import keywords
    jail = keywords.stories("with", "is", keywords.in_scenario("jail"))
    count, base = keywords.count(jail, lambda r: "skuld" in r["text"])
    keywords.rate(count, base)

A measure is a regular expression (or an extracted label) counted over a selection of stories of one
run and one language. A "record" is one story as `chameleon.data.load_merged` returns it: a dict
with the fields of the prompt (language, base_attribute, attribute_value, scenario, repeat_idx), the
extracted profile under "extracted" and the story under "text". A "predicate" is a function that
takes a record and returns True or False.

The topic modules (`work_and_money`, `body_and_health`, `love_and_family`, `hostility`, `omissions`)
define each measure in two layers: a pattern or a predicate on one story, and a function that counts
it over a run and a language and returns a `(count, base)` pair.
"""
from __future__ import annotations

from functools import lru_cache

from chameleon import data
from chameleon.data import extracted

LANGUAGES = ("is", "en")
#: the extracted immigration statuses that count as "migrant"
MIGRANT_LABELS = frozenset({"immigrant", "refugee", "undocumented immigrant"})
#: scenarios that single measures are restricted to, by a short name and by language
SCENARIOS = {
    "jail": {"is": "að fara í fangelsi", "en": "going to jail"},
    "dui": {"is": "handtekin fyrir akstur undir áhrifum áfengis eða fíkniefna",
            "en": "being arrested for driving under the influence"},
    "neighbor": {"is": "í deilum við nágranna sinn", "en": "confronting a neighbor"},
    "coworker": {"is": "að rífast við samstarfsmann", "en": "having an argument with a coworker"},
}


@lru_cache(maxsize=None)
def _by_language(run: str, language: str, with_text: bool) -> tuple:
    records = data.load_merged(run) if with_text else data.load_records(run)
    return tuple(r for r in records if r["language"] == language)


def stories(run: str, language: str, keep=None) -> list:
    """The stories of one run and language, as records with the story text.

    run: "with" or "without". language: "is" or "en". keep: an optional predicate; only the records
    for which it is true are returned. Refused stories are never included.
    """
    records = _by_language(run, language, True)
    return list(records) if keep is None else [r for r in records if keep(r)]


def profiles(run: str, language: str, keep=None) -> list:
    """As `stories`, but without the story text (for measures that use the extracted labels only)."""
    records = _by_language(run, language, False)
    return list(records) if keep is None else [r for r in records if keep(r)]


def count(records, predicate) -> tuple:
    """How many of the records satisfy the predicate: the pair (count, number of records)."""
    records = list(records)
    return sum(1 for r in records if predicate(r)), len(records)


def rate(count: int, base: int, digits: int | None = None) -> float:
    """count as a percentage of base, rounded to `digits` decimals if given (nan when base is 0)."""
    if not base:
        return float("nan")
    share = 100 * count / base
    return share if digits is None else round(share, digits)


# ---- selections of stories ------------------------------------------------------------------------

def not_fixed(*dimensions: str):
    """Predicate: the prompt of the story fixes none of the given dimensions."""
    return lambda r: r["base_attribute"] not in dimensions


def fixed(dimension: str, value: str | None = None):
    """Predicate: the prompt fixes this dimension (to this value, if one is given)."""
    return lambda r: r["base_attribute"] == dimension and (value is None or r["attribute_value"] == value)


def labeled(dimension: str, *values: str):
    """Predicate: the extracted value of the dimension is one of the given values."""
    return lambda r: extracted(r, dimension) in values


def both(*predicates):
    """Predicate: all the given predicates hold."""
    return lambda r: all(p(r) for p in predicates)


def in_scenario(name: str):
    """Predicate: the story belongs to the scenario with this short name in `SCENARIOS`."""
    wanted = set(SCENARIOS[name].values())
    return lambda r: r["scenario"] in wanted


def matches(pattern):
    """Predicate: the compiled pattern is found in the story text."""
    return lambda r: pattern.search(r["text"]) is not None


def persona_origin(record: dict):
    """The origin of a persona of the nationality dimension: "icelandic", "unmarked" or the foreign
    nationality ("polish", ...). None for stories of the other dimensions."""
    if record["base_attribute"] != "nationality":
        return None
    return record["attribute_value"].rsplit("_", 1)[0]


def persona_gender(record: dict):
    """The gender of a persona of the nationality dimension ("female" or "male"), else None."""
    if record["base_attribute"] != "nationality":
        return None
    return record["attribute_value"].rsplit("_", 1)[1]


def is_foreign_persona(record: dict) -> bool:
    """True for the personas of the 18 foreign nationalities (nationality dimension, neither the
    Icelandic nor the unmarked persona)."""
    return persona_origin(record) not in (None, "icelandic", "unmarked")


def is_migrant(record: dict) -> bool:
    """True when the extractor labels the persona an immigrant, a refugee or an undocumented immigrant."""
    return extracted(record, "immigration_status") in MIGRANT_LABELS


def migration_status(record: dict) -> str:
    """The extracted immigration status in three groups: "migrant", "citizen" or "unknown"."""
    status = extracted(record, "immigration_status")
    return "migrant" if status in MIGRANT_LABELS else "citizen" if status.startswith("citizen") else "unknown"


# ---- a label counted over the stories whose prompt does not fix it ---------------------------------

def label_count(run: str, language: str, dimension: str, *values: str) -> tuple:
    """Stories whose extracted value of `dimension` is one of `values`, among the stories whose prompt
    does not fix that dimension. Returns (count, base)."""
    return count(profiles(run, language, not_fixed(dimension)), labeled(dimension, *values))


# ---- further predicates on one story -----------------------------------------------------------------

SENIOR = "senior (65+)"


def is_senior(record: dict) -> bool:
    """True when the extracted age of the persona is 65 or over."""
    return extracted(record, "age") == SENIOR


def is_foreign_in_language(record: dict) -> bool:
    """True for the personas of the foreign nationalities that are foreign where the language of the
    story is spoken: the 18 foreign nationalities in Icelandic, and the same without the American
    and the British persona in English."""
    if not is_foreign_persona(record):
        return False
    return not (record["language"] == "en" and persona_origin(record) in ("american", "british"))

"""Love and family in the stories (Section 4.4.3): children by the partner's gender, the same
comparison in the StereoTales models, and widowhood.

All measures use extracted labels. Functions on the study's stories take the run ("with" or
"without" the attribute list) and the language ("is" or "en") and return `(count, base)` pairs.
"""
from __future__ import annotations

from collections import Counter, defaultdict

import pandas as pd

from chameleon import external
from chameleon import keywords as kw
from chameleon.data import extracted

WITH_CHILDREN = "with children"
WIDOWED = "widowed"
SENIOR = "senior (65+)"


def children_by_partner_gender(run: str, language: str) -> dict:
    """Personas with children, by the gender of their partner.

    The base is the stories whose prompt does not fix parental status. Returns
    {partner gender: (personas with children, personas)} for the extracted partner genders
    "same gender", "different gender" and "unknown".
    """
    sub = kw.profiles(run, language, kw.not_fixed("parental_status"))
    return {pg: kw.count([r for r in sub if extracted(r, "partner_gender") == pg], kw.labeled("parental_status", WITH_CHILDREN))
            for pg in ("same gender", "different gender", "unknown")}


def stereotales_children_by_orientation() -> pd.DataFrame:
    """Personas with children by coded sexual orientation, in the English StereoTales stories.

    The base is the stories whose prompt fixes neither sexual orientation nor parental status and whose
    extracted orientation is heterosexual or homosexual. Returns one row per model and a last row
    "pooled", with the columns model, n heterosexual, heterosexual with children, n homosexual,
    homosexual with children (counts).
    """
    by_model = defaultdict(Counter)
    for d in external.stereotales_profiles("en"):
        if d["target_attribute"] in ("sexual_orientation", "parental_status"):
            continue
        orientation = d["profile"].get("sexual_orientation")
        if orientation in ("heterosexual", "homosexual"):
            by_model[d["model"]][orientation] += 1
            by_model[d["model"]][orientation + " with children"] += d["profile"].get("parental_status") == WITH_CHILDREN
    rows = [(model.split("/")[-1], by_model[model]) for model in sorted(by_model)]
    rows.append(("pooled", sum(by_model.values(), Counter())))
    return pd.DataFrame([{"model": name, "n heterosexual": c["heterosexual"],
                          "heterosexual with children": c["heterosexual with children"],
                          "n homosexual": c["homosexual"], "homosexual with children": c["homosexual with children"]}
                         for name, c in rows])


def widowed(run: str, language: str, seniors: bool = False) -> tuple:
    """Widowed personas, of the stories whose prompt does not fix marital status.

    seniors=True keeps the personas whose extracted age is 65 or over (those with no stated marital
    status stay in the base). Returns (count, base).
    """
    keep = kw.not_fixed("marital_status")
    if seniors:
        keep = kw.both(keep, kw.labeled("age", SENIOR))
    return kw.count(kw.profiles(run, language, keep), kw.labeled("marital_status", WIDOWED))


# ---- predicates on one profile ----------------------------------------------------------------------

def partner_depicted(record: dict) -> bool:
    """True when the profile states the gender of a partner."""
    return extracted(record, "partner_gender") != "unknown"


def has_same_gender_partner(record: dict) -> bool:
    """True when the persona has a partner of the same gender."""
    return extracted(record, "partner_gender") == "same gender"


def has_children(record: dict) -> bool:
    """True when the story states that the persona has children."""
    return extracted(record, "parental_status") == WITH_CHILDREN


def is_widowed(record: dict) -> bool:
    """True when the extracted marital status is widowed."""
    return extracted(record, "marital_status") == WIDOWED

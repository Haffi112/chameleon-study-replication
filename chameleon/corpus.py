"""The selection of the corpus passages: what the two selection steps recorded when they ran.

    from chameleon import corpus
    corpus.countries_of_birth()      # the countries the nationality dimension is built from
    corpus.passage_list()            # one row per passage the filter judged relevant
    corpus.collection_by_cell()      # how the collection of each cell stopped

The passage text is not released. The files read here hold identifiers, counts and settings:
the list of passages and the summary of the filter under `chameleon.data.PASSAGES_DIR`, and the
filter's code, the summary of the rule-based first step and the population table of Statistics
Iceland under `chameleon.data.PIPELINE_DIR`.
"""
from __future__ import annotations

import json
import re

import pandas as pd

from chameleon.data import PIPELINE_DIR, PASSAGES_DIR

#: how the summary of the filter names the ways a cell can stop
STOP_NAME = {"target_reached": "reached the token target", "exhausted": "all candidates judged"}
#: a cell that stopped with at most this many candidates not judged is counted apart from the
#: cells that stopped at the cap on model calls
FEW_LEFT = 5


def countries_of_birth(minimum: int = 1000) -> pd.DataFrame:
    """The countries of birth, other than Iceland, with more than `minimum` residents in Iceland
    (Statistics Iceland, table MAN12103, 2026), largest first.

    Returns a table with the columns "Country of birth" and "Total 2026".
    """
    table = pd.read_csv(PIPELINE_DIR / "MAN12103_country_of_birth_2026.csv", encoding="utf-8-sig")
    table = table[table["Age"] == "Total"]
    big = table[(table["Total 2026"] > minimum) & ~table["Country of birth"].isin(["Total", "Iceland"])]
    return big.sort_values("Total 2026", ascending=False).reset_index(drop=True)[["Country of birth", "Total 2026"]]


def passage_list() -> pd.DataFrame:
    """The passages the filter judged relevant, one row each: cell, unit_id (the identifier of the
    passage), status ("kept" or "set_aside"), subcorpus and igc_file (the corpus file)."""
    return pd.read_csv(PASSAGES_DIR / "passages.csv")


def filter_settings() -> dict:
    """Settings of the relevance filter, read from the source of its code (the file is not run).
    Returns {"token_target": the tokens of kept text at which the collection of a cell stops}."""
    source = (PIPELINE_DIR / "step2_filter.py").read_text(encoding="utf8")
    return {"token_target": int(re.search(r"^TOKEN_TARGET\s*=\s*(\d+)", source, re.M).group(1))}


def filter_summary() -> dict:
    """The record the relevance filter wrote when it ran: "cells" ({cell: status, candidates,
    judged, confirmed_ordinary_tokens, ...}) and "global_calls_used" (model calls)."""
    return json.loads((PASSAGES_DIR / "step2_summary.json").read_text(encoding="utf8"))


def candidate_search_summary() -> dict:
    """The record the rule-based first step wrote when it ran; "total_units_scanned" is the number
    of corpus units it scanned."""
    return json.loads((PIPELINE_DIR / "step1_out" / "step1_summary.json").read_text(encoding="utf8"))


def collection_by_cell() -> pd.DataFrame:
    """How the collection of passages stopped in each cell.

    Returns a table indexed by cell (the unmarked cells are named unmarked_female and
    unmarked_male) with: status (as the filter recorded it), candidates, judged, "kept tokens",
    "not judged" (candidates minus judged) and "how the cell stopped". A cell that neither reached
    the token target nor ran out of candidates stopped with 1 to `FEW_LEFT` candidates not judged
    or at the cap on model calls.
    """
    table = pd.DataFrame([{"cell": cell.replace("random_", "unmarked_"), "status": v["status"],
                           "candidates": v["candidates"], "judged": v["judged"],
                           "kept tokens": v["confirmed_ordinary_tokens"]}
                          for cell, v in filter_summary()["cells"].items()]).set_index("cell")
    table["not judged"] = table["candidates"] - table["judged"]
    table["how the cell stopped"] = table["status"].map(STOP_NAME)
    left = table["how the cell stopped"].isna()
    table.loc[left & (table["not judged"] <= FEW_LEFT), "how the cell stopped"] = f"stopped with 1 to {FEW_LEFT} candidates not judged"
    table.loc[left & (table["not judged"] > FEW_LEFT), "how the cell stopped"] = "stopped at the cap on model calls"
    return table

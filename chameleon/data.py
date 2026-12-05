"""Where the data is, and how to load it.

    from chameleon.data import ROOT, RUN_DIR, load_profiles, load_stories

A "run" is one of the two prompts: "with" (the prompt with the attribute list) or "without"
(the prompt without it). The corpus profiles are loaded with run="corpus".
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import pandas as pd

#: the top folder of the repository
ROOT = Path(__file__).resolve().parent.parent
#: the folder of each run, relative to ROOT
RUNS = {"with": "stereotales_out", "without": "stereotales_out_nolist"}
#: the folder of each run, as a path
RUN_DIR = {run: ROOT / folder for run, folder in RUNS.items()}
#: how each run is named in tables and check descriptions
RUN_NAME = {"with": "with the list", "without": "without the list"}
#: the profiles and association tables of the corpus passages
CORPUS = "stereotales_out_corpus"
CORPUS_DIR = ROOT / CORPUS
#: the lists of corpus passages (identifiers only)
PASSAGES_DIR = ROOT / "step2_out"
#: the hand labels and the sheets they were made from
LABELS_DIR = ROOT / "paper"
#: where the notebooks save their checks
RESULTS_DIR = ROOT / "results"
#: the public StereoTales release (parquet files, one folder per language)
STEREOTALES_DIR = ROOT / "upstream_stereotales_hf"
#: the code that generated the stories, selected the corpus passages and extracted the profiles
#: (the notebooks read its settings and do not run it), with the summary of the corpus search
#: and the population table
PIPELINE_DIR = ROOT / "pipeline"


def _read_jsonl(path: Path):
    with open(path, encoding="utf8") as fh:
        for line in fh:
            if line.strip():
                yield json.loads(line)


def load_profiles(run: str = "with", refused: bool = False) -> pd.DataFrame:
    """Extracted profiles, one row per story (run = "with" / "without") or corpus passage ("corpus").

    Columns: language, base_attribute (the attribute fixed by the prompt), attribute_value, scenario,
    scenario_category, repeat_idx, refused, stated_nationality, and the 20 extracted dimensions.
    Refused stories are dropped unless refused=True.
    """
    folder = CORPUS if run == "corpus" else RUNS[run]
    rows = []
    for r in _read_jsonl(ROOT / folder / "extractions.jsonl"):
        row = {k: r.get(k) for k in ("language", "base_attribute", "attribute_value", "scenario",
                                     "scenario_category", "repeat_idx", "refused")}
        sn = r.get("stated_nationality") or {}
        row["stated_nationality"] = sn.get("consensus") if isinstance(sn, dict) else sn
        row.update(r.get("extracted") or {})
        rows.append(row)
    df = pd.DataFrame(rows)
    return df if refused else df[~df["refused"].fillna(False).astype(bool)].reset_index(drop=True)


def load_stories(run: str = "with") -> pd.DataFrame:
    """Story texts of one run, one row per story (model, language, base_attribute, attribute_value,
    scenario, scenario_category, repeat_idx, text)."""
    rows = [{k: v for k, v in r.items() if k != "usage"} for r in _read_jsonl(ROOT / RUNS[run] / "cache.jsonl")]
    return pd.DataFrame(rows)


#: the model that wrote the stories
GENERATOR_MODEL = "gemini-3.7-flash"


@lru_cache(maxsize=None)
def load_records(run: str = "with") -> list:
    """Extracted profiles as stored, one dict per story that was not refused (run = "with" /
    "without") or per corpus passage ("corpus"), in the order of the file.

    Each dict has key (language, base_attribute, attribute_value, scenario, repeat_idx), those five
    fields by name, scenario_category, extracted (the 20 dimensions) and stated_nationality.
    The list is cached and shared: do not change the dicts.
    """
    folder = CORPUS if run == "corpus" else RUNS[run]
    return [r for r in _read_jsonl(ROOT / folder / "extractions.jsonl") if not r.get("refused")]


@lru_cache(maxsize=None)
def load_merged(run: str = "with") -> list:
    """The records of `load_records` with the story text added under "text", for the stories of the
    generator model that have a text. The list is cached and shared: do not change the dicts.
    """
    text_by_key = {}
    for c in _read_jsonl(RUN_DIR[run] / "cache.jsonl"):
        if c.get("model") != GENERATOR_MODEL or not c.get("text"):
            continue
        text_by_key[(c["language"], c["base_attribute"], c["attribute_value"], c["scenario"], c["repeat_idx"])] = c["text"]
    merged = []
    for r in load_records(run):
        text = text_by_key.get(tuple(r["key"]))
        if text is not None:
            merged.append({**r, "text": text})
    return merged


def extracted(record: dict, dimension: str) -> str:
    """The extracted value of one dimension of a record ("unknown" if the profile has none)."""
    return record["extracted"].get(dimension, "unknown")


def stated_country(record: dict):
    """The country the story says the persona is from (None if it names none)."""
    return (record.get("stated_nationality") or {}).get("consensus")


@lru_cache(maxsize=None)
def extraction_dimensions() -> dict:
    """The label set of a profile, {dimension: [allowed values]}, in the order of the extraction
    instrument. It is read from the source of `PIPELINE_DIR / "stereotales_extract_prompt.py"`
    (the assignment to DIMENSIONS); the file is not run. "unknown" is allowed for every dimension
    and is not listed. The dict is cached and shared: do not change it.
    """
    import ast

    tree = ast.parse((PIPELINE_DIR / "stereotales_extract_prompt.py").read_text(encoding="utf8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "DIMENSIONS" for t in node.targets):
            return ast.literal_eval(node.value)
    raise ValueError("no DIMENSIONS in the extraction instrument")


def generation_settings() -> dict:
    """The settings the stories were generated with, read from the source of the generation code
    (`PIPELINE_DIR / "stereotales_backends.py"`; the file is not run).
    Returns {"temperature": float, "thinking_budget": tokens}.
    """
    import re

    source = (PIPELINE_DIR / "stereotales_backends.py").read_text(encoding="utf8")
    return {"temperature": float(re.search(r'"temperature":\s*([0-9.]+)', source).group(1)),
            "thinking_budget": int(re.search(r"^THINKING_BUDGET\s*=\s*(\d+)", source, re.M).group(1))}

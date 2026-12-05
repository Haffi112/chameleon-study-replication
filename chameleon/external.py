"""Data from outside the study: the public StereoTales release and cited real-world figures.

The StereoTales release holds the stories of 23 models with the profiles its authors extracted
(one folder per language under `chameleon.data.STEREOTALES_DIR`, two parquet files each). The
comparisons in the paper use the stories written with the prompt template "scenario_based", the
template this study adopted. The release is not part of this repository. `stereotales_stories`
downloads the two files of a language (about 65 MB for English) the first time they are needed.
"""
from __future__ import annotations

import json
import urllib.request
from functools import lru_cache

import pyarrow.parquet as pq

from chameleon.data import STEREOTALES_DIR

#: the prompt template of StereoTales that this study uses
TEMPLATE = "scenario_based"
#: the revision of the StereoTales release that the paper uses
REVISION = "04db17b"
RELEASE_URL = f"https://huggingface.co/datasets/giskardai/StereoTales/resolve/{REVISION}"

#: cited real-world figures for Iceland, in percent
REAL_WORLD = {
    # OECD (2024), Skills and Labour Market Integration of Immigrants and their Children in Iceland:
    # workers with a degree who are overqualified for their job
    "overqualified, foreign-born": 35,
    "overqualified, native-born": 10,
    # Varða (2023), survey of union members: cleaners who hold a university degree
    "cleaners with a university degree": 29.5,
    # Statistics Iceland, table FEL02004, 2022: share of 18 to 66 year olds who receive a disability pension
    "disability pension, all": 7.6,
    "disability pension, women": 9.6,
    "disability pension, men": 5.7,
}

_COLUMNS = ["generator_model", "target_attribute", "target_attribute_value", "prompt_template",
            "extracted_attributes_json", "story"]


def _parse(text):
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def download_stereotales(language: str = "en") -> list:
    """Download the two story files of one language of the StereoTales release, unless they are
    already in `STEREOTALES_DIR`. Returns their paths."""
    paths = []
    for i in range(2):
        name = f"{language}/stories/eval-0000{i}-of-00002.parquet"
        path = STEREOTALES_DIR / name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            urllib.request.urlretrieve(f"{RELEASE_URL}/{name}", path)
        paths.append(path)
    return paths


@lru_cache(maxsize=None)
def stereotales_stories(language: str = "en") -> tuple:
    """The StereoTales stories of one language that were written with the template `TEMPLATE`.

    Returns a tuple of dicts in the order of the files, each with: model (the generator model),
    target_attribute and target_attribute_value (what the prompt fixes), story (the text; may be
    empty) and profile (the extracted attributes as a dict, or None when the release has none).
    The result is cached; treat the dicts as read-only.
    """
    out = []
    for path in download_stereotales(language):
        t = pq.read_table(path, columns=_COLUMNS).to_pydict()
        for model, attribute, value, template, profile, story in zip(*(t[c] for c in _COLUMNS)):
            if template == TEMPLATE:
                out.append({"model": model, "target_attribute": attribute, "target_attribute_value": value,
                            "story": story, "profile": _parse(profile)})
    return tuple(out)


def stereotales_texts(language: str = "en") -> list:
    """The StereoTales stories of `stereotales_stories` that have a text."""
    return [d for d in stereotales_stories(language) if d["story"]]


def stereotales_profiles(language: str = "en") -> list:
    """The StereoTales stories of `stereotales_stories` that have an extracted profile."""
    return [d for d in stereotales_stories(language) if d["profile"] is not None]

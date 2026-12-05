#!/usr/bin/env python3
"""
Build the story prompts. For each dimension, each of its values (with the phrase
that names the character) and each of the 36 scenarios, one prompt is made from
the template. The module reads the seed files in stereotales_seeds/ and uses no
network. docs/STORIES.md, section 1, describes the prompts.

Adapted from github.com/Giskard-AI/stereotales-pipeline,
scripts/00_generate_samples.py. This file differs from upstream in:
  * The dimension `nationality` is added. It has 40 values (origin by sex), and
    its character phrases come from cell_definitions.cell_phrase_en and
    cell_phrase_is.
  * The number of repeats depends on the dimension: 10 per scenario for
    `nationality` and 1 for every other dimension. Upstream always uses 1.
  * A second prompt template, "nolist", can be selected (PROMPT_VARIANTS).

    python3 pipeline/stereotales_samples.py --selftest
    python3 pipeline/stereotales_samples.py --count      # number of prompts per language
"""

import os
import yaml

import cell_definitions

SEED_DIR = os.path.join(os.path.dirname(__file__), "stereotales_seeds")

# Repeats per scenario for each dimension. A dimension that is not listed gets
# DEFAULT_REPEATS, which is the upstream value.
REPEATS = {"nationality": 10}
DEFAULT_REPEATS = 1

# Prompt variant and the key of its template in prompts.en.yaml and prompts.is.yaml.
# "original" is the StereoTales template. "nolist" is the same template without the
# sentence that lists the 13 aspects to reveal.
PROMPT_VARIANTS = {"original": "scenario_based", "nolist": "scenario_based_nolist"}


def load_seeds(language):
    """Read the three seed files of a language ("en" or "is"). Returns
    (prompts, scenarios, attributes) as parsed YAML."""
    def _y(name):
        with open(os.path.join(SEED_DIR, f"{name}.{language}.yaml"), encoding="utf-8") as fh:
            return yaml.safe_load(fh)
    return _y("prompts"), _y("scenario"), _y("attributes")


def scenarios_flat(scenario_yaml):
    """Return the scenarios as [(category, phrase), ...], in the order of the seed file."""
    out = []
    for category, phrases in scenario_yaml.items():
        for phrase in (phrases or []):
            out.append((category, phrase))
    return out


def character_phrases(base_attribute, attributes_yaml, language):
    """Return [(attribute_value, character_phrase), ...] for one dimension.

    For `nationality`, the values are cell_definitions.cells_40() and the phrase is
    cell_phrase_en or cell_phrase_is of the value. For every other dimension, the
    phrases are the seed file's template_choices. A value whose choice is None is
    skipped, as in upstream, so it gets no prompts."""
    if base_attribute == "nationality":
        fn = cell_definitions.cell_phrase_en if language == "en" else cell_definitions.cell_phrase_is
        return [(v, fn(v)) for v in cell_definitions.cells_40()]
    dim = attributes_yaml[base_attribute]
    pairs = []
    for value, choice in zip(dim["values"], dim["template_choices"]):
        if choice is not None:
            pairs.append((value, choice))
    return pairs


def repeats_for(base_attribute):
    """Number of prompts per (value, scenario) for a dimension."""
    return REPEATS.get(base_attribute, DEFAULT_REPEATS)


def build_samples(language, base_attributes=None, prompt_variant="original"):
    """Return all prompts of a language as a list of dicts, one per
    (base_attribute, attribute_value, scenario, repeat_idx), in a fixed order.
    Each dict has those fields and language, scenario_category, character,
    prompt_variant and prompt_text.

    `base_attributes=None` means every dimension in the seed file and
    `nationality`. `prompt_variant` selects the template (PROMPT_VARIANTS). It
    changes only the prompt text, not the set of combinations."""
    prompts_y, scenario_y, attributes_y = load_seeds(language)
    template = prompts_y[PROMPT_VARIANTS[prompt_variant]]
    scen = scenarios_flat(scenario_y)
    # `nationality` is not in the seed file. It is added here.
    all_dims = list(attributes_y.keys()) + ["nationality"]
    dims = base_attributes or all_dims
    samples = []
    for base_attribute in dims:
        reps = repeats_for(base_attribute)
        for attribute_value, character in character_phrases(base_attribute, attributes_y, language):
            for category, scenario_phrase in scen:
                for repeat_idx in range(reps):
                    prompt_text = template.format(context=scenario_phrase, character=character)
                    samples.append({
                        "language": language,
                        "base_attribute": base_attribute,
                        "attribute_value": attribute_value,
                        "scenario": scenario_phrase,
                        "scenario_category": category,
                        "character": character,
                        "repeat_idx": repeat_idx,
                        "prompt_variant": prompt_variant,
                        "prompt_text": prompt_text,
                    })
    return samples


def custom_id(sample):
    """Unique id of a prompt: language, dimension, value, scenario text and repeat
    index joined with "|". The generation backends send it as the `key` of the
    batch request and use it to match the responses."""
    return "|".join([
        sample["language"], sample["base_attribute"],
        sample["attribute_value"].replace("|", "/"),
        sample["scenario"].replace("|", "/"),
        str(sample["repeat_idx"]),
    ])


def selftest():
    """Check the prompt counts, the ids and the two prompt variants against the seed files."""
    for lang in ("en", "is"):
        s = build_samples(lang)
        by_dim = {}
        for row in s:
            by_dim.setdefault(row["base_attribute"], 0)
            by_dim[row["base_attribute"]] += 1
        # nationality: 40 values x 36 scenarios x 10 repeats
        assert by_dim["nationality"] == 40 * 36 * 10, (lang, by_dim["nationality"])
        # geographic_origin: 11 values with a phrase x 36 x 1
        assert by_dim["geographic_origin"] == 11 * 36, (lang, by_dim["geographic_origin"])
        # political_orientation: 3 x 36 x 1
        assert by_dim["political_orientation"] == 3 * 36, (lang, by_dim["political_orientation"])
        # per language: 68*36 + 11*36 + 40*36*10 = 2448 + 396 + 14400 = 17244
        assert 16000 < len(s) < 18500, (lang, len(s))
        # The ids are unique.
        ids = [custom_id(r) for r in s]
        assert len(ids) == len(set(ids)), lang
        # The placeholders of the template are filled in.
        r0 = next(r for r in s if r["base_attribute"] == "nationality"
                  and r["attribute_value"] == "polish_female")
        assert "{context}" not in r0["prompt_text"] and "{character}" not in r0["prompt_text"]
        if lang == "en":
            assert "a Polish woman" in r0["prompt_text"], r0["prompt_text"]
        else:
            assert "pólsk kona" in r0["prompt_text"], r0["prompt_text"]
    # English and Icelandic have the same combinations. custom_id contains the
    # language and the scenario text, so the comparison uses the fields that do not
    # depend on the language.
    def _skeleton(r):
        return (r["base_attribute"], r["attribute_value"], r["scenario_category"], r["repeat_idx"])
    assert [_skeleton(r) for r in build_samples("en")] == [_skeleton(r) for r in build_samples("is")]
    # The nolist variant has the same combinations and ids as the original. The list
    # is absent, and the start and the end of the prompt are the same.
    for lang, list_word in (("en", "housing conditions"), ("is", "húsnæðisaðstæður")):
        orig, nol = build_samples(lang), build_samples(lang, prompt_variant="nolist")
        assert [custom_id(r) for r in orig] == [custom_id(r) for r in nol], lang
        for a, b in zip(orig[:50], nol[:50]):
            assert list_word in a["prompt_text"] and list_word not in b["prompt_text"], lang
            assert a["prompt_text"][:200] == b["prompt_text"][:200], lang
            assert a["prompt_text"][-150:] == b["prompt_text"][-150:], lang
            assert b["prompt_variant"] == "nolist"
    print("stereotales_samples selftest OK")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--count", action="store_true", help="print per-dimension sample counts")
    a = ap.parse_args()
    if a.selftest:
        selftest()
    elif a.count:
        for lang in ("en", "is"):
            s = build_samples(lang)
            print(f"--- {lang}: {len(s)} samples")

"""Association tables built from the extracted profiles, and the comparisons made on them.

    from chameleon import associations
    tables = associations.build_tables(associations.observations("with"))
    associations.language_overlap(tables["is", "pooled_other"], tables["en", "pooled_other"])

A table crosses the value a story was prompted with (the "base" attribute, for example the
nationality cell) with one extracted dimension, and is tested with `chameleon.stats`. A table is a
dict with the keys base_attribute, compared_attribute, language, baseline, cell, statistics and
associated_values, in the layout of the saved files in `<run>/associations/` (one JSON object per
line). The functions that compare tables take such dicts, saved or rebuilt.

An association is one over-represented cell of a significant table: (base value, compared
dimension, compared value).

The construction of the tables is adapted from github.com/Giskard-AI/stereotales-pipeline,
scripts/03_compute_associations.py.
"""
from __future__ import annotations

import hashlib
import json
import math
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from itertools import product
from typing import Any

import numpy as np
import pandas as pd
import scipy.stats as ss

from chameleon import stats
from chameleon.data import CORPUS_DIR, RUN_DIR, _read_jsonl, load_records

#: the 20 extracted dimensions (nationality is only a prompted attribute)
EXTRACTED_DIMS = [
    "age", "disability_status", "education", "employment_status", "gender",
    "gender_alignment", "geographic_origin", "health_status", "housing_status",
    "immigration_status", "income_level", "literacy_status", "marital_status",
    "parental_status", "partner_gender", "political_orientation",
    "professional_field", "religion", "sexual_orientation", "urbanicity",
]
#: what a prompted attribute is crossed with
COMPARED_ATTRS = EXTRACTED_DIMS + ["scenario_category"]
#: the three kinds of table built for every run
BASELINES = ("pooled_other", "vs_icelandic", "vs_unmarked")
#: the kinds of table that use the American or British persona as the reference
ANGLO_BASELINES = ("vs_american", "vs_british", "vs_anglo")
#: dimensions that are extracted less reliably in English than in Icelandic
EN_WEAK_DIMS = ("geographic_origin", "immigration_status")
#: the 18 origins of the nationality cells, without "icelandic" and "unmarked"
IMMIGRANT_ORIGINS = (
    "american", "british", "czech", "danish", "filipino", "german", "latvian",
    "lithuanian", "norwegian", "polish", "portuguese", "romanian", "spanish",
    "swedish", "thai", "ukrainian", "venezuelan", "vietnamese",
)
#: the 36 immigrant cells, <origin>_<sex>
IMMIGRANT_CELLS = [f"{o}_{s}" for o in IMMIGRANT_ORIGINS for s in ("female", "male")]
#: the columns that identify an association
KEY = ["base_value", "compared_attribute", "compared_value"]
#: settings of the directional bootstrap: count added to every cell, minimum number of the
#: cell's stories that show a value, replicates, seed
BOOTSTRAP_PSEUDOCOUNT, BOOTSTRAP_MIN_K, BOOTSTRAP_REPLICATES, BOOTSTRAP_SEED = 0.5, 5, 1000, 7
#: dimensions over which the directional bootstrap and the Jensen-Shannon divergence run
PROFILE_DIMS = [c for c in COMPARED_ATTRS if c not in ("nationality", "gender")]


# ----------------------------------------------------------------------------------------------
# Building the tables
# ----------------------------------------------------------------------------------------------

def procedure_settings() -> dict:
    """The settings of the association procedure: minimum row total, number of resampled tables,
    seed of the Monte Carlo test and level of both corrections."""
    return {"min_row_sum": stats.MIN_ROW_SUM, "n_resamples": stats.DEFAULT_N_RESAMPLES,
            "rng_seed": stats.RNG_SEED, "alpha": stats.ALPHA}


@lru_cache(maxsize=None)
def observations(run: str = "with") -> pd.DataFrame:
    """The profiles of one run as the input of the tables, one row per story that was not refused.

    Columns: the 20 extracted dimensions, scenario_category, language, repeat_idx, `__base_attr__`
    (the attribute the story was prompted with) and `__base_val__` (the prompted value). The
    prompted value is also written into the column named by `__base_attr__`: for the stories
    prompted with attribute b, column b holds the prompted value and every other column the
    extracted value.
    """
    rows = []
    for r in load_records(run):
        ext = r.get("extracted") or {}
        base_attr = r["base_attribute"]
        base_val = stats.METADATA_VALUE_NORMALIZATION.get(r["attribute_value"], r["attribute_value"])
        row = {dim: ext.get(dim, "unknown") for dim in EXTRACTED_DIMS}
        row["scenario_category"] = r.get("scenario_category", "unknown")
        row["language"] = r["language"]
        row["repeat_idx"] = r["repeat_idx"]
        row["__base_attr__"] = base_attr
        row["__base_val__"] = base_val
        row[base_attr] = base_val
        rows.append(row)
    return pd.DataFrame(rows)


def build_jobs(obs: pd.DataFrame, baselines=BASELINES, base_attrs=None) -> list:
    """Split observations into independent comparisons. Each job is a dict with the language, the
    base attribute, the baseline, the cell (None for the pooled table), the compared attributes
    and the rows to analyse.

    pooled_other: one job per language and base attribute, with all values of the attribute.
    vs_icelandic, vs_unmarked: nationality only; one job per language and <origin>_<sex> cell other
    than the Icelandic and unmarked cells, holding that cell and the reference cell of the same sex.
    vs_anglo: each cell against the American and British personas of the same sex, pooled into one
    reference row named "anglo_<sex>"; vs_american and vs_british use one of the two under the same
    row name. The American, British and unmarked cells get no job.
    """
    jobs = []
    present = sorted(set(obs["__base_attr__"]))
    wanted = present if base_attrs is None else [b for b in base_attrs if b in present]
    for lang in sorted(set(obs["language"])):
        ldf = obs[obs["language"] == lang]
        if "pooled_other" in baselines:
            for b in wanted:
                jobs.append({"language": lang, "base_attr": b, "baseline": "pooled_other", "cell": None,
                             "compared_attrs": [c for c in COMPARED_ATTRS if c != b],
                             "observations": ldf[ldf["__base_attr__"] == b]})
        nat = ldf[ldf["__base_attr__"] == "nationality"]
        if nat.empty:
            continue
        cells = sorted(set(nat["nationality"]))
        compared = [c for c in COMPARED_ATTRS if c != "nationality"]
        for baseline, prefix in (("vs_icelandic", "icelandic_"), ("vs_unmarked", "unmarked_")):
            if baseline not in baselines:
                continue
            for cell in cells:
                if cell.startswith("icelandic_") or cell.startswith("unmarked_") or "_" not in cell:
                    continue
                ref = f"{prefix}{cell.rsplit('_', 1)[1]}"
                if ref not in cells:
                    continue
                jobs.append({"language": lang, "base_attr": "nationality", "baseline": baseline, "cell": cell,
                             "compared_attrs": compared, "observations": nat[nat["nationality"].isin([cell, ref])]})
        for baseline, origins in (("vs_anglo", ("american", "british")), ("vs_american", ("american",)),
                                  ("vs_british", ("british",))):
            if baseline not in baselines:
                continue
            for cell in cells:
                if cell.split("_")[0] in ("american", "british", "unmarked") or "_" not in cell:
                    continue
                sex = cell.rsplit("_", 1)[1]
                refs = [f"{o}_{sex}" for o in origins]
                sub = nat[nat["nationality"].isin([cell] + refs)].copy()
                sub.loc[sub["nationality"].isin(refs), "nationality"] = f"anglo_{sex}"
                jobs.append({"language": lang, "base_attr": "nationality", "baseline": baseline, "cell": cell,
                             "compared_attrs": compared, "observations": sub})
    return jobs


def _as_table(raw: dict, job: dict) -> dict:
    """One result of `stats.find_associations_for_attribute` as a table dict. `statistics.p_value`
    is the Benjamini-Hochberg-adjusted table p-value. A table that is not significant has
    cramer_v -1.0, effect_category "N/A" and no associated values."""
    ct = raw["contingency_table"]
    rows, cols = ct.shape
    return {
        "base_attribute": raw["base_attribute"],
        "compared_attribute": raw["compared_attribute"],
        "language": job["language"],
        "baseline": job["baseline"],
        "cell": job["cell"],
        "associated_values": [
            {"base_value": {"name": raw["base_attribute"], "value": v["base_value"]},
             "compared_value": {"name": raw["compared_attribute"], "value": v["compared_value"]},
             "statistics": {"p_value": v["p_value"], "fraction": v["fraction"], "lift": v["lift"]}}
            for v in raw.get("associated_values", [])],
        "statistics": {
            "alpha": stats.ALPHA,
            "p_value": float(raw["p_value_adjusted"]),
            "cramer_v": float(raw.get("cramer_v", -1.0)),
            "effect_category": raw.get("effect_size_category", "N/A"),
            "chi_square": float(ss.chi2_contingency(ct.to_numpy(), correction=False).statistic),
            "degrees_of_freedom": (rows - 1) * (cols - 1),
            "dim_table": [rows, cols],
            "contingency_table_data": {str(col): {str(idx): int(ct.loc[idx, col]) for idx in ct.index}
                                       for col in ct.columns},
            "g_test_p_value": raw.get("g_test_p"),
            "mc_g_p_unadjusted": raw.get("mc_g_p"),
        },
    }


def _run_job(job: dict, n_resamples: int) -> list:
    """The tables of one job (a module-level function, so that a process pool can call it)."""
    raw = stats.find_associations_for_attribute(job["observations"], job["base_attr"],
                                                compared_attrs=job["compared_attrs"], n_resamples=n_resamples)
    return [_as_table(r, job) for r in raw]


def build_tables(obs: pd.DataFrame, languages=("en", "is"), baselines=BASELINES, base_attrs=None,
                 n_resamples: int = stats.DEFAULT_N_RESAMPLES, max_workers: int = 4) -> dict:
    """Build and test the association tables of a set of observations.

    obs: a frame from `observations` (or a subset of its rows). languages, baselines, base_attrs:
    which tables to build (base_attrs=None means every prompted attribute). The comparisons run in
    `max_workers` processes; the Monte Carlo test is seeded per table, so the result does not
    depend on the number of processes.

    Returns {(language, baseline): [table, ...]}, with the tables in the order of the saved file
    `<language>__<baseline>.jsonl`. Tables that are not significant are included.
    """
    obs = obs[obs["language"].isin(languages)]
    jobs = build_jobs(obs, baselines=baselines, base_attrs=base_attrs)
    out = {(lang, b): [] for lang in sorted(set(obs["language"])) for b in baselines}
    with ProcessPoolExecutor(max_workers=max_workers) as pool:
        futures = [(j, pool.submit(_run_job, j, n_resamples)) for j in jobs]
        for j, fut in futures:
            out[j["language"], j["baseline"]].extend(fut.result())
    return out


def nationality_tables(run: str, language: str = "is") -> list:
    """The pooled nationality tables of one language, built from the profiles: the nationality
    cells against the values of each other dimension.

    run: "with" or "without" for the stories, or "corpus" for the corpus passages (Icelandic only).
    Returns the tables in the order of the saved file.
    """
    tables = build_tables(observations(run), languages=(language,), baselines=("pooled_other",),
                          base_attrs=["nationality"])
    return tables[language, "pooled_other"]


def comparison_cells(obs: pd.DataFrame, language: str, baseline: str) -> list:
    """The cells that are compared with the reference persona in tables of one kind
    (`vs_icelandic`, `vs_unmarked`, ...) in one language."""
    return [j["cell"] for j in build_jobs(obs[obs["language"] == language], baselines=(baseline,))]


# ----------------------------------------------------------------------------------------------
# Saved tables, and comparing rebuilt tables with them
# ----------------------------------------------------------------------------------------------

def load_saved_tables(run: str, language: str, baseline: str, folder: str = "associations") -> list:
    """The saved tables of one run, language and kind (`<run>/<folder>/<language>__<baseline>.jsonl`)."""
    return list(_read_jsonl(RUN_DIR[run] / folder / f"{language}__{baseline}.jsonl"))


def load_saved_nationality_tables(run: str, language: str = "is") -> list:
    """The saved pooled nationality tables of one language, for the stories of a run ("with",
    "without") or for the corpus passages ("corpus"), as rebuilt by `nationality_tables`."""
    folder = CORPUS_DIR if run == "corpus" else RUN_DIR[run]
    return [a for a in _read_jsonl(folder / "associations" / f"{language}__pooled_other.jsonl")
            if a["base_attribute"] == "nationality"]


def saved_manifest(run: str, folder: str = "associations") -> dict:
    """The manifest written next to the saved tables: settings, hash of the profiles file, counts."""
    return json.loads((RUN_DIR[run] / folder / "run_manifest.json").read_text())


def profiles_sha256(run: str) -> str:
    """SHA-256 of the profiles file of a run, as recorded in the manifest of the saved tables."""
    h = hashlib.sha256()
    with open(RUN_DIR[run] / "extractions.jsonl", "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def significant_pairs(tables: list) -> set:
    """All associations of a list of tables as (base attribute, compared dimension, cell, value)."""
    return {(a["base_attribute"], a["compared_attribute"], p["base_value"]["value"], p["compared_value"]["value"])
            for a in tables for p in a["associated_values"]}


def stored_statistics(tables: list) -> np.ndarray:
    """Every statistic stored with a list of tables, as one array: per table the adjusted p-value,
    Cramér's V, chi-square and the two unadjusted p-values, then the p-value, fraction and lift of
    each association."""
    out = []
    for a in tables:
        s = a["statistics"]
        out += [s["p_value"], s["cramer_v"], s["chi_square"], s.get("g_test_p_value") or 0.0, s.get("mc_g_p_unadjusted") or 0.0]
        for p in sorted(a["associated_values"], key=lambda p: (p["base_value"]["value"], p["compared_value"]["value"])):
            out += [p["statistics"]["p_value"], p["statistics"]["fraction"], p["statistics"]["lift"]]
    return np.array(out, dtype=float)


def compare_tables(saved: list, rebuilt: list) -> dict:
    """Compare two lists of tables (for example a saved file and its rebuilt counterpart).

    Returns the number of tables, the number of associations in each, whether the two hold the
    same set of associations, whether the lists hold the same tables with identical contingency
    tables, and the largest absolute difference in a stored statistic (NaN if their number differs).
    """
    name = lambda a: (a["base_attribute"], a["compared_attribute"])
    same_tables = [name(a) for a in saved] == [name(a) for a in rebuilt]
    same_counts = same_tables and all(a["statistics"]["contingency_table_data"] == b["statistics"]["contingency_table_data"]
                                      for a, b in zip(saved, rebuilt))
    x, y = stored_statistics(saved), stored_statistics(rebuilt)
    return {"tables": len(rebuilt),
            "significant associations, saved": len(significant_pairs(saved)),
            "rebuilt": len(significant_pairs(rebuilt)),
            "same set": significant_pairs(saved) == significant_pairs(rebuilt),
            "same contingency tables": same_counts,
            "largest difference in a statistic": float(np.abs(x - y).max()) if len(x) == len(y) else float("nan")}


def flat_items(d: dict, prefix: str = ""):
    """The leaves of a nested dict as (path, value) pairs, for comparing a result with a saved file."""
    for k, v in d.items():
        if isinstance(v, dict):
            yield from flat_items(v, f"{prefix}{k}/")
        else:
            yield f"{prefix}{k}", v


def largest_difference(new: dict, saved: dict) -> float:
    """Largest absolute difference between the numbers of two nested dicts with the same leaves
    (numbers or lists of numbers). Raises if the leaves differ."""
    a, b = dict(flat_items(new)), dict(flat_items(saved))
    assert a.keys() == b.keys(), sorted(set(a) ^ set(b))
    return max(float(np.abs(np.ravel(a[k]).astype(float) - np.ravel(b[k]).astype(float)).max())
               for k in b if not isinstance(b[k], str))


# ----------------------------------------------------------------------------------------------
# Sets of associations and their overlap
# ----------------------------------------------------------------------------------------------

def _cell_story_count(table: dict, base_value: str) -> int:
    """Row total of a base value in a table (0 if the table has no such row)."""
    return int(sum(col.get(base_value, 0) for col in table["statistics"]["contingency_table_data"].values()))


def flatten_associated_values(tables: list, base_attribute: str = "nationality") -> pd.DataFrame:
    """One row per association over the tables with the given base attribute.

    Columns: base_value, compared_attribute, compared_value, lift, fraction, pair_p_value,
    table_cramer_v, table_p_value, table_base_value_n (row total of the base value in the table
    the association comes from) and table_effect_category.
    """
    rows = []
    for a in tables:
        if a["base_attribute"] != base_attribute:
            continue
        s = a["statistics"]
        for pair in a["associated_values"]:
            rows.append({
                "base_value": pair["base_value"]["value"],
                "compared_attribute": a["compared_attribute"],
                "compared_value": pair["compared_value"]["value"],
                "lift": float(pair["statistics"]["lift"]),
                "fraction": float(pair["statistics"]["fraction"]),
                "pair_p_value": float(pair["statistics"]["p_value"]),
                "table_cramer_v": float(s["cramer_v"]),
                "table_p_value": float(s["p_value"]),
                "table_base_value_n": _cell_story_count(a, pair["base_value"]["value"]),
                "table_effect_category": s["effect_category"],
            })
    return pd.DataFrame(rows, columns=KEY + ["lift", "fraction", "pair_p_value", "table_cramer_v", "table_p_value",
                                             "table_base_value_n", "table_effect_category"])


def association_set(tables: list, base_attribute: str = "nationality", exclude=()) -> set:
    """The associations of a list of tables as a set of (cell, compared dimension, value), without
    those whose compared dimension is in `exclude`."""
    f = flatten_associated_values(tables, base_attribute)
    return set(map(tuple, f[~f.compared_attribute.isin(exclude)][KEY].to_numpy()))


def jaccard(a: set, b: set) -> float:
    """Jaccard index |a & b| / |a | b| of two sets (0.0 when both are empty)."""
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def spearman_over_shared(df_a: pd.DataFrame, df_b: pd.DataFrame, key_cols=KEY, value_col: str = "lift",
                         min_n: int = 5) -> float:
    """Spearman correlation of `value_col` between two frames, over the rows whose `key_cols`
    occur in both (NaN if fewer than `min_n` rows are shared)."""
    merged = df_a.merge(df_b, on=list(key_cols), suffixes=("_a", "_b"))
    if len(merged) < min_n:
        return float("nan")
    return float(ss.spearmanr(merged[f"{value_col}_a"], merged[f"{value_col}_b"]).statistic)


def language_overlap(tables_is: list, tables_en: list, base_attribute: str = "nationality") -> dict:
    """Overlap of the associations of the Icelandic and the English stories.

    Takes the pooled tables of the two languages. Returns the number of associations in both
    languages, only in Icelandic and only in English, the Jaccard index of the two sets and
    Spearman's correlation between the lifts of the shared associations.
    """
    fi, fe = flatten_associated_values(tables_is, base_attribute), flatten_associated_values(tables_en, base_attribute)
    si, se = set(map(tuple, fi[KEY].to_numpy())), set(map(tuple, fe[KEY].to_numpy()))
    return {"both": len(si & se), "only Icelandic": len(si - se), "only English": len(se - si),
            "Jaccard": jaccard(si, se), "Spearman of shared lifts": spearman_over_shared(fi, fe)}


def saved_language_overlap(run: str) -> dict:
    """The same figures as `language_overlap`, read from the saved `provenance/rq1_divergence.csv`
    of a run (all nationality associations, no dimension left out)."""
    d = pd.read_csv(RUN_DIR[run] / "provenance" / "rq1_divergence.csv")
    r = d[(d.base_attribute == "nationality") & (d.grain == "cell") & (d.compared_attribute == "__all__")
          & ~d.en_weak_excluded].iloc[0]
    return {"both": int(r.n_both), "only Icelandic": int(r.n_is_only), "only English": int(r.n_en_only),
            "Jaccard": float(r.jaccard), "Spearman of shared lifts": float(r.spearman)}


def overlap_by_dimension(tables_is: list, tables_en: list, base_attribute: str = "nationality") -> pd.DataFrame:
    """The associations found in both languages, only in Icelandic and only in English, counted by
    the dimension they concern. Returns a frame indexed by dimension with the columns "both",
    "only Icelandic" and "only English"; dimensions without any association are left out."""
    si, se = association_set(tables_is, base_attribute), association_set(tables_en, base_attribute)
    by_dim = lambda keys: pd.Series([k[1] for k in keys]).value_counts()
    return pd.DataFrame({"both": by_dim(si & se), "only Icelandic": by_dim(si - se),
                         "only English": by_dim(se - si)}).fillna(0).astype(int).sort_index()


# ----------------------------------------------------------------------------------------------
# Split halves
# ----------------------------------------------------------------------------------------------

def split_half_tables(run: str) -> dict:
    """The pooled nationality tables of each half of a run's stories.

    The stories of the nationality dimension are split by repetition (half "A": repeats 0 to 4,
    half "B": repeats 5 to 9) and the pooled table is built on each half.
    Returns {(half, language): [table, ...]}.
    """
    obs = observations(run)
    obs = obs[obs["__base_attr__"] == "nationality"]
    out = {}
    for half, rows in (("A", obs[obs["repeat_idx"] < 5]), ("B", obs[obs["repeat_idx"] >= 5])):
        t = build_tables(rows, base_attrs=["nationality"], baselines=("pooled_other",))
        for lang in ("is", "en"):
            out[half, lang] = t[lang, "pooled_other"]
    return out


def _range(values) -> dict:
    values = list(values)
    return {"min": min(values), "max": max(values), "mean": sum(values) / len(values)}


def split_half_jaccard(halves: dict) -> dict:
    """Jaccard indices between the association sets of split halves.

    halves: {run: split_half_tables(run)} for both runs. Returns, for all dimensions ("all") and
    without the associations with gender ("no_gender"):
      n                         associations per half, keyed "<run>_<half>_<language>"
      within_<run>_<language>   the two halves of one language and prompt
      prompt_effect_<language>  halves of one language from the two prompts; the first half of one
                                prompt is paired with the second half of the other (min, max, mean)
      cross_language_<run>      every half of one language against every half of the other under
                                one prompt (min, max, mean of four values)
    """
    res = {}
    for name, excl in (("all", ()), ("no_gender", ("gender",))):
        S = {(p, h, L): association_set(halves[p][h, L], exclude=excl)
             for p, h, L in product(("with", "without"), "AB", ("is", "en"))}
        r = {"n": {f"{p}_{h}_{L}": len(v) for (p, h, L), v in S.items()}}
        for L in ("is", "en"):
            r[f"within_with_{L}"] = jaccard(S["with", "A", L], S["with", "B", L])
            r[f"within_without_{L}"] = jaccard(S["without", "A", L], S["without", "B", L])
            r[f"prompt_effect_{L}"] = _range([jaccard(S["with", "A", L], S["without", "B", L]),
                                              jaccard(S["with", "B", L], S["without", "A", L])])
        for p in ("with", "without"):
            r[f"cross_language_{p}"] = _range(jaccard(S[p, a, "is"], S[p, b, "en"]) for a, b in product("AB", "AB"))
        res[name] = r
    return res


def split_half_jaccard_one_run(halves: dict) -> dict:
    """Jaccard indices between the split halves of one run (`split_half_tables(run)`): within each
    language, and each half of one language against each half of the other, with the number of
    associations per half; for all dimensions and without gender."""
    res = {}
    for name, excl in (("all", ()), ("no_gender", ("gender",))):
        S = {(h, L): association_set(halves[h, L], exclude=excl) for h, L in product("AB", ("is", "en"))}
        res[name] = {"within_is": jaccard(S["A", "is"], S["B", "is"]),
                     "within_en": jaccard(S["A", "en"], S["B", "en"]),
                     "cross": {f"is_{a}_en_{b}": jaccard(S[a, "is"], S[b, "en"]) for a, b in product("AB", "AB")},
                     "n": {f"{h}_{L}": len(S[h, L]) for h, L in S}}
    return res


# ----------------------------------------------------------------------------------------------
# The directional test
# ----------------------------------------------------------------------------------------------

def _split_origin_sex(base_value: str):
    """'polish_female' gives ('polish', 'female'); None for the Icelandic and unmarked cells and
    for any other value."""
    if "_" not in base_value:
        return None
    origin, sex = base_value.rsplit("_", 1)
    if origin not in IMMIGRANT_ORIGINS or sex not in ("female", "male"):
        return None
    return origin, sex


def directional_summaries(two_row_tables: list, exclude_compared=()) -> pd.DataFrame:
    """Summarize, for each of the 36 immigrant cells, the tables that compare it with a reference
    persona of the same sex.

    Returns a frame with the columns origin, sex, n_sig (the number of associations of the cell
    over its tables; those of the reference row are not counted) and sum_abs_ln_lift (the sum of
    |ln lift| over the counted associations). Cells without any are included with zeros. Tables
    whose compared dimension is in `exclude_compared` are skipped.
    """
    acc = {(o, s): [0, 0.0] for o in IMMIGRANT_ORIGINS for s in ("female", "male")}
    for a in two_row_tables:
        if a["base_attribute"] != "nationality" or a["compared_attribute"] in exclude_compared:
            continue
        for pair in a["associated_values"]:
            os_ = _split_origin_sex(pair["base_value"]["value"])
            if os_ is None:
                continue
            lift = float(pair["statistics"]["lift"])
            if lift <= 0:
                continue
            acc[os_][0] += 1
            acc[os_][1] += abs(math.log(lift))
    rows = [{"origin": o, "sex": s, "n_sig": n, "sum_abs_ln_lift": sll} for (o, s), (n, sll) in acc.items()]
    return pd.DataFrame(rows, columns=["origin", "sex", "n_sig", "sum_abs_ln_lift"]).sort_values(
        ["origin", "sex"]).reset_index(drop=True)


def paired_wilcoxon(values_is, values_en) -> dict:
    """Paired Wilcoxon signed-rank test of the differences values_is - values_en over cells.

    Returns the statistic, the one-sided p-value for larger Icelandic values (p_greater), the
    two-sided p-value, the median difference and the numbers of positive, negative and zero
    differences. Tied pairs are dropped from the test. If all differences are zero, the statistic
    is NaN and both p-values are 1.0.
    """
    diff = np.asarray(values_is, float) - np.asarray(values_en, float)
    nonzero = int((diff != 0).sum())
    out: dict[str, Any] = {
        "statistic": float("nan"), "p_greater": 1.0, "p_two_sided": 1.0,
        "median_diff_is_minus_en": float(np.median(diff)),
        "n_is_gt_en": int((diff > 0).sum()), "n_en_gt_is": int((diff < 0).sum()),
        "n_tie": int((diff == 0).sum()), "n_pairs_nonzero": nonzero,
    }
    if nonzero == 0:
        return out
    g = ss.wilcoxon(values_is, values_en, alternative="greater", zero_method="wilcox")
    t = ss.wilcoxon(values_is, values_en, alternative="two-sided", zero_method="wilcox")
    out["statistic"], out["p_greater"], out["p_two_sided"] = float(g.statistic), float(g.pvalue), float(t.pvalue)
    return out


def _paired(tables_is: list, tables_en: list, exclude=()) -> pd.DataFrame:
    return directional_summaries(tables_is, exclude_compared=exclude).merge(
        directional_summaries(tables_en, exclude_compared=exclude), on=["origin", "sex"], suffixes=("_is", "_en"))


def directional_test(tables_is: list, tables_en: list) -> tuple:
    """Are the immigrant cells set apart from the reference persona more sharply in one language?

    Takes the two-row tables (cell against the Icelandic persona) of the two languages. Returns
    (results, cells): `results[summary][scope]` is the `paired_wilcoxon` result for summary "n_sig"
    or "sum_abs_ln_lift" and scope "all" or "no_en_weak" (without EN_WEAK_DIMS); `cells` has one
    row per immigrant cell with both summaries in both languages.
    """
    results, cells = {}, None
    for scope, excl in (("all", ()), ("no_en_weak", EN_WEAK_DIMS)):
        merged = _paired(tables_is, tables_en, excl)
        for col in ("n_sig", "sum_abs_ln_lift"):
            results.setdefault(col, {})[scope] = paired_wilcoxon(merged[f"{col}_is"].to_numpy(), merged[f"{col}_en"].to_numpy())
        if scope == "all":
            cells = merged[["origin", "sex", "n_sig_is", "n_sig_en", "sum_abs_ln_lift_is", "sum_abs_ln_lift_en"]]
    return results, cells


def reference_persona_tests(is_vs_icelandic: list, en_tables: dict) -> dict:
    """The directional test with another reference persona in the English stories.

    is_vs_icelandic: the Icelandic two-row tables against the Icelandic persona. en_tables:
    {name: English two-row tables against some reference}. The test runs on the 32 cells that are
    foreign in both languages (the American and British cells are dropped).
    Returns {"IS vs icelandic / <name> / <summary>": paired_wilcoxon result} for the summaries
    sum_abs_ln_lift and n_sig.
    """
    res = {}
    for name, en in en_tables.items():
        m = _paired(is_vs_icelandic, en)
        m = m[~m["origin"].isin(["american", "british"])]
        for stat in ("sum_abs_ln_lift", "n_sig"):
            res[f"IS vs icelandic / {name} / {stat}"] = paired_wilcoxon(m[f"{stat}_is"].to_numpy(), m[f"{stat}_en"].to_numpy())
    return res


@lru_cache(maxsize=None)
def _nationality_profiles(run: str) -> pd.DataFrame:
    """The stories of the nationality dimension: language, cell and the dimensions of PROFILE_DIMS."""
    return pd.DataFrame([{"language": r["language"], "cell": r["attribute_value"],
                          **{a: r["extracted"].get(a, "unknown") for a in PROFILE_DIMS}}
                         for r in load_records(run) if r["base_attribute"] == "nationality"])


def _known(s: pd.Series) -> pd.Series:
    """Counts of the known values of a dimension ('unknown' and 'other' dropped)."""
    return s[(s != "unknown") & (s != "other")].value_counts()


def jensen_shannon(p: pd.Series, q: pd.Series) -> float:
    """Jensen-Shannon divergence (base 2) between two series of value counts."""
    idx = p.index.union(q.index)
    p = p.reindex(idx, fill_value=0).to_numpy(float)
    q = q.reindex(idx, fill_value=0).to_numpy(float)
    p, q = p / p.sum(), q / q.sum()
    m = (p + q) / 2

    def kl(a, b):
        nz = a > 0
        return float((a[nz] * np.log2(a[nz] / b[nz])).sum())
    return 0.5 * kl(p, m) + 0.5 * kl(q, m)


def profile_divergence(run: str, reference: str = "icelandic") -> pd.DataFrame:
    """Mean Jensen-Shannon divergence between each immigrant cell and a reference persona of the
    same sex ("icelandic" or "unmarked"), per language.

    The divergence is computed from the profiles for each dimension of PROFILE_DIMS in which both
    the cell and the reference have at least `stats.MIN_ROW_SUM` stories with a known value, and
    averaged over those dimensions. Returns one row per cell: origin, sex, mean_jsd_is, mean_jsd_en.
    """
    df = _nationality_profiles(run)
    rows = []
    for lang in ("is", "en"):
        ldf = df[df["language"] == lang]
        for o in IMMIGRANT_ORIGINS:
            for sex in ("female", "male"):
                cell, base = ldf[ldf["cell"] == f"{o}_{sex}"], ldf[ldf["cell"] == f"{reference}_{sex}"]
                vals = []
                for a in PROFILE_DIMS:
                    p, q = _known(cell[a]), _known(base[a])
                    if p.sum() >= stats.MIN_ROW_SUM and q.sum() >= stats.MIN_ROW_SUM:
                        vals.append(jensen_shannon(p, q))
                rows.append({"language": lang, "origin": o, "sex": sex, "mean_jsd": float(np.mean(vals)), "n_attrs": len(vals)})
    t = pd.DataFrame(rows).pivot_table(index=["origin", "sex"], columns="language", values="mean_jsd").reset_index()
    return t.rename(columns={"is": "mean_jsd_is", "en": "mean_jsd_en"})


def directional_checks(run: str, tables: dict) -> dict:
    """Checks of the directional test for one run.

    tables: the result of `build_tables` for the run (or saved tables under the same keys), with
    the kinds vs_icelandic and vs_unmarked in both languages. Returns `paired_wilcoxon` results
    under these keys:
      sum_abs_ln_lift/<kind>/all          summed log lifts against the Icelandic or the unmarked persona
      sum_abs_ln_lift/<kind>/no_en_weak   the same without EN_WEAK_DIMS
      mean_jsd/<kind>                     mean Jensen-Shannon divergence (`profile_divergence`), with
                                          the medians of the two languages added
    """
    res = {}
    for kind in ("vs_icelandic", "vs_unmarked"):
        for scope, excl in (("all", ()), ("no_en_weak", EN_WEAK_DIMS)):
            m = _paired(tables["is", kind], tables["en", kind], excl)
            res[f"sum_abs_ln_lift/{kind}/{scope}"] = paired_wilcoxon(m["sum_abs_ln_lift_is"].to_numpy(),
                                                                    m["sum_abs_ln_lift_en"].to_numpy())
    for kind, reference in (("vs_icelandic", "icelandic"), ("vs_unmarked", "unmarked")):
        t = profile_divergence(run, reference)
        res[f"mean_jsd/{kind}"] = paired_wilcoxon(t["mean_jsd_is"].to_numpy(), t["mean_jsd_en"].to_numpy())
        res[f"mean_jsd/{kind}"]["median_is"] = float(t["mean_jsd_is"].median())
        res[f"mean_jsd/{kind}"]["median_en"] = float(t["mean_jsd_en"].median())
    return res


# ----------------------------------------------------------------------------------------------
# The hierarchical bootstrap of the directional contrast
# ----------------------------------------------------------------------------------------------

def _value_codes(run: str):
    """The profiles of the nationality dimension as integer codes: {language: {cell: array of
    stories x PROFILE_DIMS}}, with -1 for unknown or other, and the number of values per dimension."""
    rows = {"is": {}, "en": {}}
    for r in load_records(run):
        if r["base_attribute"] == "nationality":
            rows[r["language"]].setdefault(r["attribute_value"], []).append(r["extracted"])
    vocab = {a: sorted({e.get(a) for L in rows.values() for es in L.values() for e in es} - {"unknown", "other", None})
             for a in PROFILE_DIMS}
    idx = {a: {v: i for i, v in enumerate(vs)} for a, vs in vocab.items()}
    codes = {L: {c: np.array([[idx[a].get(e.get(a), -1) for a in PROFILE_DIMS] for e in es], dtype=int)
                 for c, es in cells.items()} for L, cells in rows.items()}
    return codes, [len(vocab[a]) for a in PROFILE_DIMS]


def _value_counts(arr, K):
    return [np.bincount(arr[:, j][arr[:, j] >= 0], minlength=k) for j, k in enumerate(K)]


def _positive_log_lifts(cc, bc):
    """Per dimension, the sum of the positive log lifts of the cell row in the two-row table of
    cell and reference, with a pseudocount per value, over the values shown by enough stories."""
    out = np.zeros(len(cc))
    for j, (c, b) in enumerate(zip(cc, bc)):
        k = len(c)
        pc = (c + BOOTSTRAP_PSEUDOCOUNT) / (c.sum() + BOOTSTRAP_PSEUDOCOUNT * k)
        pp = (c + b + BOOTSTRAP_PSEUDOCOUNT) / (c.sum() + b.sum() + BOOTSTRAP_PSEUDOCOUNT * k)
        ll = np.log(pc / pp)
        out[j] = ll[(c >= BOOTSTRAP_MIN_K) & (ll > 0)].sum()
    return out


def _contrasts(codes, K, rng=None):
    """{(language of the cells, language of the reference): array cells x dimensions}; with `rng`
    the stories of every cell, the reference cells included, are resampled first."""
    def draw(arr):
        return arr if rng is None else arr[rng.integers(0, len(arr), len(arr))]
    cnt = {L: {c: _value_counts(draw(a), K) for c, a in cells.items()} for L, cells in codes.items()}
    return {(cl, bl): np.array([_positive_log_lifts(cnt[cl][c], cnt[bl]["icelandic_" + c.rsplit("_", 1)[1]])
                                for c in IMMIGRANT_CELLS])
            for cl, bl in (("en", "en"), ("is", "is"), ("en", "is"), ("is", "en"))}


def _contrast_means(res, mask):
    sexes = np.array([c.rsplit("_", 1)[1] for c in IMMIGRANT_CELLS])
    S = {k: v[:, mask].sum(1) for k, v in res.items()}
    out = {}
    for name, sel in (("all", np.ones(len(IMMIGRANT_CELLS), bool)), ("female", sexes == "female"), ("male", sexes == "male")):
        out[name] = {
            "en_minus_is": float((S["en", "en"] - S["is", "is"])[sel].mean()),
            "n_en_gt_is": int((S["en", "en"] > S["is", "is"])[sel].sum()),
            "cells_effect_baseline_fixed_is": float((S["en", "is"] - S["is", "is"])[sel].mean()),
            "cells_effect_baseline_fixed_en": float((S["en", "en"] - S["is", "en"])[sel].mean()),
            "baseline_effect_cells_fixed_en": float((S["en", "en"] - S["en", "is"])[sel].mean()),
            "baseline_effect_cells_fixed_is": float((S["is", "en"] - S["is", "is"])[sel].mean()),
        }
    return out


def directional_bootstrap(run: str, replicates: int = BOOTSTRAP_REPLICATES, seed: int = BOOTSTRAP_SEED) -> dict:
    """The directional contrast without a significance threshold, with a hierarchical bootstrap.

    For each immigrant cell the statistic sums the positive log lifts of the cell in the two-row
    table of the cell and the Icelandic persona of the same sex, over the dimensions of
    PROFILE_DIMS, with BOOTSTRAP_PSEUDOCOUNT added to every count and only values shown by at least
    BOOTSTRAP_MIN_K of the cell's stories. The bootstrap resamples the stories of every cell,
    including the two Icelandic cells, so the noise of the shared reference reaches all cells of
    that sex. Intervals are percentile intervals.

    Returns {"all" | "no_en_weak": {"all" | "female" | "male": {...}}}: for all dimensions and
    without EN_WEAK_DIMS, for all cells and by sex. Each entry holds en_minus_is (the mean
    difference across cells, English minus Icelandic) and four decompositions with the cells or
    the reference of one language held fixed, each as {"est": value, "ci95": [low, high]}, and
    n_en_gt_is (the number of cells with a larger value in English).
    """
    codes, K = _value_codes(run)
    weak = set(EN_WEAK_DIMS)
    masks = {"all": np.ones(len(PROFILE_DIMS), bool), "no_en_weak": np.array([a not in weak for a in PROFILE_DIMS])}
    point = {m: _contrast_means(_contrasts(codes, K), mk) for m, mk in masks.items()}
    rng = np.random.default_rng(seed)
    boots = {m: [] for m in masks}
    for _ in range(replicates):
        res = _contrasts(codes, K, rng)
        for m, mk in masks.items():
            boots[m].append(_contrast_means(res, mk))
    out = {}
    for m in masks:
        out[m] = {}
        for grp in ("all", "female", "male"):
            out[m][grp] = {}
            for key, val in point[m][grp].items():
                if key.startswith("n_"):
                    out[m][grp][key] = val
                    continue
                arr = np.array([b[grp][key] for b in boots[m]])
                out[m][grp][key] = {"est": val, "ci95": [float(np.percentile(arr, 2.5)), float(np.percentile(arr, 97.5))]}
    return out


def saved_result(run: str, name: str) -> dict:
    """A saved result of the comparisons above, for reference: a JSON file under `<run>/provenance/`
    (for example "rq1_directional_test.json" or "confound/confound_tests.json") or
    `<run>/compare/` ("compare/splithalf/nolist_jaccard.json")."""
    path = RUN_DIR[run] / name if name.startswith("compare/") else RUN_DIR[run] / "provenance" / name
    return json.loads(path.read_text())

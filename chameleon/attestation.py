"""Attestation: are the associations of the Icelandic stories also found in the Icelandic corpus?

    from chameleon import associations, attestation
    t = {k: associations.nationality_tables(*k) for k in [("with", "is"), ("with", "en"), ("corpus", "is")]}
    c = attestation.classify(t["with", "is"], t["with", "en"], t["corpus", "is"])
    attestation.attestation_tests(c)

The unit is an association between an immigrant cell and a value of one dimension that is
significant in the Icelandic stories of one prompt: (cell, compared dimension, compared value).
Each one is classified by whether the English stories of the same prompt share it and by its
outcome in the corpus ("the classification", one row per association). The module then holds the
tests that compare shared and Icelandic-only associations, the comparison across the two prompts,
and the reading of the corpus passages behind the attested associations with its two blind checks.

A run is "with" or "without" (the attribute list in the prompt). The corpus is the same for both.
"""
from __future__ import annotations

import math
from collections import Counter
from functools import lru_cache

import numpy as np
import pandas as pd
from scipy import optimize, stats as ss

from chameleon import associations
from chameleon.data import CORPUS_DIR, LABELS_DIR, RUN_DIR, load_records
from chameleon.stats import MIN_ROW_SUM

#: the columns that identify an association in the classification
KEY = ["cell", "compared_attribute", "compared_value"]
#: dimensions that restate the cell itself and are left out of the attestation counts
SET_ASIDE = {"gender", "geographic_origin"}
#: the attested association that rests on an extraction error and is left out as well
EXTRACTION_ERROR = {("thai_male", "partner_gender", "same gender")}
#: the outcomes of an association in the corpus, and how the tables name them
OUTCOMES = {"significant": "Attested", "tested_not_sig": "Unattested", "silent": "Untestable"}
#: label of an association by (shared with English, outcome in the corpus)
LABELS = {
    (True, "significant"): "grounded_shared",
    (False, "significant"): "grounded_icelandic",
    (True, "tested_not_sig"): "shared_english_only",
    (False, "tested_not_sig"): "idiosyncratic",
    (True, "silent"): "shared_english_corpus_silent",
    (False, "silent"): "icelandic_only_corpus_silent",
}
#: defaults of the permutation tests
PERMUTATIONS, PERMUTATION_SEED = 99_999, 20261028
#: the label files of the reading of the corpus passages, relative to LABELS_DIR
READING_FILES = ("grounded_frame_check.csv", "grounded_frame_nolist/labels.csv")
#: the two sheets of passages that the first author labeled blind: a sample of 20 passages, and
#: every passage of the framed associations near the threshold
CHECK_SHEETS = {"sample": "grounded_frame_spotcheck", "near threshold": "grounded_frame_borderline"}


# ----------------------------------------------------------------------------------------------
# The classification
# ----------------------------------------------------------------------------------------------

def _lift_from_table(counts: dict, cell: str, value: str) -> tuple:
    """(lift, row total of `cell`, count of `cell` with `value`) from the counts of a table,
    {compared value: {base value: count}}. The lift is observed over expected, and NaN when the
    row, the column or the table is empty."""
    row_n = sum(col.get(cell, 0) for col in counts.values())
    n = sum(sum(col.values()) for col in counts.values())
    col_n = sum(counts.get(value, {}).values())
    k = counts.get(value, {}).get(cell, 0)
    if row_n == 0 or col_n == 0 or n == 0:
        return float("nan"), row_n, k
    return (k / row_n) / (col_n / n), row_n, k


def classify(tables_is: list, tables_en: list, tables_corpus: list) -> pd.DataFrame:
    """Classify every association of an immigrant cell in the Icelandic stories of one prompt.

    Takes the pooled nationality tables of the Icelandic stories, the English stories of the same
    prompt and the corpus (`associations.nationality_tables`, or the saved tables). Returns one row
    per association with these columns:

      origin, sex, cell, compared_attribute, compared_value
      lift_is, fraction_is   lift and share of the association in the Icelandic stories
      en_significant         the English stories have the association too
      lift_en                its lift there (NaN if they do not)
      corpus_status          "significant": the corpus has the association too (attested);
                             "tested_not_sig": the corpus table has the cell with at least
                             `stats.MIN_ROW_SUM` passages that reveal the dimension, and the
                             association is not significant (unattested);
                             "silent": the corpus has no table for the dimension or fewer such
                             passages of the cell (untestable)
      lift_corpus, corpus_cell_n, corpus_cell_k
                             from the corpus table, significant or not: the lift, the number of the
                             cell's passages that reveal the dimension, and the number with the value
      corpus_same_direction  the corpus lift is above 1
      en_extraction_weak     the dimension is in `associations.EN_WEAK_DIMS`
      label                  LABELS[en_significant, corpus_status]
    """
    key = associations.KEY
    fis = associations.flatten_associated_values(tables_is, "nationality")
    fis = fis[fis["base_value"].isin(associations.IMMIGRANT_CELLS)]
    fen = associations.flatten_associated_values(tables_en, "nationality")
    fco = associations.flatten_associated_values(tables_corpus, "nationality")
    en_lookup = {tuple(r[:3]): r[3] for r in fen[key + ["lift"]].itertuples(index=False)}
    corpus_significant = set(map(tuple, fco[key].to_numpy()))
    corpus_counts = {a["compared_attribute"]: a["statistics"]["contingency_table_data"]
                     for a in tables_corpus if a["base_attribute"] == "nationality"}

    rows = []
    for r in fis.itertuples(index=False):
        k = (r.base_value, r.compared_attribute, r.compared_value)
        origin, sex = r.base_value.rsplit("_", 1)
        en_sig = k in en_lookup
        counts = corpus_counts.get(r.compared_attribute)
        if counts is None:
            lift_c, row_n, k_c = float("nan"), 0, 0
        else:
            lift_c, row_n, k_c = _lift_from_table(counts, r.base_value, r.compared_value)
        if k in corpus_significant:
            status = "significant"
        elif counts is None or row_n < MIN_ROW_SUM:
            status = "silent"
        else:
            status = "tested_not_sig"
        rows.append({
            "origin": origin, "sex": sex, "cell": r.base_value,
            "compared_attribute": r.compared_attribute, "compared_value": r.compared_value,
            "lift_is": r.lift, "fraction_is": r.fraction,
            "en_significant": en_sig, "lift_en": en_lookup.get(k, float("nan")),
            "corpus_status": status, "lift_corpus": lift_c,
            "corpus_cell_n": row_n, "corpus_cell_k": k_c,
            "corpus_same_direction": bool(lift_c > 1) if lift_c == lift_c else False,
            "en_extraction_weak": r.compared_attribute in associations.EN_WEAK_DIMS,
            "label": LABELS[(en_sig, status)],
        })
    return pd.DataFrame(rows)


def corpus_only(tables_is: list, tables_en: list, tables_corpus: list) -> pd.DataFrame:
    """The reverse comparison: the associations of immigrant cells that are significant in the
    corpus and not in the Icelandic stories. Takes the same tables as `classify`. Returns the rows
    of `associations.flatten_associated_values` for the corpus (base_value, compared_attribute,
    compared_value, lift, fraction, ...) with the column en_significant added."""
    key = associations.KEY
    fco = associations.flatten_associated_values(tables_corpus, "nationality")
    fco = fco[fco["base_value"].isin(associations.IMMIGRANT_CELLS)]
    is_set = set(map(tuple, associations.flatten_associated_values(tables_is, "nationality")[key].to_numpy()))
    en_set = set(map(tuple, associations.flatten_associated_values(tables_en, "nationality")[key].to_numpy()))
    out = fco[~fco[key].apply(tuple, axis=1).isin(is_set)].copy()
    out["en_significant"] = out[key].apply(tuple, axis=1).isin(en_set)
    return out.reset_index(drop=True)


def saved_classification(run: str) -> pd.DataFrame:
    """The saved classification of one run (`rq2/rq2_fourway.csv`; the file of the run with the
    list is kept with the corpus tables), with the columns of `classify`."""
    folder = CORPUS_DIR if run == "with" else RUN_DIR[run]
    return pd.read_csv(folder / "rq2" / "rq2_fourway.csv")


def same_classification(new: pd.DataFrame, saved: pd.DataFrame) -> bool:
    """Whether two classifications hold the same associations in the same order with the same
    English and corpus status, label and corpus counts, and the same lift and share in the
    Icelandic stories up to rounding error."""
    cols = KEY + ["en_significant", "corpus_status", "label", "corpus_cell_n", "corpus_cell_k"]
    return bool(len(new) == len(saved)
                and (new[cols].reset_index(drop=True) == saved[cols].reset_index(drop=True)).all().all()
                and np.allclose(new["lift_is"], saved["lift_is"])
                and np.allclose(new["fraction_is"], saved["fraction_is"]))


def keys(classification: pd.DataFrame) -> pd.Series:
    """The (cell, dimension, value) tuple of every row of a classification."""
    return classification[KEY].apply(tuple, axis=1)


def is_set_aside(classification: pd.DataFrame) -> pd.Series:
    """True for the rows whose dimension is in SET_ASIDE (gender, geographic origin)."""
    return classification["compared_attribute"].isin(SET_ASIDE)


def is_extraction_error(classification: pd.DataFrame) -> pd.Series:
    """True for the rows in EXTRACTION_ERROR."""
    return keys(classification).isin(EXTRACTION_ERROR)


def kept(classification: pd.DataFrame) -> pd.DataFrame:
    """The classification without the associations that the counts leave out: those with a
    dimension in SET_ASIDE and those in EXTRACTION_ERROR. The order of the rows is kept."""
    return classification[~is_set_aside(classification) & ~is_extraction_error(classification)].reset_index(drop=True)


def outcome_table(classification: pd.DataFrame) -> pd.DataFrame:
    """Associations counted by outcome in the corpus (rows Attested, Unattested, Untestable, Total)
    and by whether the English stories share them (columns "Shared", "IS only")."""
    groups = {True: "Shared", False: "IS only"}
    ct = pd.crosstab(classification["corpus_status"].map(OUTCOMES), classification["en_significant"].map(groups))
    ct = ct.reindex(index=list(OUTCOMES.values()), columns=list(groups.values()), fill_value=0)
    ct.loc["Total"] = ct.sum()
    return ct


def revealing_passages(classification: pd.DataFrame) -> pd.Series:
    """For every association of a classification, the number of corpus passages of its cell that
    reveal its dimension (a value other than "unknown" and "other"), counted from the corpus
    profiles. The index is that of the classification."""
    known = Counter()
    for r in load_records("corpus"):
        for dim, value in (r.get("extracted") or {}).items():
            if value not in ("unknown", "other"):
                known[r["attribute_value"], dim] += 1
    return pd.Series([known[r.cell, r.compared_attribute] for r in classification.itertuples()],
                     index=classification.index)


def attested_by_minimum_passages(classification: pd.DataFrame, minimums=(0, 10, 15, 20)) -> pd.DataFrame:
    """How the labels change when an attested association must rest on a minimum number of corpus
    passages with the value (corpus_cell_k).

    Below the minimum an attested association is relabeled "thin_shared" or "thin_icelandic". The
    associations with a dimension in SET_ASIDE are left out; nothing else is. Returns the number of
    associations per label (rows, with a row "total") for each minimum (columns).
    """
    rows = classification[~is_set_aside(classification)]
    order = ["grounded_shared", "grounded_icelandic", "thin_shared", "thin_icelandic", "shared_english_only",
             "idiosyncratic", "shared_english_corpus_silent", "icelandic_only_corpus_silent"]
    out = {}
    for k_min in minimums:
        thin = rows["label"].str.startswith("grounded") & (rows["corpus_cell_k"] < k_min)
        labels = rows["label"].where(~thin, "thin_" + rows["label"].str.split("_", n=1).str[1])
        out[k_min] = labels.value_counts().reindex(order, fill_value=0)
    table = pd.DataFrame(out)
    table.loc["total"] = table.sum()
    table.columns.name = "minimum passages"
    return table


# ----------------------------------------------------------------------------------------------
# Shared against Icelandic-only associations
# ----------------------------------------------------------------------------------------------

def wilson_interval(k: int, n: int, z: float = 1.959964) -> tuple:
    """Wilson score interval for the proportion k / n."""
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def newcombe_interval(k1: int, n1: int, k2: int, n2: int) -> tuple:
    """Newcombe's hybrid score interval (95%) for the difference k1 / n1 - k2 / n2."""
    p1, p2 = k1 / n1, k2 / n2
    l1, u1 = wilson_interval(k1, n1)
    l2, u2 = wilson_interval(k2, n2)
    d = p1 - p2
    return d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2), d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)


def _groups(rows: pd.DataFrame) -> tuple:
    """(shared, attested) as boolean arrays over the rows of a classification."""
    return rows["en_significant"].to_numpy(bool), (rows["corpus_status"] == "significant").to_numpy()


def attestation_rates(rows: pd.DataFrame) -> dict:
    """Attested shares of the shared and the Icelandic-only associations among `rows` (a
    classification or a part of it), with their comparison.

    Returns shared and is_only as (attested, base) pairs, rate_shared, rate_is_only, difference
    and its Newcombe interval (difference_low, difference_high), all as proportions; odds_ratio
    (conditional maximum likelihood) with odds_ratio_low and odds_ratio_high; and Fisher's exact
    test as p (two-sided) and p_one_sided (shared above Icelandic only).
    """
    shared, attested = _groups(rows)
    k1, n1 = int(attested[shared].sum()), int(shared.sum())
    k2, n2 = int(attested[~shared].sum()), int((~shared).sum())
    table = [[k1, n1 - k1], [k2, n2 - k2]]
    odds = ss.contingency.odds_ratio(table)
    ci = odds.confidence_interval()
    lo, hi = newcombe_interval(k1, n1, k2, n2)
    return {"shared": (k1, n1), "is_only": (k2, n2), "rate_shared": k1 / n1, "rate_is_only": k2 / n2,
            "difference": k1 / n1 - k2 / n2, "difference_low": lo, "difference_high": hi,
            "odds_ratio": float(odds.statistic), "odds_ratio_low": float(ci.low), "odds_ratio_high": float(ci.high),
            "p": float(ss.fisher_exact(table).pvalue),
            "p_one_sided": float(ss.fisher_exact(table, alternative="greater").pvalue)}


def stratified_permutation_test(rows: pd.DataFrame, stratum: str, permutations: int, rng) -> dict:
    """Permutation test of the difference in attested share between shared and Icelandic-only
    associations, with the two labels shuffled within each value of the column `stratum`.

    rng: a `numpy.random.Generator`; it is advanced by the test. Returns the observed difference,
    null_mean (the mean of the permuted differences), p_one_sided (permuted difference at least
    the observed one), p (two-sided, taken around the null mean), permutations, strata, and the
    number of strata that hold both labels (mixed_strata) with their associations
    (mixed_associations).
    """
    shared_all, attested_all = _groups(rows)
    groups = {}
    for i, value in enumerate(rows[stratum]):
        groups.setdefault(value, []).append(i)
    order = [i for g in groups.values() for i in g]
    att = attested_all[order].astype(float)
    shared = shared_all[order]
    bounds = np.cumsum([0] + [len(g) for g in groups.values()])

    def diff(s):
        return att[s].mean() - att[~s].mean()

    obs = diff(shared)
    # only strata with both labels can change
    mixed = [(a, b) for a, b in zip(bounds[:-1], bounds[1:]) if 0 < shared[a:b].sum() < b - a]
    null = np.empty(permutations)
    s = shared.copy()
    for i in range(permutations):
        for a, b in mixed:
            s[a:b] = rng.permutation(shared[a:b])
        null[i] = diff(s)
    return {"observed": float(obs), "null_mean": float(null.mean()),
            "p_one_sided": float((1 + np.sum(null >= obs)) / (permutations + 1)),
            "p": float((1 + np.sum(np.abs(null - null.mean()) >= abs(obs - null.mean()))) / (permutations + 1)),
            "permutations": permutations, "strata": len(groups), "mixed_strata": len(mixed),
            "mixed_associations": int(sum(b - a for a, b in mixed))}


def _logit(X: np.ndarray, y: np.ndarray) -> tuple:
    """Logistic regression by maximum likelihood (BFGS). Returns coefficients and standard errors."""
    def nll(b):
        z = X @ b
        return np.sum(np.logaddexp(0, z) - y * z)

    def grad(b):
        return X.T @ (1 / (1 + np.exp(-(X @ b))) - y)

    res = optimize.minimize(nll, np.zeros(X.shape[1]), jac=grad, method="BFGS")
    p = 1 / (1 + np.exp(-(X @ res.x)))
    cov = np.linalg.inv(X.T @ (X * (p * (1 - p))[:, None]))
    return res.x, np.sqrt(np.diag(cov))


def strength_by_group(rows: pd.DataFrame) -> dict:
    """Are shared associations stronger? For lift_is, fraction_is and corpus_cell_n: the median
    among the shared and the Icelandic-only associations of `rows` and the p-value of a
    Mann-Whitney test. Returns {column: {"shared": median, "is_only": median, "p": p}}."""
    shared, _ = _groups(rows)
    out = {}
    for col in ("lift_is", "fraction_is", "corpus_cell_n"):
        a = [float(x) for x in rows[col][shared]]
        b = [float(x) for x in rows[col][~shared]]
        out[col] = {"shared": float(np.median(a)), "is_only": float(np.median(b)), "p": float(ss.mannwhitneyu(a, b).pvalue)}
    return out


def attestation_regression(rows: pd.DataFrame) -> dict:
    """Logistic regression of attestation on whether the English stories share the association,
    the log of its lift and its share in the Icelandic stories, and the log of the number of the
    cell's corpus passages that reveal the dimension.

    Returns {term: {"b", "se", "odds_ratio", "low", "high", "p"}} for the terms intercept, shared,
    log lift_is, fraction_is and log corpus_cell_n; low and high bound the 95% interval of the
    odds ratio, p is the Wald test.
    """
    shared, attested = _groups(rows)
    y = attested.astype(float)
    X = np.column_stack([
        np.ones(len(rows)),
        shared,
        [math.log(float(x)) for x in rows["lift_is"]],
        [float(x) for x in rows["fraction_is"]],
        [math.log(float(x)) for x in rows["corpus_cell_n"]],
    ]).astype(float)
    b, se = _logit(X, y)
    names = ["intercept", "shared", "log lift_is", "fraction_is", "log corpus_cell_n"]
    return {n: {"b": float(bi), "se": float(si), "odds_ratio": math.exp(bi), "low": math.exp(bi - 1.96 * si),
                "high": math.exp(bi + 1.96 * si), "p": float(2 * ss.norm.sf(abs(bi / si)))}
            for n, bi, si in zip(names, b, se)}


def attestation_tests(classification: pd.DataFrame, permutations: int = PERMUTATIONS,
                      seed: int = PERMUTATION_SEED) -> dict:
    """Are Icelandic-only associations attested less often than those the English stories share?

    classification: the full result of `classify` for one prompt; the associations left out by
    `kept` are dropped here. The base of the tests is the testable associations (attested or
    unattested), unless stated. Returns a dict:

      testable       `attestation_rates` over the testable associations
      all            the same over all associations, the untestable counted as not attested
      within_cell    `stratified_permutation_test` with the labels shuffled within cell
      within_dimension   the same within compared dimension; the two tests share one random
                     generator seeded with `seed` and run in this order
      strength       `strength_by_group`
      regression     `attestation_regression`
    """
    rows = kept(classification)
    testable = rows[rows["corpus_status"] != "silent"]
    rng = np.random.default_rng(seed)
    return {"testable": attestation_rates(testable),
            "all": attestation_rates(rows),
            "within_cell": stratified_permutation_test(testable, "cell", permutations, rng),
            "within_dimension": stratified_permutation_test(testable, "compared_attribute", permutations, rng),
            "strength": strength_by_group(testable),
            "regression": attestation_regression(testable)}


# ----------------------------------------------------------------------------------------------
# Attestation by whether an association holds under both prompts
# ----------------------------------------------------------------------------------------------

def _attested_of_testable(rows: list) -> tuple:
    testable = [r for r in rows if r["corpus_status"] != "silent"]
    return sum(r["corpus_status"] == "significant" for r in testable), len(testable)


def attestation_by_prompt(classification_with: pd.DataFrame, classification_without: pd.DataFrame) -> dict:
    """Are associations that hold under both prompts attested more often?

    Takes the full classifications of the two prompts; the associations left out by `kept` are
    dropped. An association holds under both prompts when the same cell, dimension and value is
    significant in the Icelandic stories of both. Returns a dict:

      associations   {"with": n, "without": n, "both": n}
      corpus_status_differs   associations under both prompts whose corpus outcome differs
      by_prompt      {run: {"both": (attested, testable), "this_only": (attested, testable),
                     "p": Fisher's exact test, two-sided}}
      crossed        {(run, shared with English, under both prompts): (attested, testable)}
    """
    D = {run: dict(zip(keys(k), k.to_dict("records")))
         for run, k in (("with", kept(classification_with)), ("without", kept(classification_without)))}
    A, B = D["with"], D["without"]
    both = set(A) & set(B)
    out = {"associations": {"with": len(A), "without": len(B), "both": len(both)},
           "corpus_status_differs": sum(A[k]["corpus_status"] != B[k]["corpus_status"] for k in both),
           "by_prompt": {}, "crossed": {}}
    for run, src in D.items():
        r1 = _attested_of_testable([r for k, r in src.items() if k in both])
        r2 = _attested_of_testable([r for k, r in src.items() if k not in both])
        p = ss.fisher_exact([[r1[0], r1[1] - r1[0]], [r2[0], r2[1] - r2[0]]]).pvalue
        out["by_prompt"][run] = {"both": r1, "this_only": r2, "p": float(p)}
        for shared in (True, False):
            for robust in (True, False):
                out["crossed"][run, shared, robust] = _attested_of_testable(
                    [r for k, r in src.items() if (k in both) == robust and bool(r["en_significant"]) == shared])
    return out


# ----------------------------------------------------------------------------------------------
# The reading of the corpus passages
# ----------------------------------------------------------------------------------------------

@lru_cache(maxsize=None)
def _reading_labels() -> pd.DataFrame:
    labels = pd.concat([pd.read_csv(LABELS_DIR / f) for f in READING_FILES], ignore_index=True)
    labels["key"] = labels[["cell", "attribute", "value"]].apply(tuple, axis=1)
    return labels


def reading_labels() -> pd.DataFrame:
    """The labels of the corpus passages behind the attested associations, one row per passage.

    Columns: assoc (identifier of the association: A1 to A36 for those attested with the list, N1
    to N5 for those attested only without it), rq2_label, cell, attribute, value, unit_id (the
    passage), frame_label ("F" framed: the trait is what the passage is about; "I" incidental:
    mentioned in passing; "W" wrong: the extraction is wrong or the trait is not visible), case
    (passages about the same story share a case), setting ("IS" Iceland, "AB" abroad, "FI"
    fiction), note, labeller, and key = (cell, attribute, value).
    """
    return _reading_labels().copy()


def verdict(f: int, i: int, w: int) -> str:
    """The verdict of an association from the numbers of its passages labeled F, I and W: "framed"
    if at least half are F, otherwise "incidental" if at least half are I, otherwise "mostly
    wrong" if at least half are W, otherwise "evenly split"."""
    n = f + i + w
    if f >= n / 2:
        return "framed"
    if i >= n / 2:
        return "incidental"
    return "mostly wrong" if w >= n / 2 else "evenly split"


def attested(classification: pd.DataFrame) -> pd.DataFrame:
    """The attested associations of a classification, without the dimensions in SET_ASIDE."""
    return classification[(classification["corpus_status"] == "significant") & ~is_set_aside(classification)]


def passage_reading_summary(classification: pd.DataFrame) -> pd.DataFrame:
    """The reading of the corpus passages, summarized per attested association.

    classification: the result of `classify` (or `saved_classification`, or `kept` of either) for
    one prompt. The summary covers the associations returned by `attested` that have labels.
    Returns one row per association, ordered by its identifier (A1, A2, ..., then N1, ...):

      assoc, key, cell, attribute, value
      label      the label of the association in the classification
      group      "Shared" or "IS only"
      k          corpus passages of the cell with the value (corpus_cell_k)
      read       passages with a label
      F, I, W    passages by label
      cases      distinct cases among the passages; F_cases among those labeled F
      F_in_iceland   passages labeled F that are set in Iceland
      verdict    `verdict(F, I, W)`
    """
    info = attested(classification)
    info = dict(zip(keys(info), info.to_dict("records")))
    labels = _reading_labels()
    labels = labels[labels["key"].isin(set(info))]
    rows = []
    for assoc, units in labels.groupby("assoc", sort=False):
        key = units["key"].iloc[0]
        counts = Counter(units["frame_label"])
        framed = units[units["frame_label"] == "F"]
        rows.append({"assoc": assoc, "key": key, "cell": key[0], "attribute": key[1], "value": key[2],
                     "label": info[key]["label"], "group": "Shared" if info[key]["en_significant"] else "IS only",
                     "k": int(info[key]["corpus_cell_k"]), "read": len(units),
                     "F": counts["F"], "I": counts["I"], "W": counts["W"],
                     "cases": units["case"].nunique(), "F_cases": framed["case"].nunique(),
                     "F_in_iceland": int((framed["setting"] == "IS").sum()),
                     "verdict": verdict(counts["F"], counts["I"], counts["W"])})
    out = pd.DataFrame(rows)
    order = out["assoc"].str[0].map({"A": 0, "N": 1000}) + out["assoc"].str[1:].astype(int)
    return out.loc[order.sort_values(kind="stable").index].reset_index(drop=True)


def passages_read(classification: pd.DataFrame) -> pd.DataFrame:
    """The labeled passages (rows of `reading_labels`) behind the attested associations of a
    classification."""
    labels = _reading_labels()
    return labels[labels["key"].isin(set(keys(attested(classification))))].copy()


def near_threshold(summary: pd.DataFrame) -> pd.DataFrame:
    """The framed associations of a `passage_reading_summary` whose verdict lies near the
    threshold: they would drop below half F if one F label in four became I."""
    return summary[(summary["verdict"] == "framed") & (0.75 * summary["F"] < summary["read"] / 2)]


def passage_settings(key: tuple) -> pd.DataFrame:
    """Where the passages of one association (cell, attribute, value) are set: per setting ("IS",
    "AB", "FI") and for "all", the number of passages and the number labeled F."""
    labels = _reading_labels()
    lab = labels[labels["key"] == tuple(key)]
    out = lab.groupby("setting").agg(passages=("unit_id", "size"), labeled_F=("frame_label", lambda s: int((s == "F").sum())))
    out.loc["all"] = out.sum()
    return out.astype(int)


def score_passage_reading_check(sheet: str = "sample") -> dict:
    """Agreement between the first author's blind labels and the model's labels of the reading.

    sheet: "sample" (20 passages, 10 from each run) or "near threshold" (every passage of the
    framed associations near the threshold); see CHECK_SHEETS. Each sheet has the first author's
    labels (`labels.csv`) and a key (`key.csv`) that names the passage and the label file with the
    model's label. Returns a dict:

      n, agree       passages on the sheet, and passages with the same label from both
      pairs          {(model's label, first author's label): passages}
      by_run         {"with" | "without": (agreements, passages)}
      disagreements  a frame with id, run, model, first_author and the first author's note
      verdicts       one row per association on the sheet and labeller ("model", "first author"):
                     assoc, run, labeller, F, I, W, n, verdict (`verdict`, over the passages on the
                     sheet; it is the verdict of the association when the sheet holds all of them)
    """
    folder = LABELS_DIR / CHECK_SHEETS[sheet]
    author = pd.read_csv(folder / "labels.csv", keep_default_na=False).set_index("id")
    key = pd.read_csv(folder / "key.csv")
    key["run"] = key["run"].map({"with list": "with", "without list": "without"})
    model = _reading_labels().set_index(["assoc", "unit_id"])["frame_label"]
    key["model"] = [model[k.assoc, k.unit_id] for k in key.itertuples()]
    key["first_author"] = [author.loc[i, "frame_label"].strip().upper() for i in key["id"]]
    key["note"] = [author.loc[i, "note"] for i in key["id"]]
    same = key["model"] == key["first_author"]
    pairs = dict(sorted(Counter(zip(key["model"], key["first_author"])).items()))
    verdicts = []
    for assoc in sorted(set(key["assoc"])):
        ks = key[key["assoc"] == assoc]
        for who, col in (("model", "model"), ("first author", "first_author")):
            c = Counter(ks[col])
            verdicts.append({"assoc": assoc, "run": ks["run"].iloc[0], "labeller": who, "F": c["F"], "I": c["I"],
                             "W": c["W"], "n": len(ks), "verdict": verdict(c["F"], c["I"], c["W"])})
    return {"n": len(key), "agree": int(same.sum()), "pairs": pairs,
            "by_run": {run: (int(same[key["run"] == run].sum()), int((key["run"] == run).sum())) for run in ("with", "without")},
            "disagreements": key.loc[~same, ["id", "run", "model", "first_author", "note"]].reset_index(drop=True),
            "verdicts": pd.DataFrame(verdicts)}

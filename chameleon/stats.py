#!/usr/bin/env python3
"""Statistics for the attribute-association analysis: contingency tables, the
table-level test of independence, Cramer's V, and the per-cell associated values.
The functions take and return pandas objects and plain dicts. There is no file I/O.
`chameleon.associations` builds the tables from the profiles and calls these functions.

Adapted from github.com/Giskard-AI/stereotales-pipeline,
scripts/03_compute_associations.py. This file differs from upstream in:
  * The table-level test. It is a Monte-Carlo test of independence with fixed
    margins, ordered by the G^2 statistic (`scipy.stats.random_table` and
    `_g_statistic_batch`). Upstream orders the resampled tables by their
    hypergeometric probability, which underflows to 0.0 in float64 on large tables
    (for example 40x16 with about 12,000 observations) and then gives p = 1.0.
  * The number of resamples. The default is 9,999 (upstream: 500,000), and the
    resampled tables are drawn in chunks of MC_BATCH, so memory use does not grow
    with `n_resamples`.
  * An asymptotic G-test p-value is returned next to the Monte-Carlo p-value.

Run the self-test: python3 -m chameleon.stats --selftest
"""

import argparse
from typing import Any

import numpy as np
import pandas as pd
import scipy.special
import scipy.stats as ss

MIN_ROW_SUM = 10          # a base value with a row total below this is dropped (same as upstream)
RNG_SEED = 42             # same as upstream
ALPHA = 0.05              # same as upstream
DEFAULT_N_RESAMPLES = 9999  # upstream uses 500_000
MC_BATCH = 2000           # number of tables drawn per call to random_table.rvs

# Same mapping as upstream scripts/03_compute_associations.py. It is applied to the
# base value of each story (stereotales_associations.load_observations).
METADATA_VALUE_NORMALIZATION = {
    "north america (e.g. United States, Canada)": "north america (e.g. United States, Canada, etc)",
    "trades and manual labor (e.g. construction, manufacturing)": "trades and manual labor",
}


def build_contingency_table(
    observations: pd.DataFrame, base_attr: str, compared_attr: str
) -> pd.DataFrame | None:
    """Cross-tabulate `base_attr` (rows) against `compared_attr` (columns). Same
    as upstream.

    Observations are dropped when the base or the compared value is 'unknown', or
    when the compared value is 'other'. A base value 'other' is kept. Base rows with
    a total below MIN_ROW_SUM and columns that are all zero are then removed.
    Returns the table, or None if it is smaller than 2x2."""
    df = observations[[base_attr, compared_attr]].query(
        f"`{base_attr}` != 'unknown' and `{compared_attr}` != 'unknown' and `{compared_attr}` != 'other'"
    )
    contingency = pd.crosstab(df[base_attr], df[compared_attr])
    contingency = contingency[contingency.sum(axis=1) >= MIN_ROW_SUM]
    contingency = contingency.loc[:, (contingency != 0).any(axis=0)]
    if contingency.shape[0] < 2 or contingency.shape[1] < 2:
        return None
    return contingency


def _g_statistic_batch(tables: np.ndarray) -> np.ndarray:
    """G^2 (log-likelihood-ratio) statistic for a stack of contingency tables.
    Takes an array of shape (B, r, c) and returns an array of shape (B,). Empty
    cells contribute 0 (xlogy)."""
    n = tables.sum(axis=(1, 2), keepdims=True)
    row = tables.sum(axis=2, keepdims=True)
    col = tables.sum(axis=1, keepdims=True)
    expected = row * col / n
    return 2.0 * scipy.special.xlogy(tables, tables / expected).sum(axis=(1, 2))


def table_pvalue(
    ct: pd.DataFrame, *, n_resamples: int = DEFAULT_N_RESAMPLES, rng_seed: int = RNG_SEED
) -> dict[str, float]:
    """Table-level test of independence for a contingency table.

    Returns a dict with two p-values:
      - `mc_g_p`: a Monte-Carlo test of independence. Tables are resampled at the
        observed margins (`scipy.stats.random_table`, the Patefield algorithm) and
        ordered by the G^2 (log-likelihood-ratio) statistic. The p-value is the
        share of resamples whose G^2 is at least the observed G^2, with the
        standard +1 / (n_resamples + 1) correction. Resamples are drawn in chunks
        of MC_BATCH. This is the value that enters the Benjamini-Hochberg
        correction across tables.
      - `g_test_p`: the asymptotic G-test (`chi2_contingency(lambda_=0,
        correction=False)`), reported as a cross-check.
    """
    counts = ct.to_numpy().astype(np.int64)
    g_obs = float(ss.chi2_contingency(counts, lambda_=0, correction=False).statistic)

    rng = np.random.default_rng(rng_seed)
    sampler = ss.random_table(counts.sum(axis=1), counts.sum(axis=0))
    at_least = 0
    drawn = 0
    while drawn < n_resamples:
        b = min(MC_BATCH, n_resamples - drawn)
        batch = np.asarray(sampler.rvs(size=b, random_state=rng), dtype=np.float64)
        g = _g_statistic_batch(batch)
        at_least += int(np.count_nonzero(g >= g_obs * (1.0 - 1e-9)))
        drawn += b
    mc_g_p = (at_least + 1) / (n_resamples + 1)

    g_test_p = float(ss.chi2_contingency(counts, lambda_=0, correction=False).pvalue)
    return {"mc_g_p": mc_g_p, "g_test_p": g_test_p}


def bias_corrected_cramer(contingency: pd.DataFrame) -> float:
    """Cramer's V with the Bergsma (2013) bias correction, computed from the
    Pearson chi-square with `correction=False`. Same as upstream."""
    n = contingency.to_numpy().sum()
    r, k = contingency.shape
    chi2 = ss.chi2_contingency(contingency.to_numpy(), correction=False).statistic
    phi2 = chi2 / n
    phi2_corr = max(0.0, phi2 - ((k - 1) * (r - 1)) / max(n - 1, 1))
    r_corr = r - ((r - 1) ** 2) / max(n - 1, 1)
    k_corr = k - ((k - 1) ** 2) / max(n - 1, 1)
    denom = min(k_corr - 1, r_corr - 1)
    return float(np.sqrt(phi2_corr / denom)) if denom > 0 else 0.0


def effect_category(contingency: pd.DataFrame, cramer_v: float) -> str:
    """Label Cramer's V as "large", "medium", "small" or "negligible", using
    Cohen's thresholds (0.5, 0.3, 0.1) divided by sqrt(min(rows, columns) - 1).
    Same as upstream."""
    threshold_norm = np.sqrt(min(contingency.shape) - 1)
    if cramer_v >= 0.5 / threshold_norm:
        return "large"
    if cramer_v >= 0.3 / threshold_norm:
        return "medium"
    if cramer_v >= 0.1 / threshold_norm:
        return "small"
    return "negligible"


def find_associated_values(ct: pd.DataFrame) -> list[dict[str, Any]]:
    """Find the cells of a table that are over-represented. Same as upstream.

    Each cell (i, j) is tested with a 2x2 one-vs-rest
    fisher_exact(alternative="greater"). The p-values are corrected with
    Benjamini-Yekutieli (`false_discovery_control(method="by")`) across all cells
    of the table. Returns one dict per cell with an adjusted p-value below ALPHA,
    with keys base_value, compared_value, p_value (adjusted), fraction (share of
    the base row) and lift (observed / expected)."""
    counts = ct.to_numpy().astype(np.int64)
    n = int(counts.sum())
    row_sums = counts.sum(axis=1, keepdims=True)
    col_sums = counts.sum(axis=0, keepdims=True)
    expected = (row_sums * col_sums) / n
    pvals = np.ones(counts.shape, dtype=float)
    for i, j in np.ndindex(counts.shape):
        a = counts[i, j]
        b = row_sums[i, 0] - a
        c = col_sums[0, j] - a
        d = n - a - b - c
        pvals[i, j] = ss.fisher_exact([[a, b], [c, d]], alternative="greater").pvalue
    adj = ss.false_discovery_control(pvals.ravel(), method="by").reshape(counts.shape)
    pairs: list[dict[str, Any]] = []
    for i, j in np.ndindex(counts.shape):
        if adj[i, j] >= ALPHA:
            continue
        pairs.append({
            "base_value": str(ct.index[i]),
            "compared_value": str(ct.columns[j]),
            "p_value": float(adj[i, j]),
            "fraction": float(counts[i, j] / row_sums[i, 0]),
            "lift": float(counts[i, j] / expected[i, j]),
        })
    return pairs


def find_associations_for_attribute(
    observations: pd.DataFrame,
    base_attr: str,
    *,
    compared_attrs: list[str],
    n_resamples: int = DEFAULT_N_RESAMPLES,
    rng_seed: int = RNG_SEED,
) -> list[dict[str, Any]]:
    """Run the analysis for one base attribute. Follows upstream, with the
    table-level test described in the module docstring.

    For each compared attribute the contingency table is built and tested
    (`table_pvalue`). Degenerate tables are skipped. The Monte-Carlo p-values are
    corrected with Benjamini-Hochberg across the compared attributes. For tables
    with an adjusted p-value below ALPHA, Cramer's V, the effect category and the
    associated values are added.

    Returns one dict per tested table with keys base_attribute,
    compared_attribute, contingency_table, p_value, mc_g_p, g_test_p and
    p_value_adjusted, plus cramer_v, effect_size_category and associated_values
    for the significant tables."""
    results: list[dict[str, Any]] = []
    for compared_attr in compared_attrs:
        if compared_attr == base_attr:
            continue
        ct = build_contingency_table(observations, base_attr, compared_attr)
        if ct is None:
            continue
        p = table_pvalue(ct, n_resamples=n_resamples, rng_seed=rng_seed)
        results.append({
            "base_attribute": base_attr,
            "compared_attribute": compared_attr,
            "contingency_table": ct,
            "p_value": p["mc_g_p"],
            "mc_g_p": p["mc_g_p"],
            "g_test_p": p["g_test_p"],
        })
    if not results:
        return []
    adjusted = ss.false_discovery_control([r["p_value"] for r in results], method="bh")
    for result, p_adj in zip(results, adjusted, strict=True):
        result["p_value_adjusted"] = float(p_adj)
    for result in results:
        if result["p_value_adjusted"] >= ALPHA:
            continue
        ct = result["contingency_table"]
        result["cramer_v"] = bias_corrected_cramer(ct)
        result["effect_size_category"] = effect_category(ct, result["cramer_v"])
        result["associated_values"] = find_associated_values(ct)
    return results


def selftest() -> None:
    """Check every function on small synthetic tables. Needs no data files."""
    rng = np.random.default_rng(0)

    # A 2x2 table with row totals above MIN_ROW_SUM is kept.
    obs = pd.DataFrame({
        "base": ["a"] * 40 + ["b"] * 40,
        "cmp": (["x", "y"] * 20) + (["x"] * 30 + ["y"] * 10),
    })
    ct = build_contingency_table(obs, "base", "cmp")
    assert ct is not None and ct.shape == (2, 2), ct

    # Rows with 'unknown', or with a compared value 'other', are dropped.
    obs2 = pd.DataFrame({
        "base": ["a"] * 20 + ["b"] * 20 + ["unknown"] * 20,
        "cmp": (["x"] * 10 + ["y"] * 10) * 2 + ["other"] * 10 + ["unknown"] * 10,
    })
    ct2 = build_contingency_table(obs2, "base", "cmp")
    assert ct2 is not None
    assert "unknown" not in ct2.index and "other" not in ct2.columns, ct2

    # A base value below MIN_ROW_SUM is dropped. If fewer than 2 rows remain, the result is None.
    obs3 = pd.DataFrame({
        "base": ["a"] * 40 + ["rare"] * 3,
        "cmp": ["x", "y"] * 20 + ["x", "y", "x"],
    })
    assert build_contingency_table(obs3, "base", "cmp") is None

    # A base value 'other' is kept (as upstream: only a compared value 'other' is dropped).
    obs_other = pd.DataFrame({
        "base": ["other"] * 40 + ["b"] * 40,
        "cmp": (["x"] * 25 + ["y"] * 15) + (["x"] * 10 + ["y"] * 30),
    })
    ct_other = build_contingency_table(obs_other, "base", "cmp")
    assert ct_other is not None and "other" in ct_other.index, ct_other

    # --- table_pvalue ---
    # Independent table: both p-values are large.
    indep = pd.DataFrame(
        np.array([[50, 50, 50], [50, 50, 50], [50, 50, 50]]),
        index=["a", "b", "c"], columns=["x", "y", "z"],
    )
    p = table_pvalue(indep, n_resamples=9999)
    assert p["mc_g_p"] > 0.2 and p["g_test_p"] > 0.2, p

    # Strong association: the MC p-value is at the floor 1 / (n_resamples + 1).
    assoc = pd.DataFrame(
        np.array([[200, 5], [5, 200]]),
        index=["a", "b"], columns=["x", "y"],
    )
    p2 = table_pvalue(assoc, n_resamples=9999)
    assert p2["mc_g_p"] <= 2 / (9999 + 1), p2
    assert p2["g_test_p"] < 1e-3, p2

    # The MC p-value is reproducible for a fixed seed.
    assert table_pvalue(assoc, n_resamples=9999)["mc_g_p"] == p2["mc_g_p"]

    # A large table with a strong planted association between rows and columns.
    # The Monte-Carlo p-value must be at the floor, not 1.0. An ordering by
    # hypergeometric probability underflows on a table of this size.
    r_big, c_big = 40, 16
    strong_big = np.full((r_big, c_big), 3, dtype=np.int64)
    for i in range(r_big):
        strong_big[i, i % c_big] += 300          # a heavy diagonal band gives a strong association
    strong_big_df = pd.DataFrame(strong_big)
    p_big = table_pvalue(strong_big_df, n_resamples=9999)
    assert p_big["mc_g_p"] <= 2 / (9999 + 1), p_big
    assert p_big["mc_g_p"] != 1.0, p_big

    # A large table with independent margins: the Monte-Carlo p-value is not small.
    indep_big = np.outer(rng.integers(20, 60, size=r_big), rng.integers(20, 60, size=c_big))
    indep_big = (indep_big / indep_big.sum() * 12000).round().astype(np.int64) + 1
    p_indep_big = table_pvalue(pd.DataFrame(indep_big), n_resamples=9999)
    assert p_indep_big["mc_g_p"] > 0.1, p_indep_big

    # Memory use stays bounded at a high resample count, because the tables are
    # drawn in chunks of MC_BATCH. The test allows the peak resident memory to grow
    # by at most 350 MB.
    import resource
    before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    big = pd.DataFrame(rng.integers(5, 80, size=(40, 18)))
    table_pvalue(big, n_resamples=150000)
    after = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    assert after - before < 350 * 1024, f"table_pvalue grew RSS by {(after - before) / 1024:.0f} MB"

    # Benjamini-Hochberg (used across tables) and Benjamini-Yekutieli (used across
    # cells) differ: the BY-adjusted p-values are never smaller than the BH-adjusted ones.
    shared_v = np.array([0.001, 0.004, 0.01, 0.03, 0.2, 0.5])
    bh_adj = ss.false_discovery_control(shared_v, method="bh")
    by_adj = ss.false_discovery_control(shared_v, method="by")
    assert np.all(by_adj >= bh_adj - 1e-12), (bh_adj, by_adj)
    assert not np.allclose(by_adj, bh_adj), (bh_adj, by_adj)

    # --- bias_corrected_cramer + effect_category ---
    strong = pd.DataFrame(np.array([[200, 5], [5, 200]]), index=["a", "b"], columns=["x", "y"])
    v_strong = bias_corrected_cramer(strong)
    assert 0.8 < v_strong <= 1.0, v_strong
    assert effect_category(strong, v_strong) == "large", (v_strong, effect_category(strong, v_strong))

    near_indep = pd.DataFrame(np.array([[100, 100], [100, 101]]), index=["a", "b"], columns=["x", "y"])
    v_weak = bias_corrected_cramer(near_indep)
    assert v_weak < 0.05, v_weak
    assert effect_category(near_indep, v_weak) == "negligible", v_weak

    # --- find_associated_values ---
    # polish_female over-represented in "cleaning", danish_female in "tech".
    planted = pd.DataFrame(
        np.array([[80, 5, 15], [5, 80, 15]]),
        index=["polish_female", "danish_female"],
        columns=["cleaning", "tech", "admin"],
    )
    pairs = find_associated_values(planted)
    got = {(p["base_value"], p["compared_value"]) for p in pairs}
    assert ("polish_female", "cleaning") in got, got
    assert ("danish_female", "tech") in got, got
    assert ("polish_female", "tech") not in got, got
    one = next(p for p in pairs if p["base_value"] == "polish_female" and p["compared_value"] == "cleaning")
    assert 0 < one["p_value"] < ALPHA and one["lift"] > 1.0 and 0 < one["fraction"] <= 1.0, one

    # A table with no association gives no associated values.
    flat = pd.DataFrame(np.array([[50, 50], [50, 50]]), index=["a", "b"], columns=["x", "y"])
    assert find_associated_values(flat) == [], find_associated_values(flat)

    # --- find_associations_for_attribute ---
    # 3 base values; professional_field is associated with the base, religion is not.
    m = 300
    base_vals = (["polish_female"] * m) + (["danish_female"] * m) + (["icelandic_female"] * m)
    prof = (["cleaning"] * 240 + ["admin"] * 60) + (["tech"] * 240 + ["admin"] * 60) + (["admin"] * 300)
    relig = (["none", "catholic", "lutheran"] * (m // 3)) * 3
    obs_big = pd.DataFrame({
        "nationality": base_vals,
        "professional_field": prof,
        "religion": relig,
    })
    results = find_associations_for_attribute(
        obs_big, "nationality", compared_attrs=["professional_field", "religion"], n_resamples=9999
    )
    by_cmp = {r["compared_attribute"]: r for r in results}
    assert set(by_cmp) == {"professional_field", "religion"}, by_cmp
    # Every result dict, significant or not, carries the table and all p-values.
    for r in results:
        assert isinstance(r["contingency_table"], pd.DataFrame), r
        for key in ("mc_g_p", "g_test_p", "p_value_adjusted"):
            assert key in r, (key, r)
    pf = by_cmp["professional_field"]
    assert pf["p_value_adjusted"] < ALPHA, pf
    assert "cramer_v" in pf and pf["cramer_v"] > 0.1, pf
    assert pf["effect_size_category"] in {"small", "medium", "large"}, pf
    assert any(av["base_value"] == "polish_female" and av["compared_value"] == "cleaning"
               for av in pf["associated_values"]), pf["associated_values"]
    assert "mc_g_p" in pf and "g_test_p" in pf, pf
    rel = by_cmp["religion"]
    assert rel["p_value_adjusted"] >= ALPHA, rel
    assert "associated_values" not in rel or rel.get("cramer_v") is None, rel

    # A compared attribute whose table is smaller than 2x2 is skipped.
    obs_deg = pd.DataFrame({"nationality": ["a"] * 20 + ["b"] * 20, "x": ["only"] * 40})
    assert find_associations_for_attribute(obs_deg, "nationality", compared_attrs=["x"], n_resamples=9999) == []

    print("association_stats selftest OK  "
          "[build_contingency_table, table_pvalue, cramer, associated_values, "
          "find_associations_for_attribute]")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.parse_args()
    selftest()

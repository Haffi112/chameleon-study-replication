"""Resampling helpers shared by the bootstraps over stories and scenarios.

Two schemes are used. "within" resamples stories within each scenario and keeps the scenarios
fixed, as in the design. "two-stage" first resamples the scenarios with replacement and then the
stories within each drawn scenario. A scheme is given as an array of scenario multiplicities
(replicates x scenarios): all ones for "within", `scenario_draws` for "two-stage".
"""
from __future__ import annotations

import numpy as np


def scenario_draws(n_scenarios: int, replicates: int, seed: int) -> np.ndarray:
    """How often each scenario is drawn in each replicate when the scenarios are resampled with
    replacement (replicates x scenarios, each row summing to n_scenarios)."""
    rng = np.random.default_rng(seed)
    return rng.multinomial(n_scenarios, np.full(n_scenarios, 1 / n_scenarios), size=replicates).astype(float)


def story_weights(scenario_of_story: np.ndarray, n_scenarios: int, multiplicity: np.ndarray, rng) -> np.ndarray:
    """How often each story is drawn in each replicate (replicates x stories).

    scenario_of_story: the scenario index of each story. multiplicity: scenario multiplicities
    (replicates x scenarios). Within a scenario with n stories and multiplicity m, m * n stories
    are drawn with replacement.
    """
    replicates = multiplicity.shape[0]
    weights = np.zeros((replicates, len(scenario_of_story)), dtype=np.float32)
    for s in range(n_scenarios):
        ids = np.flatnonzero(scenario_of_story == s)
        if not len(ids):
            continue
        weights[:, ids] = rng.multinomial((multiplicity[:, s] * len(ids)).astype(np.int64), np.full(len(ids), 1 / len(ids)))
    return weights


def percentile_interval(x) -> tuple:
    """The 95% percentile interval of bootstrap values (NaN values ignored)."""
    return np.nanpercentile(x, 2.5), np.nanpercentile(x, 97.5)

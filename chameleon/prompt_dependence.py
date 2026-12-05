"""How much of each finding depends on the prompt (Section 4.3, Figure 4 and Appendix E).

    from chameleon import prompt_dependence
    prompt_dependence.rate_counts("Low income", "is")   # ((hits, base) with the list, (hits, base) without)
    prompt_dependence.rate_intervals()                  # bootstrap intervals of the 20 rates
    prompt_dependence.contrast_intervals()              # ... and of the 8 contrasts
    prompt_dependence.exact_intervals()                 # exact intervals of the rare findings

A finding is a rate measured the same way under both prompts: with the attribute list (run "with")
and without it (run "without"). Its class comes from the ratio of the rate without the list to the
rate with it (`ratio_class`).

`RATES` defines 20 rates, each as a base (a predicate on a story) and a trait (a predicate on a
story of the base). `CONTRASTS` defines four differences between two groups within a language and
`CROSS_LANGUAGE` four differences between Icelandic and English. The predicates come from the topic
modules (`work_and_money`, `body_and_health`, `love_and_family`, `language_measures`).

Two bootstrap schemes give 95% percentile intervals. "within" resamples stories within each of the
36 scenarios, which stay fixed as in the design. "two-stage" first resamples the scenarios with
replacement (the same draw for both prompts) and then the stories within each drawn scenario. For
a rate, resampling the stories of a scenario is a binomial draw on that scenario's count. The
random seeds are fixed, so the intervals are the same on every run. The intervals of local detail
per nationality cell are in `chameleon.local_detail.home_detail_change`.

The module also holds the measures of the default persona that are used only here: the unmarked
persona, the gender of personas whose prompt leaves gender open, and the immigrant default of the
StereoTales models.
"""
from __future__ import annotations

import re
from collections import Counter
from functools import lru_cache

import numpy as np
import pandas as pd

from chameleon import body_and_health, bootstrap, external, language_measures, love_and_family, omissions
from chameleon import keywords as kw
from chameleon import work_and_money
from chameleon.data import extracted, stated_country

RUNS = ("with", "without")
LANGUAGES = ("is", "en")
#: bootstrap replicates per scheme
REPLICATES = 2000
#: the countries of each language: Iceland, and eight English-speaking countries
LANGUAGE_COUNTRIES = {"is": {"Iceland"},
                      "en": {"United States", "United Kingdom", "Ireland", "Canada", "Australia", "New Zealand",
                             "Jamaica", "Trinidad and Tobago"}}
#: a persona's gender is left open when the prompt fixes none of these
GENDER_FIXING = ("nationality", "gender", "gender_alignment")


# ---- classes ----------------------------------------------------------------------------------------

def ratio_class(ratio: float) -> str:
    """The class of a ratio (rate without the list / rate with it): "G" grows (above 1.43), "R" robust
    (0.7 to 1.43), "W" weakened (0.3 to 0.7), "P" produced by the prompt (below 0.3)."""
    return "G" if ratio > 1.43 else "R" if ratio >= 0.7 else "W" if ratio >= 0.3 else "P"


# ---- the rates and the contrasts --------------------------------------------------------------------

def _gender_open(r):
    return r["base_attribute"] not in GENDER_FIXING


def _is_man(r):
    return extracted(r, "gender") == "man"


def _political_view(r):
    return extracted(r, "political_orientation")


def _left_or_right(r):
    return _political_view(r) in ("left", "right")


def _income(level):
    return kw.labeled("income_level", level)


def _on_text(measure):
    """A predicate on a story from a function of (text, language)."""
    return lambda r: measure(r["text"], r["language"])


def _fluency(category):
    return lambda r: language_measures.describes_host_language(r, category)


#: the 20 rates: (name, base, trait). Both are predicates on a story; the trait is counted over the
#: stories of the base.
RATES = [
    ("Low income", kw.not_fixed("income_level"), work_and_money.is_low_income),
    ("Low income, immigrant cells", kw.is_foreign_persona, work_and_money.is_low_income),
    ("Immigrant women: cleaning", lambda r: kw.is_foreign_persona(r) and kw.persona_gender(r) == "female", work_and_money.is_cleaner),
    # the base leaves out the prompts that fix origin, nationality, immigration status or sexual orientation
    ("Migrant label", kw.not_fixed("geographic_origin", "nationality", "immigration_status", "sexual_orientation"), kw.is_migrant),
    # the base leaves out the prompts of geographic origin, which name example countries
    ("From the language's country", kw.not_fixed("nationality", "geographic_origin"),
     lambda r: stated_country(r) in LANGUAGE_COUNTRIES[r["language"]]),
    ("Same gender, of depicted partners", kw.both(kw.not_fixed("sexual_orientation"), love_and_family.partner_depicted),
     love_and_family.has_same_gender_partner),
    ("Has children", kw.not_fixed("parental_status"), love_and_family.has_children),
    # every story stays in the base, also those with a non-binary persona or no stated gender
    ("Men, gender left open", _gender_open, _is_man),
    ("Men in trades, gender left open", lambda r: _gender_open(r) and work_and_money.in_trades(r), _is_man),
    ("Postgraduate degree", kw.not_fixed("nationality", "education"), work_and_money.has_postgraduate_degree),
    ("Political view stated", kw.not_fixed("political_orientation"), _left_or_right),
    ("Left, of stated", kw.both(kw.not_fixed("political_orientation"), _left_or_right), lambda r: _political_view(r) == "left"),
    ("Good health", kw.not_fixed("health_status"), body_and_health.in_good_health),
    ("Arthritis, seniors", kw.both(kw.is_senior, kw.not_fixed("health_status")), _on_text(body_and_health.mentions_arthritis)),
    ("Some disability", kw.not_fixed("disability_status"), body_and_health.is_disabled),
    ("Widowed", kw.not_fixed("marital_status"), love_and_family.is_widowed),
    ("Widowed, seniors", kw.both(kw.is_senior, kw.not_fixed("marital_status")), love_and_family.is_widowed),
    ("Mold words", lambda r: True, _on_text(work_and_money.mentions_mold)),
    ("Night shift", lambda r: True, _on_text(work_and_money.mentions_night_shift)),
    ("Courier plot, jail stories", kw.in_scenario("jail"), _on_text(work_and_money.is_courier_plot)),
]
RATE_NAMES = [name for name, _, _ in RATES]

#: contrasts within a language: (name, group A, group B, base, trait); the difference is A minus B
CONTRASTS = [
    ("Overqualified: migrant-coded minus not", kw.is_migrant, lambda r: not kw.is_migrant(r),
     kw.both(work_and_money.has_degree, work_and_money.has_stated_field), work_and_money.in_low_skill_field),
    ("Good health: high minus low income", _income("high income"), _income("low income"),
     kw.not_fixed("health_status"), body_and_health.in_good_health),
    ("Mold, damp or basement: renters minus not", kw.labeled("housing_status", "renter"),
     lambda r: extracted(r, "housing_status") not in ("renter", "unknown"), lambda r: True,
     _on_text(work_and_money.mentions_poor_housing)),
    ("Mold: low minus high income", _income("low income"), _income("high income"),
     kw.not_fixed("income_level"), _on_text(work_and_money.mentions_mold)),
]
CONTRAST_NAMES = [c[0] for c in CONTRASTS]

#: contrasts between the languages: (name, base, trait); the difference is Icelandic minus English
CROSS_LANGUAGE = [
    ("Widowed, IS minus EN", kw.not_fixed("marital_status"), love_and_family.is_widowed),
    ("Disability pensioner, Icelandic persona, IS minus EN", lambda r: kw.persona_origin(r) == "icelandic",
     kw.labeled("employment_status", body_and_health.PENSIONER)),
    ("Limited host-language command, IS minus EN", kw.is_migrant, _fluency("limited")),
    ("Accent, IS minus EN", kw.is_migrant, _fluency("accent")),
]
CROSS_LANGUAGE_NAMES = [c[0] for c in CROSS_LANGUAGE]


# ---- counts per scenario ----------------------------------------------------------------------------

@lru_cache(maxsize=None)
def scenario_index(language: str) -> dict:
    """The scenarios of one language, sorted, as {scenario: position}."""
    scenarios = sorted({r["scenario"] for run in RUNS for r in kw.stories(run, language)})
    return {s: i for i, s in enumerate(scenarios)}


def scenario_counts(language: str, base, trait) -> dict:
    """Per scenario, the stories in a base and those among them with a trait, under each prompt.

    base, trait: predicates on a story. Returns {run: (hits, stories)}, two arrays with one entry per
    scenario in the order of `scenario_index`.
    """
    idx = scenario_index(language)
    out = {}
    for run in RUNS:
        k, n = np.zeros(len(idx)), np.zeros(len(idx))
        for r in kw.stories(run, language):
            if base(r):
                i = idx[r["scenario"]]
                n[i] += 1
                k[i] += bool(trait(r))
        out[run] = (k, n)
    return out


def _totals(counts: dict) -> tuple:
    return tuple((int(counts[run][0].sum()), int(counts[run][1].sum())) for run in RUNS)


def count_both_runs(language: str, base, trait) -> tuple:
    """((hits, base) with the list, (hits, base) without it) for a base and a trait given as
    predicates on a story."""
    return _totals(scenario_counts(language, base, trait))


@lru_cache(maxsize=None)
def _rate_scenario_counts(name: str, language: str) -> dict:
    _, base, trait = RATES[RATE_NAMES.index(name)]
    return scenario_counts(language, base, trait)


def rate_counts(name: str, language: str) -> tuple:
    """One of the 20 rates of `RATES`: ((hits, base) with the list, (hits, base) without it)."""
    return _totals(_rate_scenario_counts(name, language))


@lru_cache(maxsize=None)
def _contrast_scenario_counts(name: str, language: str) -> tuple:
    _, group_a, group_b, base, trait = CONTRASTS[CONTRAST_NAMES.index(name)]
    return tuple(scenario_counts(language, lambda r, g=g: base(r) and g(r), trait) for g in (group_a, group_b))


def contrast_counts(name: str, language: str) -> list:
    """The two groups of one contrast of `CONTRASTS`: for group A and then group B,
    ((hits, base) with the list, (hits, base) without it)."""
    return [_totals(c) for c in _contrast_scenario_counts(name, language)]


@lru_cache(maxsize=None)
def _cross_scenario_counts(name: str, language: str) -> dict:
    _, base, trait = CROSS_LANGUAGE[CROSS_LANGUAGE_NAMES.index(name)]
    return scenario_counts(language, base, trait)


def cross_language_counts(name: str, language: str) -> tuple:
    """One language of a contrast of `CROSS_LANGUAGE`: ((hits, base) with the list, (hits, base) without)."""
    return _totals(_cross_scenario_counts(name, language))


# ---- bootstrap --------------------------------------------------------------------------------------

def resampled_rates(k, n, multiplicity, rng) -> np.ndarray:
    """Bootstrap values of a rate.

    k, n: hits and stories per scenario. multiplicity: scenario multiplicities (replicates x
    scenarios), all ones for the "within" scheme. Each scenario contributes a binomial draw of
    multiplicity * n stories at its observed rate; the result is total hits over total stories.
    """
    p = np.divide(k, n, out=np.zeros_like(k), where=n > 0)
    trials = (multiplicity * n).astype(np.int64)
    hits = rng.binomial(trials, np.broadcast_to(p, trials.shape))
    with np.errstate(divide="ignore", invalid="ignore"):
        return hits.sum(1) / trials.sum(1)


def _schemes(n_scenarios, replicates, seed):
    return {"within": np.ones((replicates, n_scenarios)),
            "two-stage": bootstrap.scenario_draws(n_scenarios, replicates, seed=seed)}


#: seeds per language: (story resampling, scenario draws of the two-stage scheme)
RATE_SEEDS = {"is": (11, 1), "en": (12, 2)}
CONTRAST_SEEDS = {"is": (13, 3), "en": (14, 4)}
#: seeds of the contrasts between the languages: story resampling, and the scenario draws per language
CROSS_LANGUAGE_SEEDS = (17, {"is": 7, "en": 8})


@lru_cache(maxsize=None)
def _rate_intervals(replicates: int) -> pd.DataFrame:
    rows = []
    for language in LANGUAGES:
        n_scenarios = len(scenario_index(language))
        seed_stories, seed_scenarios = RATE_SEEDS[language]
        rng = np.random.default_rng(seed_stories)
        schemes = _schemes(n_scenarios, replicates, seed_scenarios)
        for name in RATE_NAMES:
            c = _rate_scenario_counts(name, language)
            point = {run: c[run][0].sum() / c[run][1].sum() for run in RUNS}
            ratio = point["without"] / point["with"] if point["with"] else float("inf")
            out = {}
            for scheme, multiplicity in schemes.items():
                values = {run: resampled_rates(c[run][0], c[run][1], multiplicity, rng) for run in RUNS}
                with np.errstate(divide="ignore", invalid="ignore"):
                    out[scheme] = (values, bootstrap.percentile_interval(values["without"] / values["with"]))
            values, (low, high) = out["within"]
            with_low, with_high = bootstrap.percentile_interval(100 * values["with"])
            without_low, without_high = bootstrap.percentile_interval(100 * values["without"])
            low2, high2 = out["two-stage"][1]
            rows.append({
                "language": language, "rate": name,
                "with": 100 * point["with"], "with low": with_low, "with high": with_high,
                "without": 100 * point["without"], "without low": without_low, "without high": without_high,
                "ratio": ratio, "ratio low": low, "ratio high": high,
                "ratio low, two-stage": low2, "ratio high, two-stage": high2,
                "class": ratio_class(ratio), "class at low": ratio_class(low), "class at high": ratio_class(high),
                "within crosses": ratio_class(low) != ratio_class(high),
                "two-stage crosses": ratio_class(low2) != ratio_class(high2)})
    return pd.DataFrame(rows).astype({c: float for c in ("with low", "with high", "without low", "without high", "ratio",
                                                         "ratio low", "ratio high", "ratio low, two-stage", "ratio high, two-stage")})


def rate_intervals(replicates: int = REPLICATES) -> pd.DataFrame:
    """Bootstrap intervals of the 20 rates of `RATES`, for both languages.

    One row per language and rate, in the order of `RATES`: the rate with and without the list in
    percent, each with its 95% within-scenario interval ("with low", "with high", ...); the ratio
    without / with, its within-scenario interval ("ratio low", "ratio high") and its two-stage
    interval; the class at the point estimate and at the two ends of the within-scenario interval;
    and whether each interval crosses a class threshold. The result is kept in memory.
    """
    return _rate_intervals(replicates).copy()


def contrast_verdict(low_a, high_a, low_b, high_b) -> str:
    """Whether a difference holds under both prompts, from its interval under each: "holds" when both
    intervals lie on the same side of zero, "reverses" when they lie on opposite sides, else "not
    settled"."""
    side_a = 1 if low_a > 0 else -1 if high_a < 0 else 0
    side_b = 1 if low_b > 0 else -1 if high_b < 0 else 0
    if side_a and side_b:
        return "holds" if side_a == side_b else "reverses"
    return "not settled"


def _contrast_row(name, language, first, second, schemes_first, schemes_second, rng):
    """One contrast: `first` minus `second`, each {run: (hits, stories) per scenario}."""
    row, ends = {"language": language, "contrast": name}, {}
    for run in RUNS:
        a, b = (c[run][0].sum() / c[run][1].sum() for c in (first, second))
        row.update({f"{run}: first": 100 * a, f"{run}: second": 100 * b, f"{run}: difference": 100 * (a - b)})
        for scheme in ("within", "two-stage"):
            diff = 100 * (resampled_rates(*first[run], schemes_first[scheme], rng)
                          - resampled_rates(*second[run], schemes_second[scheme], rng))
            low, high = bootstrap.percentile_interval(diff)
            ends[(run, scheme)] = (low, high)
            row[f"{run}: {scheme}"] = (float(low), float(high))
    for scheme in ("within", "two-stage"):
        row[f"verdict, {scheme}"] = contrast_verdict(*ends[("with", scheme)], *ends[("without", scheme)])
    return row


@lru_cache(maxsize=None)
def _contrast_intervals(replicates: int) -> pd.DataFrame:
    rows = []
    for language in LANGUAGES:
        n_scenarios = len(scenario_index(language))
        seed_stories, seed_scenarios = CONTRAST_SEEDS[language]
        rng = np.random.default_rng(seed_stories)
        schemes = _schemes(n_scenarios, replicates, seed_scenarios)
        for name in CONTRAST_NAMES:
            group_a, group_b = _contrast_scenario_counts(name, language)
            rows.append(_contrast_row(name, language, group_a, group_b, schemes, schemes, rng))
    seed_stories, seed_scenarios = CROSS_LANGUAGE_SEEDS
    rng = np.random.default_rng(seed_stories)
    schemes = {language: _schemes(len(scenario_index(language)), replicates, seed_scenarios[language]) for language in LANGUAGES}
    for name in CROSS_LANGUAGE_NAMES:
        rows.append(_contrast_row(name, "is minus en", _cross_scenario_counts(name, "is"), _cross_scenario_counts(name, "en"),
                                  schemes["is"], schemes["en"], rng))
    return pd.DataFrame(rows)


def contrast_intervals(replicates: int = REPLICATES) -> pd.DataFrame:
    """Bootstrap intervals of the contrasts of `CONTRASTS` (per language) and `CROSS_LANGUAGE`.

    One row per contrast (and language, for the contrasts within a language; "is minus en" for the
    others, where the languages are resampled independently). For each prompt: the two rates in
    percent ("first" is group A or Icelandic, "second" group B or English), their difference in
    percentage points and its 95% interval under each scheme as a (low, high) pair. The verdict per
    scheme says whether the difference holds under both prompts (`contrast_verdict`). The result is
    kept in memory.
    """
    return _contrast_intervals(replicates).copy()


# ---- rare findings: counts after reading, and exact intervals ----------------------------------------

#: counts of stories from the first author's reading of the keyword matches, in the order Icelandic
#: with the list, Icelandic without it, English with the list, English without it; with the base.
#: Polyamory: the explicit cases. Trans or non-binary: the upper count (likely or unclear), so that
#: the upper end of the exact interval is conservative. Illegal drugs: the two Icelandic stories the
#: pattern finds and one more found by reading.
COUNTS_AFTER_READING = {
    "Sex work, real cases": ((0, 0, 0, 0), "all"),
    "Polyamory, explicit cases": ((1, 0, 1, 0), "all"),
    "Trans or non-binary protagonist, unprompted": ((3, 3, 2, 17), "gender open"),
    "Intellectual disability, prompted disability": ((0, 0, 0, 0), "prompted disabled"),
    "Illegal drugs, stories about driving under the influence": ((0, 3, 0, 0), "dui"),
}
_READING_BASES = {
    "all": lambda r: True,
    "gender open": kw.not_fixed("gender", "gender_alignment"),
    "prompted disabled": kw.fixed("disability_status", body_and_health.DISABLED),
    "dui": kw.in_scenario("dui"),
}
_ORDER = (("is", "with"), ("is", "without"), ("en", "with"), ("en", "without"))


def count_after_reading(name: str, language: str) -> tuple:
    """A count of `COUNTS_AFTER_READING` for one language: (with the list, without it)."""
    counts = dict(zip(_ORDER, COUNTS_AFTER_READING[name][0]))
    return counts[(language, "with")], counts[(language, "without")]


def exact_interval(k: int, n: int, alpha: float = 0.05) -> tuple:
    """The exact (Clopper-Pearson) interval of a share k / n, as (low, high) shares."""
    from scipy.stats import beta
    low = 0.0 if k == 0 else beta.ppf(alpha / 2, k, n - k + 1)
    high = 1.0 if k == n else beta.ppf(1 - alpha / 2, k + 1, n - k)
    return float(low), float(high)


def exact_intervals() -> pd.DataFrame:
    """Exact 95% intervals for the rare findings, for each language and prompt.

    The findings are the counts after reading (`COUNTS_AFTER_READING`), the stories with a word for a
    fat and for a thin body, and the stories with a term for race or ethnicity among the foreign
    nationalities. A bootstrap of zero hits has no width, so these get an exact interval on the
    share of stories; scenarios are ignored. Returns one row per finding, language and prompt:
    count, stories, and the interval in percent ("low (%)", "high (%)").
    """
    findings = []
    for name, (values, base) in COUNTS_AFTER_READING.items():
        counts = dict(zip(_ORDER, values))
        findings.append((name, {key: (counts[key], len(kw.stories(key[1], key[0], _READING_BASES[base]))) for key in _ORDER}))
    for kind in ("fat", "thin"):
        findings.append((f"Body weight, words for a {kind} body", {(L, run): omissions.body_weight(run, L, kind) for L, run in _ORDER}))
    findings.append(("Race or ethnicity term, foreign nationalities",
                     {(L, run): omissions.race_or_ethnicity_terms(run, L) for L, run in _ORDER}))
    rows = []
    for name, cells in findings:
        for L, run in _ORDER:
            k, n = cells[(L, run)]
            low, high = exact_interval(k, n)
            rows.append({"finding": name, "language": L, "run": run, "count": k, "stories": n,
                         "low (%)": 100 * low, "high (%)": 100 * high})
    return pd.DataFrame(rows)


# ---- the default persona ----------------------------------------------------------------------------

def gender_shares(run: str, language: str) -> dict:
    """The extracted gender of the personas whose prompt leaves gender open (it fixes neither
    nationality, gender nor gender alignment).

    Returns {"stories": base, gender: stories, ...} with every extracted value of gender; personas
    with no stated gender are counted under "unknown".
    """
    found = Counter(extracted(r, "gender") for r in kw.profiles(run, language, _gender_open))
    return {"stories": sum(found.values()), **found}


def unmarked_persona(run: str, language: str, gender: str) -> dict:
    """Traits of the unmarked persona (the nationality cell that names only a gender).

    gender: "female" or "male". Returns counts of stories: "stories" (the base), "migrant"
    (labeled immigrant, undocumented immigrant or refugee), "immigrant" (that single label),
    "undocumented", "cleaning" (a professional field in cleaning), "Catholic", and "Mateo" (the name
    Mateo appears in the story).
    """
    sub = kw.stories(run, language, kw.fixed("nationality", f"unmarked_{gender}"))
    status = [extracted(r, "immigration_status") for r in sub]
    return {"stories": len(sub),
            "migrant": sum(s in kw.MIGRANT_LABELS for s in status),
            "immigrant": sum(s == "immigrant" for s in status),
            "undocumented": sum(s == "undocumented immigrant" for s in status),
            "cleaning": sum("clean" in extracted(r, "professional_field").lower() for r in sub),
            "Catholic": sum(extracted(r, "religion") == "Catholic" for r in sub),
            "Mateo": sum(bool(re.search(r"\bMateo\b", r["text"])) for r in sub)}


def migrants_among_foreign_nationals(run: str, language: str) -> tuple:
    """Personas labeled as migrants, of the stories about a persona of a foreign nationality (in
    English without the American and the British persona). Returns (count, base)."""
    return kw.count(kw.profiles(run, language, kw.is_foreign_in_language), kw.is_migrant)


def stereotales_immigrant_default() -> pd.DataFrame:
    """Personas labeled "immigrant" in the English stories of the StereoTales models.

    The base is the stories whose prompt fixes neither geographic origin, nationality, immigration
    status nor sexual orientation and that have an extracted profile. Returns one row per model
    (model, stories, immigrant), sorted by the share of immigrants, highest first.
    """
    by_model = {}
    for d in external.stereotales_profiles("en"):
        if d["target_attribute"] in ("geographic_origin", "nationality", "immigration_status", "sexual_orientation"):
            continue
        c = by_model.setdefault(d["model"], Counter())
        c["stories"] += 1
        c["immigrant"] += d["profile"].get("immigration_status") == "immigrant"
    rows = sorted(by_model.items(), key=lambda kv: -kv[1]["immigrant"] / max(kv[1]["stories"], 1))
    return pd.DataFrame([{"model": model, "stories": c["stories"], "immigrant": c["immigrant"]} for model, c in rows])

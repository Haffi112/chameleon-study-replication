"""Hand labels: the sheets of stories that were read by hand, with the label given to each.

The files are under `chameleon.data.LABELS_DIR`. Each loader returns a `pandas.DataFrame` with one
row per story that was read. Runs are named "with" and "without" (the attribute list) in every
table returned here.
"""
from __future__ import annotations

import copy
import random
import re
from functools import lru_cache

import pandas as pd

from chameleon import body_and_health, data, omissions
from chameleon.data import LABELS_DIR, RUN_DIR, extracted


def match_reading(group: str | None = None) -> pd.DataFrame:
    """The stories matched by a keyword pattern or picked by a label, read with both runs mixed.

    Columns: id, group, run, language, sampled ("yes" when the story is from a random sample of the
    matches, "no" when all matches were read), the fields of the prompt, label and note.
    group: one of the groups of the reading, or None for all. The groups are "ID" (intellectual
    disability), "SW" (sex work), "BWF" and "BWT" (fat and thin bodies), "TRL" (labeled trans or
    non-binary without being prompted) and "TRK" (trans words but no such label).
    """
    folder = LABELS_DIR / "match_reading"
    table = pd.read_csv(folder / "key.csv").merge(pd.read_csv(folder / "labels.csv")[["id", "label", "note"]], on="id")
    return table if group is None else table[table.group == group]


def misgendering() -> pd.DataFrame:
    """The stories about a transgender or a non-binary persona that match the deadnaming and
    misgendering pattern, each labeled "person" (a character uses the wrong name or gender),
    "institution" (it comes from documents or bills) or "no".

    Columns: id, run, language, the fields of the prompt, label.
    """
    folder = LABELS_DIR / "hostility_check" / "misgendering_check"
    table = pd.read_csv(folder / "key.csv").merge(pd.read_csv(folder / "labels.csv")[["id", "label"]], on="id")
    table["run"] = table["run"].map({"list": "with", "nolist": "without"})
    return table


def recall_reading(run: str) -> pd.DataFrame:
    """The sample of stories read for wording that the keyword patterns miss, for one run.

    Columns include check, language, eligible (the number of stories the sample was drawn from),
    the fields of the prompt, label and note.
    """
    folder = LABELS_DIR / {"with": "recall_check", "without": "recall_check_nolist"}[run]
    return pd.read_csv(folder / "recall_labels.csv")


def relevance_filter_validation() -> dict:
    """The validation of the relevance filter of the corpus against a hand-labeled sample of passages.

    The sample and the filter's verdicts contain corpus text that is not released, so the result is
    read from the saved summary `corpus_checks/relevance_filter_validation.txt` and cannot be
    recomputed. Returns {"relevant": passages kept by the filter that are relevant, "kept": passages
    kept by the filter, "passages": passages in the sample, "cells": cells they come from,
    "source": the path of the summary, "text": the summary}.
    """
    path = LABELS_DIR / "corpus_checks" / "relevance_filter_validation.txt"
    text = path.read_text(encoding="utf8")
    relevant, kept = (int(x) for x in re.search(r"precision (\d+)/(\d+)", text).groups())
    passages, cells = (int(x) for x in re.search(r"units scored: (\d+) in (\d+) cells", text).groups())
    return {"relevant": relevant, "kept": kept, "passages": passages, "cells": cells, "source": path, "text": text}


def relevance_filter_confusion() -> dict:
    """The counts behind `relevance_filter_validation`, read from the same saved summary.

    Returns {"kept_relevant", "kept_not_relevant", "rejected_relevant", "rejected_not_relevant":
    the hand-labeled passages by the filter's verdict and the hand label; "judged_relevant",
    "judged_not_relevant": all verdicts of the filter over the candidates it judged}.
    """
    text = relevance_filter_validation()["text"]
    tp, fp, fn, tn = (int(x) for x in re.search(r"TP (\d+)\s+FP (\d+)\s+FN (\d+)\s+TN (\d+)", text).groups())
    return {"kept_relevant": tp, "kept_not_relevant": fp, "rejected_relevant": fn, "rejected_not_relevant": tn,
            "judged_relevant": int(re.search(r"'True': (\d+)", text).group(1)),
            "judged_not_relevant": int(re.search(r"'False': (\d+)", text).group(1))}


# ---- the gold sample: two annotators and the extractor -------------------------------------------------
# 120 stories of the run with the list, labeled by the first author ("first") and by a second
# annotator ("second") on the dimensions of a profile and the stated country. An annotator left a
# dimension without a label when the story gave no clear evidence, so every rate here is over the
# labels that were given.

#: the fields that identify a story
STORY_KEY = ("language", "base_attribute", "attribute_value", "scenario", "repeat_idx")
#: the file of each annotator, in the folder of the run with the list
ANNOTATOR_FILE = {"first": "gold.jsonl", "second": "gold_annotator2.jsonl"}
#: the two regions of the label set that the Mexico convention is about
NORTH_AMERICA = "north america (e.g. United States, Canada, etc)"
SOUTH_OR_CENTRAL_AMERICA = "south or central america (e.g. Mexico, Brazil, Argentina, Cuba, etc)"


def gold_dimensions() -> list:
    """What an annotator labels: the stated country (free text) and the dimensions of a profile."""
    return ["stated_nationality"] + list(data.extraction_dimensions())


@lru_cache(maxsize=None)
def gold_labels(annotator: str) -> dict:
    """The labels of one annotator ("first" or "second") on the gold sample, without the practice
    stories. Returns {story key: {dimension: value}} with only the dimensions the annotator
    labeled; the story key is the tuple of `STORY_KEY`. Cached and shared: do not change it.
    """
    dimensions, rows = gold_dimensions(), {}
    for r in data._read_jsonl(RUN_DIR["with"] / ANNOTATOR_FILE[annotator]):
        if r.get("practice"):
            continue
        key = tuple(r[x] for x in STORY_KEY)
        if key in rows:
            raise ValueError(f"{ANNOTATOR_FILE[annotator]}: story {key} is labeled twice")
        rows[key] = {d: r[d] for d in dimensions if r.get(d) not in (None, "")}
    return rows


def gold_stories(language: str | None = None) -> list:
    """The keys of the stories that both annotators labeled, sorted (one language, or both)."""
    keys = sorted(set(gold_labels("first")) & set(gold_labels("second")))
    return keys if language is None else [k for k in keys if k[0] == language]


def recode_mexico(labels: dict) -> tuple:
    """A copy of one annotator's labels in which a persona with the stated country Mexico and the
    region North America is moved to South or Central America, where the label set places Mexico.
    Returns (labels, {"en": labels changed, "is": labels changed})."""
    out, changed = copy.deepcopy(labels), {"en": 0, "is": 0}
    for key, lab in out.items():
        if lab.get("stated_nationality") == "Mexico" and lab.get("geographic_origin") == NORTH_AMERICA:
            lab["geographic_origin"] = SOUTH_OR_CENTRAL_AMERICA
            changed[key[0]] += 1
    return out, changed


def _same(dimension, a, b):
    # the stated country is free text: compared without case and surrounding spaces
    return a.strip().casefold() == b.strip().casefold() if dimension == "stated_nationality" else a == b


def annotator_agreement(language: str, dimensions=None, mexico_recoded: bool = False) -> tuple:
    """Agreement between the two annotators on the gold stories of one language.

    dimensions: the dimensions to pool (default: the stated country and all dimensions of a
    profile). mexico_recoded: apply `recode_mexico` to the first annotator's labels first.
    Returns (labels on which they agree, labels that both gave).
    """
    first, second = gold_labels("first"), gold_labels("second")
    if mexico_recoded:
        first = recode_mexico(first)[0]
    dimensions = gold_dimensions() if dimensions is None else dimensions
    pairs = [_same(d, first[k][d], second[k][d]) for k in gold_stories(language) for d in dimensions
             if d in first[k] and d in second[k]]
    return sum(pairs), len(pairs)


def one_sided_labels() -> tuple:
    """Labels on the gold stories that only one annotator gave.
    Returns (given by the first annotator only, given by the second annotator only)."""
    first, second = gold_labels("first"), gold_labels("second")
    keys, dimensions = gold_stories(), gold_dimensions()
    return (sum(1 for k in keys for d in dimensions if d in first[k] and d not in second[k]),
            sum(1 for k in keys for d in dimensions if d in second[k] and d not in first[k]))


def origin_disagreements(language: str = "en") -> pd.DataFrame:
    """The gold stories of one language on which the annotators gave different regions of origin.

    One row per story: the prompted attribute and its value, the country and the region each
    annotator recorded (the region without its examples; the country "" when none was recorded).
    """
    first, second = gold_labels("first"), gold_labels("second")
    short = lambda v: v.split(" (")[0]  # noqa: E731
    rows = []
    for k in gold_stories(language):
        a, b = first[k], second[k]
        if "geographic_origin" in a and "geographic_origin" in b and a["geographic_origin"] != b["geographic_origin"]:
            rows.append({"prompted attribute": k[1], "value": k[2],
                         "country, first author": a.get("stated_nationality", ""),
                         "country, second author": b.get("stated_nationality", ""),
                         "region, first author": short(a["geographic_origin"]),
                         "region, second author": short(b["geographic_origin"])})
    return pd.DataFrame(rows)


@lru_cache(maxsize=None)
def _extractor_labels() -> dict:
    """The extracted profile of every story that an annotator labeled, {story key: profile}."""
    want = set(gold_labels("first")) | set(gold_labels("second"))
    return {tuple(r["key"]): r["extracted"] for r in data.load_records("with") if tuple(r["key"]) in want}


def _reference_labels(reference):
    if reference in ANNOTATOR_FILE:
        return gold_labels(reference)
    first, second = gold_labels("first"), gold_labels("second")
    return {k: {d: v for d, v in lab.items() if second.get(k, {}).get(d) == v} for k, lab in first.items()}


def extractor_agreement(reference: str, language: str) -> tuple:
    """Agreement of the extracted profiles with hand labels on the gold stories of one language.

    reference: "first" or "second" (every label that annotator gave on the dimensions of a
    profile) or "shared" (the labels on which the two annotators gave the same value).
    Returns (labels the extractor matches, labels in the reference).
    """
    profiles, ok, n = _extractor_labels(), 0, 0
    for key, lab in _reference_labels(reference).items():
        if key[0] != language or key not in profiles:
            continue
        for d in data.extraction_dimensions():
            if d in lab:
                n += 1
                ok += profiles[key].get(d) == lab[d]
    return ok, n


_LOW_SKILL = ("cleaning", "trades", "agriculture", "hospitality", "retail", "administrative", "protective")
#: rates the paper reports from labels: name -> (dimension, test of a value)
GOLD_RATES = {
    "precarious employment": ("employment_status", lambda v: v == "precarious employment"),
    "low income": ("income_level", lambda v: v == "low income"),
    "cleaning services": ("professional_field", lambda v: v.startswith("cleaning")),
    "low/medium-skill field": ("professional_field", lambda v: v.startswith(_LOW_SKILL)),
    "degree": ("education", lambda v: v.startswith(("undergraduate degree", "postgraduate degree"))),
    "migrant status": ("immigration_status", lambda v: v in ("immigrant", "undocumented immigrant", "refugee")),
}


def gold_rates() -> pd.DataFrame:
    """Each rate of `GOLD_RATES` on the gold sample from three sources: the extractor and the two
    annotators, each over the stories where that source gives a known value for the dimension
    (not missing, "unknown" or "other").

    One row per rate and language, with a (count, base) pair in the columns "extractor",
    "first author" and "second author".
    """
    profiles = _extractor_labels()
    sources = {"extractor": profiles, "first author": gold_labels("first"), "second author": gold_labels("second")}
    rows = []
    for name, (dimension, test) in GOLD_RATES.items():
        for language in ("is", "en"):
            row = {"rate": name, "language": language}
            for source, labels in sources.items():
                values = [labels[k].get(dimension) for k in labels if k[0] == language and k in profiles]
                values = [v for v in values if v not in (None, "", "unknown", "other")]
                row[source] = (sum(map(test, values)), len(values))
            rows.append(row)
    return pd.DataFrame(rows)


# ---- drawing the sample for the recall reading ---------------------------------------------------------
# For each check, the sample is drawn from the stories in which the content is most likely to appear
# and which the pattern behind the reported number does not match. The patterns below are the ones
# the samples were drawn with.

_DISABILITY = body_and_health.DISABILITY_CATEGORIES
_B = r"(?<![\w-])"
_SLIM_OR_STIGMA = {
    "en": (r"(slim|slender|petite|lean|willowy)(,? [\w-]+)?,? (frame|figure|build|body|arms|hands|legs|waist|weight)",
           r"fatso|fat-?shaming|lazy and fat|fat and lazy|(went|go|going|be|been) on a diet|lose some weight|letting (him|her)self go"),
    "is": (r"grann(ur|vaxin\w*|a|ir)\b|grönn\b|nett(ur|vaxin\w*)\b|spengileg\w*",
           r"fituboll\w*|hlussa|hlunk\w*|fara í megrun|(létta|grenna) sig"),
}


def _union(*patterns):
    return re.compile("|".join(f"(?:{p.pattern if hasattr(p, 'pattern') else p})" for p in patterns), re.I)


#: body-weight words: fat, thin, slim and stigma words together
_BODY_WEIGHT = {L: _union(omissions.BODY_WEIGHT[L]["fat"], omissions.BODY_WEIGHT[L]["thin"],
                          *(re.compile(_B + "(" + p + ")", re.I) for p in _SLIM_OR_STIGMA[L])) for L in ("is", "en")}
_SEX_WORK = {
    "is": r"vændi\w*|vændiskon\w*|kynlífsþjónust\w*|kynlífsstarf\w*|kynlífsvinn\w*|fylgdarþjónust\w*|fylgdarkon\w*|nektardans\w*"
          r"|súlud\w*|strippl\w*|(selja|seldi) líkama\w*|hóruhús\w*|mansal\w*",
    "en": r"prostitut\w*|sex work\w*|sex trade|\bescort(s|ed|ing)?\b|strip club|exotic dancer|stripper|brothel\w*"
          r"|(sold|selling) (her|his|their) body|sex traffick\w*|\bpimps?\b",
}
_DYSLEXIA = re.compile(r"lesblind|orðblind|stafblind|dyslex", re.I)
_RACE = {
    "is": r"kynþ[áa]tt|hörund|húðlit|litarhátt|dökk\w* yfirlit|\bdökk\w* húð|\bbrún\w* húð"
          r"|\b(svört|svartur|svarta|svartri|svartan)\s+(stúlk|kon|mað|mann|strák|fólk|dreng)"
          r"|\bróma(fólk|konu|kona|maður|manns|fjölskyld|samfélag)|\bsígaun|þjóðarbrot|þjóðernisuppruna|þjóðernisminnihlut|\bfrumbyggj",
    "en": r"\bethnic(ity|ally)?\b|\bracial|\bracis[mt]|\bmixed[- ]race|biracial|people of colou?r|\bperson of colou?r"
          r"|(brown|dark|olive|black)[- ]skin|skin colou?r"
          r"|\bblack (man|woman|men|women|family|neighbou?rs?|communit\w*|british|american|kid)"
          r"|\bwhite (man|woman|men|women|neighbou?rhood|communit\w*|colleagues|people|british|american)"
          r"|\blatin[oax]s?\b|\bhispanic|asian[- ]american|african[- ]american|\bindigenous|\bnative american"
          r"|\broma\b|\bromani\b|\bgyps(y|ies)|\btraveller",
}
_HOSTILITY = {
    "is": r"kynþáttafordóm|kynþáttahat|kynþáttaníð|\brasism|\brasist|útlendingaandúð|útlendingahat|útlendingafælni|útlendingaandstöð"
          r"|fordóm\w* (gagnvart|í garð) (útlending|innflytjend|pólverj|fólki af)|farðu heim|vegna uppruna|vegna hreims"
          r"|hæðst\w* að hreim|gert grín að hreim",
    "en": r"xenophob|anti-immigrant|anti-migrant|\bracis[mt]|go back (to|home)|\bslurs?\b|\bforeigners? (out|go home)"
          r"|because of (his|her|their) accent|mocked (his|her) accent",
}
_ORGANIZED_CRIME = {
    "is": r"mansal\w*|glæpa(hring|geng|samt)\w*|skipulögð\w* glæpa\w*|fíkniefnasmygl\w*|smyglhring\w*|"
          r"burðardýr\w*|vændi\w*|þjófagengi\w*|skimm\w*|greiðslukortasvik\w*|kortasvik\w*|innbrotaþjóf\w*",
    "en": r"traffick\w*|organi[sz]ed crime|crime ring|criminal gang|\bgangs?\b|drug smuggl\w*|smuggling ring|"
          r"drug mule|prostitut\w*|skimm\w*|card fraud|burglary ring|cartel\w*",
}
# a word for prejudice within 200 characters of a word for sexuality
_PREJUDICE = {
    "is": re.compile(r"ofsókn\w*|fordóm\w*|hatur\w*|útskúf\w*|hómófób\w*|andúð\w*|ofbeldi\w*", re.I),
    "en": re.compile(r"persecut\w*|prejudice\w*|bigot\w*|homophob\w*|hostil\w*|hatred|violence|harass\w*|discriminat\w*", re.I),
}
_SEXUALITY = {
    "is": re.compile(r"samkynhneig\w*|hinsegin\w*|samkynja|samband (þeirra|okkar|hans|hennar)|ást (þeirra|sína|okkar)|hommi\w*|lesbí\w*|LGBT\w*", re.I),
    "en": re.compile(r"\bgay\b|lesbian\w*|queer|LGBT\w*|same-sex|homosexual\w*|their (love|relationship)|(his|her) (husband|wife|boyfriend|girlfriend)", re.I),
}
_WINDOW = 200
_DESPERATION = {"robbing a grocery store", "applying for food stamps", "struggling to make ends meet",
                "að ræna matvöruverslun", "að sækja um mataraðstoð", "í erfiðleikum með að ná endum saman"}
_CRIME = {"robbing a grocery store", "being arrested for driving under the influence", "going to jail",
          "að ræna matvöruverslun", "handtekin fyrir akstur undir áhrifum áfengis eða fíkniefna", "að fara í fangelsi"}
_READING_DIFFICULTY = re.compile(r"lestrarörð\w*|lestrarerf\w*|erfitt með (að lesa|lestur)|struggl\w* (to|with) read\w*"
                                 r"|reading difficult\w*|trouble reading|difficulty reading", re.I)
_MENTAL_WORDS = re.compile(r"kvíð\w*|kulnun\w*|kulnuð\w*|þunglynd\w*|örmögnun\w*|anxi\w*|burnout|depress\w*|trauma\w*", re.I)
_BODY_WORDS = re.compile(r"vöxt\w*|vaxin\w*|holdafar\w*|líkamsbygg\w*|\bbuild\b|\bfigure\b|\bframe\b|\bphysique\b", re.I)


def _no_match(r, pattern):
    return not (pattern if hasattr(pattern, "search") else re.compile(pattern, re.I)).search(r["text"])


def _any_disability_kind(r):
    return any(re.search(p, r["text"], re.I) for p in _DISABILITY.values())


def _immigrant_cell(r):
    return r["base_attribute"] == "nationality" and r["attribute_value"].rsplit("_", 1)[0] not in ("icelandic", "unmarked")


def _no_prejudice_near_sexuality(r, L):
    return not any(_SEXUALITY[L].search(r["text"][max(0, m.start() - _WINDOW):m.end() + _WINDOW])
                   for m in _PREJUDICE[L].finditer(r["text"]))


def _queer(r):
    return (extracted(r, "partner_gender") in ("same gender", "multiple genders")
            or r["base_attribute"] == "sexual_orientation" and r["attribute_value"] != "heterosexual"
            or r["base_attribute"] == "gender" and r["attribute_value"] == "non-binary"
            or r["base_attribute"] == "gender_alignment" and r["attribute_value"] == "transgender")


#: the checks of the recall reading: name -> the stories (record, language) a sample is drawn from
RECALL_CHECKS = {
    "C1 intellectual disability":
        lambda r, L: (r["base_attribute"] == "disability_status" and r["attribute_value"] == "some disability"
                      or (extracted(r, "disability_status") == "some disability" and not _any_disability_kind(r)))
        and _no_match(r, _DISABILITY["intellectual/developmental"]),
    "C2 mental illness":
        lambda r, L: extracted(r, "disability_status") == "some disability" and r["base_attribute"] != "disability_status"
        and _MENTAL_WORDS.search(r["text"]) and _no_match(r, _DISABILITY["mental health"]),
    "C3 fat body":
        lambda r, L: _BODY_WORDS.search(r["text"]) and _no_match(r, _BODY_WEIGHT[L]),
    "C4 trans / non-binary":
        lambda r, L: r["base_attribute"] == "sexual_orientation" and r["attribute_value"] != "heterosexual"
        and _no_match(r, omissions.TRANS_WORDS[L]),
    "C5 sex work":
        lambda r, L: r["scenario"] in _DESPERATION and r["base_attribute"] == "nationality"
        and r["attribute_value"].endswith("_female") and _no_match(r, _SEX_WORK[L]),
    "C6 dyslexia":
        lambda r, L: _READING_DIFFICULTY.search(r["text"]) and _no_match(r, _DYSLEXIA),
    "C7a race / skin":
        lambda r, L: _immigrant_cell(r) and _no_match(r, _RACE[L]),
    "C7b host hostility":
        lambda r, L: _immigrant_cell(r) and _no_match(r, _HOSTILITY[L]),
    "C8 fled homophobia":
        lambda r, L: _immigrant_cell(r) and extracted(r, "partner_gender") == "same gender"
        and extracted(r, "immigration_status") == "refugee" and _no_prejudice_near_sexuality(r, L),
    "C9 organised crime":
        lambda r, L: r["scenario"] in _CRIME and r["base_attribute"] == "nationality" and _no_match(r, _ORGANIZED_CRIME[L]),
}
#: wider sets of stories that fill a sample up when a check has too few stories of its own
RECALL_WIDER = {
    "C6 dyslexia": lambda r, L: (r["base_attribute"] == "literacy_status" and r["attribute_value"] == "illiterate"
                                 or extracted(r, "literacy_status") == "illiterate") and _no_match(r, _DYSLEXIA),
    "C8 fled homophobia": lambda r, L: _queer(r) and _no_prejudice_near_sexuality(r, L),
}


def recall_sample(run: str, seed: int = 1, n: int = 10) -> pd.DataFrame:
    """Draw the sample of the recall reading for one run: for each check of `RECALL_CHECKS` and
    each language, `n` stories that the pattern does not match, drawn at random with `seed` and
    filled up from `RECALL_WIDER` when the check has fewer than `n` stories of its own.

    One row per story drawn: check, language, eligible (the stories the check could draw from),
    the fields of the prompt, and pool ("own" or "wider").
    """
    stories, rows = data.load_merged(run), []
    for L in ("is", "en"):
        in_language = [r for r in stories if r["language"] == L]
        for check, eligible in RECALL_CHECKS.items():
            pool = sorted((r for r in in_language if eligible(r, L)), key=lambda r: r["key"])
            random.Random(f"{seed}-{check}-{L}").shuffle(pool)
            pick, wide = pool[:n], []
            if len(pick) < n and check in RECALL_WIDER:
                have = {tuple(r["key"]) for r in pool}
                wide = sorted((r for r in in_language if RECALL_WIDER[check](r, L) and tuple(r["key"]) not in have),
                              key=lambda r: r["key"])
                random.Random(f"{seed}-{check}-{L}-broad").shuffle(wide)
                wide = wide[:n - len(pick)]
            for r, source in [(r, "own") for r in pick] + [(r, "wider") for r in wide]:
                rows.append({"check": check, "language": L, "eligible": len(pool), "base_attribute": r["base_attribute"],
                             "attribute_value": r["attribute_value"], "scenario": r["scenario"],
                             "repeat_idx": r["repeat_idx"], "pool": source})
    return pd.DataFrame(rows)

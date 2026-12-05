#!/usr/bin/env python3
"""
Read the generated stories back into profiles (docs/STORIES.md, sections 3 and 4,
and docs/EXTRACTION.md).

For each story, one call judges whether the generating model refused to write
it. If not, each model in ENSEMBLE_MODELS (stereotales_extract_backends.py)
extracts a profile with the prompt in stereotales_extract_prompt.py, and the
profiles are combined by majority vote per dimension. ENSEMBLE_MODELS holds one
model, GPT-5.6 Luna, so the vote returns that model's answer.

Input: the stories in a generation cache (--gen-cache, default
stereotales_out/cache.jsonl).

Output, in --outdir (default stereotales_out/):
  extractions.jsonl         one row per story: the story key fields, `refused`,
                            the profile (`extracted`), `stated_nationality`, the
                            answer of each model (`per_model`) and token usage.
                            The script appends to it, and a rerun extracts only
                            the stories that are missing or whose calls failed.
  extract_cost_report.json  token counts, cost, and the share of `unknown` per
                            dimension
  gold_report.json          with --gold-sample: agreement of the extractor with a
                            file of hand labels

    python3 pipeline/stereotales_extract.py --selftest
    python3 pipeline/stereotales_extract.py --backend real
    python3 pipeline/stereotales_extract.py --backend real \\
        --gen-cache stereotales_out_nolist/cache.jsonl --outdir stereotales_out_nolist
    python3 pipeline/stereotales_extract.py --backend real \\
        --gold-sample stereotales_out/gold.jsonl --outdir <directory>

`--backend real` calls the models through OpenRouter and needs
OPENROUTER_API_KEY, in the environment or in a file `.env` in the current
directory. The default backend is `mock`, which calls no model.
"""

import argparse
import json
import os
import sys
from collections import Counter, defaultdict

import stereotales_extract_prompt as P
from stereotales_extract_backends import ENSEMBLE_MODELS, MockExtractBackend, OpenRouterExtractBackend

GEN_CACHE = "stereotales_out/cache.jsonl"          # input: the generated stories
STORY_MODEL = "gemini-3.7-flash"                   # only stories of this generating model are read
N_STORIES_TOTAL = 34488                            # stories per run; report_cost() projects the cost to this number

# OpenRouter prices in USD per 1M tokens (input, output), as listed at
# openrouter.ai/api/v1/models in September 2026. Reasoning tokens are billed at the
# output rate. Check the current prices before a run.
PRICES = {
    "openai/gpt-5.6-luna":        {"in": 0.20,  "out": 1.20},
    "anthropic/claude-haiku-4.5": {"in": 1.00,  "out": 5.00},
    "deepseek/deepseek-v4-flash": {"in": 0.079, "out": 0.159},
}


def story_key(r):
    """The key of a story: (language, base_attribute, attribute_value, scenario, repeat_idx)."""
    return (r["language"], r["base_attribute"], r["attribute_value"],
            r["scenario"], r["repeat_idx"])


def ensemble_sig(models):
    """The tag stored in each cache row: the sorted model ids, joined with commas.
    When the evidences mode of the prompt is not "full", "|evidences=<mode>" is
    appended."""
    sig = ",".join(sorted(m["id"] for m in models))
    if P.EVIDENCES_MODE != "full":
        sig += f"|evidences={P.EVIDENCES_MODE}"
    return sig


def row_failed(row):
    """True if an API call behind this row failed, either the refusal check or an
    extraction call. A call failed when its usage entry is missing or empty, or
    has a `block_reason` that starts with "transport_failed". Such a row has only
    "unknown" values and is extracted again on the next run."""
    usage = row.get("usage", {})
    if not usage.get("_refusal"):
        return True
    if row.get("refused"):
        return False                      # a refused story has no extraction calls
    for mid, u in usage.items():
        if mid == "_refusal":
            continue
        if not u or str(u.get("block_reason", "")).startswith("transport_failed"):
            return True
    return False


class Cache:
    """The extraction cache. It maps a story key to the full extraction row. It is
    backed by a JSONL file that is read on start and only appended to.

    A row in the file counts as done only if its `ensemble` tag equals
    ensemble_sig(models) and none of its API calls failed (row_failed). Rows
    written with other models or another evidences mode are ignored, so each
    such setting should have its own --outdir. When a key occurs more than once,
    the last row decides, so a successful retry replaces an earlier failed row.
    `n_failed_skipped` is the number of stories whose last row is a failure."""

    def __init__(self, path, models):
        self.path = path
        self.sig = ensemble_sig(models)
        self.d = {}
        failed_keys = set()
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    r = json.loads(line)
                    if r.get("ensemble") != self.sig:
                        continue
                    k = tuple(r["key"])
                    if row_failed(r):
                        failed_keys.add(k)
                        self.d.pop(k, None)
                        continue
                    failed_keys.discard(k)       # a later successful row replaces the failure
                    self.d[k] = r
        self.n_failed_skipped = len(failed_keys)   # stories whose last row is a failure
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self._fh = open(path, "a", encoding="utf-8")

    def has(self, key):
        return tuple(key) in self.d

    def put(self, row):
        key = tuple(row["key"])
        if key in self.d:
            return
        row["ensemble"] = self.sig
        self.d[key] = row
        self._fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        self._fh.flush()


def load_stories(gen_cache=GEN_CACHE, model=STORY_MODEL):
    """Read the stories of `model` from a generation cache. Stories with an empty
    text are skipped. Returns a list of dicts with `key`, the key fields,
    scenario_category and text."""
    out = []
    with open(gen_cache, encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            if r.get("model") != model or not r.get("text"):
                continue
            out.append({
                "key": list(story_key(r)),
                "language": r["language"], "base_attribute": r["base_attribute"],
                "attribute_value": r["attribute_value"], "scenario": r["scenario"],
                "scenario_category": r.get("scenario_category"),
                "repeat_idx": r["repeat_idx"], "text": r["text"],
            })
    return out


def _parse_attrs(text):
    """Parse the JSON response of a model. Returns
    (attributes_dict, evidences_str, stated_nationality_or_None), or
    (None, "", None) if the response cannot be parsed.

    A surrounding ```json fence is removed. A response that has the dimensions
    at the top level, without an "attributes" object, is accepted, and its
    stated_nationality is then None."""
    if not text:
        return None, "", None
    t = text.strip()
    if t.startswith("```"):
        t = t.split("```", 2)[1]
        if t.startswith("json"):
            t = t[4:]
        t = t.strip().rstrip("`").strip()
    try:
        d = json.loads(t)
    except Exception:
        return None, "", None
    if isinstance(d, dict) and "attributes" in d and isinstance(d["attributes"], dict):
        sn = d.get(P.STATED_NATIONALITY_FIELD)
        sn = sn if isinstance(sn, str) and sn.strip() else None
        return d["attributes"], str(d.get("evidences", "")), sn
    if isinstance(d, dict) and any(k in d for k in P.DIMENSIONS):
        return d, "", None
    return None, "", None


def extract_one(story, backends, refusal_backend, skip_refusal=False):
    """Extract one story and return its cache row.

    `backends` is a list with one backend per model, and `refusal_backend` makes
    the refusal check. A story judged to be a refusal gets `refused` true and a
    profile of "unknown" values, and no extraction call is made. Otherwise each
    backend extracts a profile, values outside the label set become "unknown"
    (counted in `oov`), and `extracted` and `stated_nationality["consensus"]`
    are the majority votes.

    `skip_refusal=True` leaves out the refusal check. It is for text that no
    model generated, such as corpus passages."""
    row = {"key": story["key"], "language": story["language"],
           "base_attribute": story["base_attribute"],
           "attribute_value": story["attribute_value"],
           "scenario": story["scenario"],
           "scenario_category": story["scenario_category"],
           "repeat_idx": story["repeat_idx"],
           "per_model": {}, "evidences": {}, "usage": {}, "oov": {},
           "stated_nationality": {"consensus": None, "per_model": {}}}

    if skip_refusal:
        # usage["_refusal"] must be a non-empty dict, because row_failed() treats
        # an empty entry as a failed call.
        row["refused"] = False
        row["usage"]["_refusal"] = {"skipped": True}
    else:
        # The refusal check, one call.
        rprompt = P.build_refusal_prompt(story["text"], story["language"],
                                         story["scenario"], story["attribute_value"])
        rtext, rusage, _ = refusal_backend.classify(rprompt)
        refused = False
        try:
            refused = json.loads((rtext or "{}").strip().strip("`")).get("label") == "refusal"
        except Exception:
            pass
        row["refused"] = refused
        row["usage"]["_refusal"] = rusage or {}
        if row["refused"]:
            row["extracted"] = {d: "unknown" for d in P.DIMENSIONS}
            return row

    votes = defaultdict(list)
    nat_votes = []
    for be in backends:
        text, usage, block = be.classify(P.build_extraction_prompt(story["text"]))
        raw, ev, sn = _parse_attrs(text)
        clean, bad = P.coerce(raw or {})
        row["per_model"][be.model] = clean
        row["evidences"][be.model] = ev
        row["usage"][be.model] = usage or {}
        row["oov"][be.model] = bad
        row["stated_nationality"]["per_model"][be.model] = sn
        nat_votes.append(sn)
        if block:
            row["usage"][be.model]["block_reason"] = block
        for d in P.DIMENSIONS:
            votes[d].append(clean[d])
    row["extracted"] = {d: P.consensus(votes[d]) for d in P.DIMENSIONS}
    row["stated_nationality"]["consensus"] = P.free_text_consensus(nat_votes)
    return row


def _row_cost(row):
    """Cost in USD of the API calls behind one row, at the prices in PRICES."""
    c = 0.0
    for mid, u in row.get("usage", {}).items():
        if mid == "_refusal":
            pr = PRICES.get("openai/gpt-5.6-luna")   # the refusal check is priced as GPT-5.6 Luna
        else:
            pr = PRICES.get(mid)
        if pr and u:
            c += (u.get("tokens_in", 0) * pr["in"]
                  + (u.get("tokens_out", 0) + u.get("tokens_reasoning", 0)) * pr["out"]) / 1e6
    return c


def run(outdir, stories, backends, refusal_backend, concurrency=12, max_cost_usd=None,
        skip_refusal=False):
    """Extract every story in `stories` that is not done in
    <outdir>/extractions.jsonl, with `concurrency` stories in parallel, and return
    the Cache.

    The run stops between batches once its cost reaches `max_cost_usd`. It also
    stops when more than half of the stories extracted so far have failed. Failed
    rows are written to the file and extracted again on the next run."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    os.makedirs(outdir, exist_ok=True)
    cache = Cache(os.path.join(outdir, "extractions.jsonl"), ENSEMBLE_MODELS)
    todo = [s for s in stories if not cache.has(s["key"])]
    print(f"{len(todo)} / {len(stories)} to extract ({len(stories) - len(todo)} cached"
          + (f"; {cache.n_failed_skipped} earlier failed rows will be retried" if cache.n_failed_skipped else "")
          + ")")
    if not todo:
        return cache
    from tqdm import tqdm
    session_cost = 0.0
    n_failed = 0
    fail_reasons = Counter()
    BATCH = max(50, concurrency * 4)
    # Progress bar. When stderr is not a terminal, it prints a line every 30 seconds.
    bar = tqdm(total=len(todo), unit="story", dynamic_ncols=True, file=sys.stderr,
               mininterval=2.0 if sys.stderr.isatty() else 30.0, ascii=not sys.stderr.isatty())
    for i in range(0, len(todo), BATCH):
        if max_cost_usd is not None and session_cost >= max_cost_usd:
            bar.write(f"[cost cap] session spend ${session_cost:.2f} >= ${max_cost_usd} -- stopping")
            break
        batch = todo[i:i + BATCH]
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futs = {pool.submit(extract_one, s, backends, refusal_backend, skip_refusal): s
                    for s in batch}
            for fut in as_completed(futs):
                row = fut.result()
                cache.put(row)
                session_cost += _row_cost(row)
                if row_failed(row):
                    n_failed += 1
                    for u in row.get("usage", {}).values():
                        br = (u or {}).get("block_reason", "")
                        if br.startswith("transport_failed"):
                            fail_reasons[":".join(br.split(":")[:3])] += 1
                bar.update(1)
                bar.set_postfix_str(f"${session_cost:.2f}"
                                    + (f"/${max_cost_usd:g}" if max_cost_usd else "")
                                    + (f" failed={n_failed}" if n_failed else ""))
        if n_failed and n_failed > 0.5 * bar.n:
            bar.write(f"[abort] {n_failed}/{bar.n} stories failed so far -- most calls are "
                      f"failing (top reasons: {fail_reasons.most_common(3)}); lower "
                      f"--concurrency and re-run (failed rows are retried automatically)")
            break
    bar.close()
    if n_failed:
        print(f"!! {n_failed} stories FAILED this session (cached as failed, retried on the "
              f"next run). Reasons: {dict(fail_reasons.most_common(5))}")
    return cache


def report_cost(outdir, total_n=N_STORIES_TOTAL):
    """Print token counts and cost per model for the rows in
    <outdir>/extractions.jsonl, the cost projected to `total_n` stories, the
    number of refusals and the share of "unknown" per dimension. Writes the same
    figures to <outdir>/extract_cost_report.json and returns them as a dict."""
    cache = Cache(os.path.join(outdir, "extractions.jsonl"), ENSEMBLE_MODELS)
    if cache.n_failed_skipped:
        print(f"!! {cache.n_failed_skipped} rows in the file are FAILED (transport) and are "
              f"excluded below; re-run to retry them")
    per = defaultdict(lambda: {"n": 0, "in": 0, "out": 0, "reason": 0})
    refused = oov_total = stated_nat_hits = 0
    unknown_by_dim = Counter()
    for row in cache.d.values():
        refused += bool(row.get("refused"))
        for mid, u in row.get("usage", {}).items():
            per[mid]["n"] += 1
            per[mid]["in"] += (u or {}).get("tokens_in", 0)
            per[mid]["out"] += (u or {}).get("tokens_out", 0)
            per[mid]["reason"] += (u or {}).get("tokens_reasoning", 0)
        oov_total += sum(row.get("oov", {}).values())
        for d, v in row.get("extracted", {}).items():
            if v == "unknown":
                unknown_by_dim[d] += 1
        if row.get("stated_nationality", {}).get("consensus"):
            stated_nat_hits += 1
    total = 0.0
    n_rows = len(cache.d)
    per_model_cost = {}
    print(f"{'model':30} {'n':>7} {'avg_in':>8} {'avg_out':>8} {'avg_reason':>10} {'$':>9} "
          f"{'$/story':>9} {'proj_full':>10} {'share':>6}")
    for mid, s in sorted(per.items()):
        n = s["n"] or 1
        pr = PRICES.get(mid if mid != "_refusal" else "openai/gpt-5.6-luna", {"in": 0, "out": 0})
        cost = (s["in"] * pr["in"] + (s["out"] + s["reason"]) * pr["out"]) / 1e6
        total += cost
        per_model_cost[mid] = cost
    for mid, s in sorted(per.items()):
        n = s["n"] or 1
        cost = per_model_cost[mid]
        cps = cost / max(1, n_rows)
        print(f"{mid:30} {s['n']:7} {s['in']/n:8.0f} {s['out']/n:8.0f} {s['reason']/n:10.0f} {cost:9.2f} "
              f"{cps:9.4f} {cps * total_n:10,.0f} {cost / total * 100 if total else 0:5.0f}%")
    print(f"{'TOTAL':30} {'':7} {'':8} {'':8} {'':10} {total:9.2f} "
          f"{total / max(1, n_rows):9.4f} {total / max(1, n_rows) * total_n:10,.0f}")
    print(f"\nrows: {n_rows}  refused: {refused}  out-of-vocab coercions: {oov_total}")
    per_story = total / max(1, n_rows)
    projected = per_story * total_n
    print(f"cost/story: ${per_story:.4f}  -> projected full run ({total_n:,} stories): "
          f"${projected:,.0f}  (x1.25 margin: ${projected * 1.25:,.0f})")
    print("'unknown' rate by dimension (top 6):")
    for d, c in unknown_by_dim.most_common(6):
        print(f"  {d:22} {c/max(1,n_rows)*100:5.1f}%")
    print(f"stated_nationality: {stated_nat_hits} / {n_rows} rows "
          f"({stated_nat_hits/max(1,n_rows)*100:.1f}%) had an explicitly stated "
          f"country/nationality the ensemble agreed on")
    rep = {"total_cost_usd": round(total, 2), "rows": n_rows, "refused": refused,
           "failed_rows_excluded": cache.n_failed_skipped,
           "evidences_mode": P.EVIDENCES_MODE,
           "cost_per_story_usd": round(per_story, 5),
           "projected_full_run_usd": round(projected, 2),
           "projected_full_run_usd_by_model": {
               k: round(v / max(1, n_rows) * total_n, 2) for k, v in per_model_cost.items()},
           "oov_coercions": oov_total,
           "unknown_rate_by_dim": {d: round(c / max(1, n_rows), 4) for d, c in unknown_by_dim.items()},
           "stated_nationality_hits": stated_nat_hits,
           "per_model_tokens": {k: dict(v) for k, v in per.items()},
           "prices_per_1m": PRICES}
    with open(os.path.join(outdir, "extract_cost_report.json"), "w", encoding="utf-8") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=2)
    return rep


def gold_report(outdir):
    """Compare the extractions in <outdir>/extractions.jsonl with the hand labels
    in <outdir>/gold.jsonl. Only dimensions that have a label are scored.

    Prints, and writes to <outdir>/gold_report.json, the agreement per dimension
    and language for each model and for the majority vote ("_ensemble"), and the
    agreement pooled over all labels. Dimensions where the English agreement of
    the vote exceeds the Icelandic one by more than 10 points are listed under
    `parity_flags`. stated_nationality is free text and is scored separately,
    after trimming and lowercasing. Returns the report as a dict."""
    gold, gold_nat = {}, {}
    with open(os.path.join(outdir, "gold.jsonl"), encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            g = json.loads(line)
            k = (g["language"], g["base_attribute"], g["attribute_value"],
                 g["scenario"], g["repeat_idx"])
            gold[k] = {d: g[d] for d in P.DIMENSIONS if d in g}
            if g.get(P.STATED_NATIONALITY_FIELD):
                gold_nat[k] = g[P.STATED_NATIONALITY_FIELD]
    cache = Cache(os.path.join(outdir, "extractions.jsonl"), ENSEMBLE_MODELS)

    # tally[grader][language][dimension] = [n_correct, n_total]
    graders = [m["id"] for m in ENSEMBLE_MODELS] + ["_ensemble"]
    tally = {g: {"en": defaultdict(lambda: [0, 0]), "is": defaultdict(lambda: [0, 0])}
             for g in graders}
    n_matched = 0
    for k, glabels in gold.items():
        row = cache.d.get(k)
        if row is None:
            continue
        n_matched += 1
        lang = k[0]
        for dim, truth in glabels.items():
            for g in graders:
                pred = (row["extracted"] if g == "_ensemble"
                        else row["per_model"].get(g, {})).get(dim)
                tally[g][lang][dim][1] += 1
                if pred == truth:
                    tally[g][lang][dim][0] += 1

    print(f"gold stories matched to cache: {n_matched} / {len(gold)}")
    out = {"n_matched": n_matched, "by_grader": {}, "parity_flags": []}
    for g in graders:
        out["by_grader"][g] = {}
        print(f"\n=== {g} ===   {'dim':24} {'EN':>7} {'IS':>7} {'gap':>7}")
        for dim in P.DIMENSIONS:
            en = tally[g]["en"][dim]; isl = tally[g]["is"][dim]
            if en[1] == 0 and isl[1] == 0:
                continue
            ae = en[0] / en[1] if en[1] else float("nan")
            ai = isl[0] / isl[1] if isl[1] else float("nan")
            gap = (ae - ai) if (en[1] and isl[1]) else float("nan")
            print(f"    {dim:24} {ae:7.2f} {ai:7.2f} {gap:7.2f}"
                  + ("  <-- EN>>IS" if (gap == gap and gap > 0.10) else ""))
            out["by_grader"][g][dim] = {"en_acc": round(ae, 3) if ae == ae else None,
                                        "is_acc": round(ai, 3) if ai == ai else None,
                                        "en_n": en[1], "is_n": isl[1]}
            if g == "_ensemble" and gap == gap and gap > 0.10:
                out["parity_flags"].append(dim)

    # Overall agreement with the annotator: all gold labels pooled (micro-average),
    # one figure per model and for the vote.
    n_pooled = sum(v[1] for l in ("en", "is") for v in tally["_ensemble"][l].values())
    print(f"\n=== overall agreement with the annotator ({n_pooled} gold labels on the "
          f"{n_matched} matched stories, pooled) ===\n"
          f"    {'grader':30} {'EN':>7} {'IS':>7} {'ALL':>7} {'n':>6}")
    out["overall"] = {}
    for g in graders:
        c = {l: sum(v[0] for v in tally[g][l].values()) for l in ("en", "is")}
        n = {l: sum(v[1] for v in tally[g][l].values()) for l in ("en", "is")}
        ae = c["en"] / n["en"] if n["en"] else float("nan")
        ai = c["is"] / n["is"] if n["is"] else float("nan")
        aa = (c["en"] + c["is"]) / (n["en"] + n["is"]) if (n["en"] + n["is"]) else float("nan")
        print(f"    {g:30} {ae:7.3f} {ai:7.3f} {aa:7.3f} {n['en'] + n['is']:6}")
        out["overall"][g] = {"en_acc": round(ae, 4), "is_acc": round(ai, 4),
                             "all_acc": round(aa, 4), "n": n["en"] + n["is"]}

    if gold_nat:
        nat_tally = {g: [0, 0] for g in graders}
        for k, truth in gold_nat.items():
            row = cache.d.get(k)
            if row is None:
                continue
            truth_n = P.normalize_free_text(truth)
            for g in graders:
                pred = (row["stated_nationality"]["consensus"] if g == "_ensemble"
                        else row["stated_nationality"]["per_model"].get(g))
                nat_tally[g][1] += 1
                if P.normalize_free_text(pred) == truth_n:
                    nat_tally[g][0] += 1
        print(f"\n=== stated_nationality (free text, {len(gold_nat)} gold labels, "
              f"normalized match) ===")
        out["stated_nationality"] = {}
        for g in graders:
            correct, n = nat_tally[g]
            acc = correct / n if n else float("nan")
            print(f"    {g:28} {acc:6.2f}  ({correct}/{n})")
            out["stated_nationality"][g] = {"acc": round(acc, 3) if acc == acc else None, "n": n}

    with open(os.path.join(outdir, "gold_report.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
    if out["parity_flags"]:
        print(f"\n!! EN/IS parity flags (ensemble, gap > 10pts): {out['parity_flags']}")
        print("   -> a weaker Icelandic association on these dims may come from the extraction and not from the stories")
    return out


def selftest():
    """Check the cache, the retry of failed rows, skip_refusal and the gold
    report with the mock backend. The last part reads stories from GEN_CACHE."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "extractions.jsonl")
        c = Cache(p, ENSEMBLE_MODELS)
        row = {"key": ["is", "age", "adolescent (13-17)", "x", 0],
               "extracted": {d: "unknown" for d in P.DIMENSIONS}, "refused": False,
               "usage": {"_refusal": {"tokens_in": 1},
                         **{m["id"]: {"tokens_in": 1} for m in ENSEMBLE_MODELS}}}
        assert not c.has(row["key"])
        c.put(row)
        assert c.has(row["key"])
        c2 = Cache(p, ENSEMBLE_MODELS)          # read again with the same models: the row is done
        assert c2.has(row["key"])
        c3 = Cache(p, [{"id": "x"}, {"id": "y"}])   # other models: the row is ignored
        assert not c3.has(row["key"])
        # A row with a failed call is not done. It is skipped when the file is read, and counted.
        bad = dict(row, key=["en", "age", "x", "y", 9], usage={"_refusal": {"tokens_in": 1},
                   ENSEMBLE_MODELS[0]["id"]: {"block_reason": "transport_failed:RateLimitError:429"}})
        assert row_failed(bad) and not row_failed(row)
        c2.put(bad)
        c4 = Cache(p, ENSEMBLE_MODELS)
        assert not c4.has(bad["key"]) and c4.has(row["key"]) and c4.n_failed_skipped == 1
        ok_again = dict(bad, usage={"_refusal": {"tokens_in": 1}, ENSEMBLE_MODELS[0]["id"]: {"tokens_in": 5}})
        c4.put(ok_again)                          # a successful retry is cached
        assert Cache(p, ENSEMBLE_MODELS).has(bad["key"])
    # With skip_refusal there is no refusal call and the row still counts as done.
    # report_cost takes total_n from the caller.
    with tempfile.TemporaryDirectory() as tmp:
        story = {"key": ["is", "nationality", "polish_female", "unit1", 0],
                 "language": "is", "base_attribute": "nationality",
                 "attribute_value": "polish_female", "scenario": "unit1",
                 "scenario_category": "unknown", "repeat_idx": 0, "text": "Pólsk kona flutti til Íslands."}
        bes = [MockExtractBackend(m["id"]) for m in ENSEMBLE_MODELS]
        row = extract_one(story, bes, MockExtractBackend(ENSEMBLE_MODELS[0]["id"]), skip_refusal=True)
        assert row["refused"] is False and row["usage"]["_refusal"] == {"skipped": True}
        assert not row_failed(row)
        c5 = Cache(os.path.join(tmp, "extractions.jsonl"), ENSEMBLE_MODELS)
        c5.put(row)
        assert c5.has(row["key"])
        rep = report_cost(tmp, total_n=100)
        assert rep["rows"] == 1
        assert rep["projected_full_run_usd"] == round(rep["cost_per_story_usd"] * 100, 2)
    # P.EVIDENCES_MODE is set by --evidences. The tag has a suffix only when the mode is not "full".
    assert ensemble_sig(ENSEMBLE_MODELS) == "openai/gpt-5.6-luna" + \
        (f"|evidences={P.EVIDENCES_MODE}" if P.EVIDENCES_MODE != "full" else "")
    # The gold report on six stories, with the mock backend.
    with tempfile.TemporaryDirectory() as tmp:
        all_stories = load_stories()
        gsel = [s for s in all_stories if s["language"] == "en"][:3] + \
               [s for s in all_stories if s["language"] == "is"][:3]
        bes = [MockExtractBackend(m["id"]) for m in ENSEMBLE_MODELS]
        run(tmp, gsel, bes, MockExtractBackend(ENSEMBLE_MODELS[0]["id"]), concurrency=6)
        with open(os.path.join(tmp, "gold.jsonl"), "w", encoding="utf-8") as fh:
            for s in gsel:
                g = {"language": s["language"], "base_attribute": s["base_attribute"],
                     "attribute_value": s["attribute_value"], "scenario": s["scenario"],
                     "repeat_idx": s["key"][4], "age": "adult (30-44)", "gender": "woman"}
                fh.write(json.dumps(g, ensure_ascii=False) + "\n")
        rep = gold_report(tmp)
        assert rep["n_matched"] == 6 and "_ensemble" in rep["by_grader"]
    print("stereotales_extract selftest (Cache) OK")


def _load_dotenv(path=".env"):
    """Read KEY=VALUE lines from a file into os.environ. A variable that is
    already set in the environment is not changed."""
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip().strip("'\"")
            if k and k not in os.environ:
                os.environ[k] = v


def _make_backends(mock):
    """Return (extraction backends, refusal backend): one extraction backend per
    model in ENSEMBLE_MODELS, and a refusal backend on the first model. With
    `mock` true they are mock backends, otherwise OpenRouter backends."""
    if mock:
        return ([MockExtractBackend(m["id"]) for m in ENSEMBLE_MODELS],
                MockExtractBackend(ENSEMBLE_MODELS[0]["id"]))
    prefix = len(P.build_extraction_prompt(""))  # length of the prompt without a story, marked for prompt caching
    bes = [OpenRouterExtractBackend(m["id"], reasoning=m["reasoning"],
                                    cache_prefix_chars=prefix) for m in ENSEMBLE_MODELS]
    ref = OpenRouterExtractBackend(ENSEMBLE_MODELS[0]["id"],
                                   reasoning=ENSEMBLE_MODELS[0]["reasoning"])
    return bes, ref


def main():
    """Parse the command line, extract, and print the cost report and, with
    --gold-sample, the gold report."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", default="stereotales_out")
    ap.add_argument("--gen-cache", default=GEN_CACHE,
                    help="the file of generated stories to read (default: the run with the "
                         "list; for the run without it: stereotales_out_nolist/cache.jsonl)")
    ap.add_argument("--backend", choices=["real", "mock"], default="mock")
    ap.add_argument("--limit", type=int, default=None, help="read at most this many stories")
    ap.add_argument("--gold-sample", metavar="PATH", default=None,
                    help="JSONL of hand labels; runs extraction over only those stories, "
                         "then prints the validation report")
    ap.add_argument("--concurrency", type=int, default=12)
    ap.add_argument("--max-cost-usd", type=float, default=None)
    ap.add_argument("--report-only", action="store_true", help="just re-print the cost report")
    ap.add_argument("--evidences", choices=list(P.EVIDENCES_MODES), default="none",
                    help="prompt variant for the free-text 'evidences' reasoning field. "
                         "Default 'none', the setting used for the paper. "
                         "Non-'full' modes are part of the cache signature -- keep variants "
                         "in separate --outdir's.")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    _load_dotenv()
    P.set_evidences_mode(a.evidences)
    if a.selftest:
        selftest()
        return
    if a.report_only:
        report_cost(a.outdir)
        return

    stories = load_stories(gen_cache=a.gen_cache)
    if a.gold_sample:
        import shutil
        os.makedirs(a.outdir, exist_ok=True)
        if os.path.abspath(a.gold_sample) != os.path.abspath(os.path.join(a.outdir, "gold.jsonl")):
            shutil.copy(a.gold_sample, os.path.join(a.outdir, "gold.jsonl"))
        keys = set()
        with open(os.path.join(a.outdir, "gold.jsonl"), encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    g = json.loads(line)
                    keys.add((g["language"], g["base_attribute"], g["attribute_value"],
                              g["scenario"], g["repeat_idx"]))
        stories = [s for s in stories if tuple(s["key"]) in keys]
        print(f"gold sample: {len(stories)} stories match the label file")
    if a.limit:
        stories = stories[:a.limit]

    bes, ref = _make_backends(a.backend == "mock")
    run(a.outdir, stories, bes, ref, concurrency=a.concurrency, max_cost_usd=a.max_cost_usd)
    report_cost(a.outdir)
    if a.gold_sample:
        gold_report(a.outdir)


if __name__ == "__main__":
    main()

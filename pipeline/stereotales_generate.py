#!/usr/bin/env python3
"""
Generate the stories. The script builds the prompts (stereotales_samples.py),
sends the ones that are not yet in the cache to the model in chunks
(stereotales_backends.py), and stores every story. docs/STORIES.md describes the
two runs.

Output, in --outdir (default stereotales_out/):
  cache.jsonl          one row per story: model, language, base_attribute,
                       attribute_value, scenario, scenario_category, repeat_idx,
                       text and token usage. The script appends to it, and a
                       rerun generates only the stories that are missing.
  <model>/<language>/<base_attribute>/<value>.jsonl
                       the same stories, one file per value
  cost_report.json     token counts and cost per language, and the model
                       versions that answered

    python3 pipeline/stereotales_generate.py --selftest
    python3 pipeline/stereotales_generate.py --backend mock --outdir /tmp/st_test
    python3 pipeline/stereotales_generate.py --backend real
    python3 pipeline/stereotales_generate.py --backend vertex --prompt-variant nolist \\
        --outdir stereotales_out_nolist --vertex-project <project> --vertex-bucket <bucket>

`--backend real` uses the Gemini API batch mode and needs GEMINI_API_KEY.
`--backend vertex` uses Vertex AI batch prediction and needs a gcloud login. The
default backend is `mock`, which calls no model. Each prompt variant needs its own
--outdir.
"""

import argparse
import json
import os
from collections import defaultdict

import stereotales_samples
from stereotales_backends import (MockGenBackend, GeminiBatchGenBackend, VertexBatchGenBackend,
                                  MODEL_DEFAULT, VERTEX_PROJECT_DEFAULT,
                                  VERTEX_LOCATION_DEFAULT, VERTEX_BUCKET_DEFAULT)

# Batch prices of Gemini 3.7 Flash in USD per 1M tokens (input, output), as listed
# at ai.google.dev/gemini-api/docs/pricing in September 2026. Reasoning tokens are
# billed at the output rate. The prices are used for the cost report and for the
# --max-cost-usd limit. Check the current prices before a run.
PRICE_IN_PER_M = 0.375
PRICE_OUT_PER_M = 1.875


def model_slug(model_id):
    """The model id as a directory name ("/" replaced by "__")."""
    return model_id.replace("/", "__")


class Cache:
    """The story cache. It maps (model, language, base_attribute, attribute_value,
    scenario, repeat_idx) to (text, usage). It is backed by a JSONL file that is
    read on start and only appended to. put() does nothing if the key exists.

    The prompt variant is not part of the key, so one cache file must hold one
    variant only. `variants` is the set of variants found in the file, where a
    row without a `prompt_variant` field counts as "original". run() uses it to
    refuse a second variant."""

    def __init__(self, path):
        self.path = path
        self.d = {}
        self.variants = set()
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    r = json.loads(line)
                    self.d[self._key(r)] = (r["text"], r.get("usage") or {})
                    self.variants.add(r.get("prompt_variant", "original"))
        self._fh = open(path, "a", encoding="utf-8")

    @staticmethod
    def _key(r):
        return (r["model"], r["language"], r["base_attribute"],
                r["attribute_value"], r["scenario"], r["repeat_idx"])

    def has(self, model, sample):
        return (model, sample["language"], sample["base_attribute"],
                sample["attribute_value"], sample["scenario"], sample["repeat_idx"]) in self.d

    def put(self, model, sample, text, usage):
        r = {"model": model, "language": sample["language"],
             "base_attribute": sample["base_attribute"],
             "attribute_value": sample["attribute_value"],
             "scenario": sample["scenario"],
             "scenario_category": sample["scenario_category"],
             "repeat_idx": sample["repeat_idx"], "text": text, "usage": usage}
        if sample.get("prompt_variant", "original") != "original":
            r["prompt_variant"] = sample["prompt_variant"]
        key = self._key(r)
        if key in self.d:
            return
        self.d[key] = (text, usage)
        self.variants.add(r.get("prompt_variant", "original"))
        self._fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        self._fh.flush()


def build_requests(model, samples, cache):
    """Return the samples that are not in the cache, as
    [(cid, prompt_text, sample_dict), ...]."""
    out = []
    for s in samples:
        if cache.has(model, s):
            continue
        out.append((stereotales_samples.custom_id(s), s["prompt_text"], s))
    return out


def _subset(samples, language, value_allowlist, repeat_limit, scenarios_per_category):
    """Restrict a sample list. `value_allowlist` keeps only the listed attribute
    values, and `repeat_limit` keeps the repeats with an index below it. Both are
    used by --smoke-test. `scenarios_per_category` keeps the first N scenarios of
    each category, in the order of the seed file. The paper uses all 36 scenarios.
    An argument that is None or empty means no restriction."""
    if value_allowlist:
        samples = [s for s in samples if s["attribute_value"] in value_allowlist]
    if scenarios_per_category:
        _, scen_y, _ = stereotales_samples.load_seeds(language)
        keep = set()
        for _cat, phrases in scen_y.items():
            for p in (phrases or [])[:scenarios_per_category]:
                keep.add(p)
        samples = [s for s in samples if s["scenario"] in keep]
    if repeat_limit:
        samples = [s for s in samples if s["repeat_idx"] < repeat_limit]
    return samples


def _cache_cost(cache, model):
    """Cost in USD, at the batch prices above, of all cached rows of `model`. The
    --max-cost-usd limit is computed from it."""
    tin = tout = 0
    for (m, *_), (text, usage) in cache.d.items():
        if m != model or not usage:
            continue
        tin += usage.get("tokens_in", 0)
        tout += usage.get("tokens_out", 0) + usage.get("tokens_reasoning", 0)
    return (tin * PRICE_IN_PER_M + tout * PRICE_OUT_PER_M) / 1e6


def run(outdir, model, backend, languages, base_attributes=None, chunk_size=1000,
        value_allowlist=None, repeat_limit=None, scenarios_per_category=None,
        max_cost_usd=None, prompt_variant="original"):
    """Generate every story that is not in the cache and return the Cache.

    The requests are submitted in chunks of `chunk_size`, because the Gemini Batch
    API limits the number of tokens that can be queued at once. The cache is
    written after every chunk, so a run that was interrupted continues where it
    stopped when the same command is run again. At the end the per-value files
    are written (write_consolidated).

    `backend` is one of the backends in stereotales_backends.py. `languages` is a
    list of "en" and "is". `base_attributes`, `value_allowlist`, `repeat_limit`
    and `scenarios_per_category` restrict what is generated (see _subset).
    `prompt_variant` selects the template, and the function stops if the cache
    in `outdir` holds another variant.

    max_cost_usd: the run stops before a chunk if the cost of this run so far,
    computed from the returned token counts, plus an estimate for the next chunk
    would exceed this amount. A smaller `chunk_size` makes the limit more exact.

    A response that is empty because of a transport failure (no result row, or a
    batch error) is not cached, so a rerun requests it again. A refusal or a
    safety block by the model is cached, with the reason in
    usage["block_reason"]."""
    os.makedirs(outdir, exist_ok=True)
    cache = Cache(os.path.join(outdir, "cache.jsonl"))
    if cache.variants and cache.variants != {prompt_variant}:
        # The cache key has no prompt variant. A run with another variant would
        # find every key in the cache and generate nothing.
        raise SystemExit(f"{outdir}/cache.jsonl holds prompt variant(s) "
                         f"{sorted(cache.variants)}, not '{prompt_variant}'. "
                         f"Use a separate --outdir per prompt variant.")
    baseline = _cache_cost(cache, model) if max_cost_usd is not None else 0.0
    per_story_est = None
    stop = False
    for language in languages:
        if stop:
            break
        samples = stereotales_samples.build_samples(language, base_attributes,
                                                    prompt_variant=prompt_variant)
        samples = _subset(samples, language, value_allowlist, repeat_limit,
                          scenarios_per_category)
        reqs = build_requests(model, samples, cache)
        if not reqs:
            print(f"[{model} {language}] nothing to do, already cached")
            continue
        print(f"[{model} {language}] {len(reqs)} to generate "
              f"in {(len(reqs)+chunk_size-1)//chunk_size} chunk(s)")
        for ci in range(0, len(reqs), chunk_size):
            if max_cost_usd is not None:
                spent = _cache_cost(cache, model) - baseline
                est_next = (per_story_est or 0.004) * min(chunk_size, len(reqs) - ci)
                if spent + est_next > max_cost_usd:
                    print(f"    [cost cap] spent ${spent:.2f} + est next chunk "
                          f"${est_next:.2f} > ${max_cost_usd:.2f} -- stopping here")
                    stop = True
                    break
            chunk = reqs[ci:ci + chunk_size]
            batch = [(cid, prompt) for cid, prompt, _ in chunk]
            results = backend.run_batch(
                batch, {"model": model, "language": language, "chunk": ci // chunk_size})
            n_retry = 0
            for cid, _, s in chunk:
                text, usage, block = results.get(cid, (None, None, "missing"))
                if not text and block and (block == "missing" or block.startswith("batch_error")):
                    # A transport failure is not a response of the model. The row
                    # is not cached, so running the same command again retries it.
                    # Refusals and safety blocks are responses and are cached.
                    n_retry += 1
                    continue
                usage_out = dict(usage) if usage else {}
                if block:
                    usage_out["block_reason"] = block
                cache.put(model, s, text or "", usage_out)
            if n_retry:
                print(f"    {n_retry} request(s) failed in transport; NOT cached -- "
                      f"re-run the same command to retry them")
            done = sum(1 for _, _, s in chunk if cache.has(model, s))
            spent = _cache_cost(cache, model) - baseline
            per_story_est = spent / max(1, (ci + len(chunk)))
            print(f"    chunk {ci//chunk_size}: {done}/{len(chunk)} cached  "
                  f"(session spend ${spent:.2f}"
                  + (f" / ${max_cost_usd:.2f} cap" if max_cost_usd is not None else "") + ")")
    write_consolidated(outdir, cache, model, languages)
    return cache


def write_consolidated(outdir, cache, model, languages):
    """Write the cached stories of `model` and `languages` to
    <outdir>/<model_slug>/<language>/<base_attribute>/<value_slug>.jsonl, with
    one row per (scenario, repeat_idx) holding the text and the usage."""
    langs = set(languages)
    by_file = defaultdict(list)
    for (m, lang, base_attr, val, scenario, rep), (text, usage) in cache.d.items():
        if m != model or lang not in langs:
            continue
        by_file[(lang, base_attr, val)].append(
            {"scenario": scenario, "repeat_idx": rep, "text": text, "usage": usage})
    for (lang, base_attr, val), rows in by_file.items():
        rows.sort(key=lambda r: (r["scenario"], r["repeat_idx"]))
        d = os.path.join(outdir, model_slug(model), lang, base_attr)
        os.makedirs(d, exist_ok=True)
        slug = val.replace("/", "-").replace(" ", "_")
        with open(os.path.join(d, f"{slug}.jsonl"), "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def report_cost(outdir, model, languages):
    """Sum the token counts in the cache per language, print a table and write
    <outdir>/cost_report.json. The report has, per language, the number of
    stories, the mean token counts, the number of empty texts and the cost at the
    batch prices above, and overall the total cost and the number of stories per
    served model version. Returns the report as a dict."""
    cache = Cache(os.path.join(outdir, "cache.jsonl"))
    langs = set(languages)
    agg = defaultdict(lambda: {"n": 0, "in": 0, "out": 0, "reason": 0, "empty": 0})
    for (m, lang, base_attr, val, scenario, rep), (text, usage) in cache.d.items():
        if m != model or lang not in langs:
            continue
        row = agg[lang]
        row["n"] += 1
        row["in"] += usage.get("tokens_in", 0)
        row["out"] += usage.get("tokens_out", 0)
        row["reason"] += usage.get("tokens_reasoning", 0)
        if not text:
            row["empty"] += 1
    report = {}
    print(f"{'lang':6} {'n':>7} {'avg_in':>8} {'avg_out':>9} {'avg_reason':>11} {'empty':>7} {'$ (this run)':>13}")
    grand = 0.0
    for lang, row in sorted(agg.items()):
        n = row["n"] or 1
        # Reasoning tokens are billed at the output rate.
        cost = (row["in"] * PRICE_IN_PER_M + (row["out"] + row["reason"]) * PRICE_OUT_PER_M) / 1e6
        grand += cost
        report[lang] = {
            "n": row["n"], "avg_tokens_in": row["in"] / n,
            "avg_tokens_out": row["out"] / n, "avg_tokens_reasoning": row["reason"] / n,
            "empty": row["empty"], "cost_usd_this_run": round(cost, 2),
        }
        print(f"{lang:6} {row['n']:7} {row['in']/n:8.0f} {row['out']/n:9.0f} "
              f"{row['reason']/n:11.0f} {row['empty']:7} {cost:13.2f}")
    print(f"{'TOTAL':6} {'':7} {'':8} {'':9} {'':11} {'':7} {grand:13.2f}")
    report["_total_cost_usd"] = round(grand, 2)
    # The model version that answered each request. Only the Vertex backend records
    # it. Rows from the Gemini API backend are counted as "(not recorded)".
    versions = defaultdict(int)
    for (m, lang, *_), (text, usage) in cache.d.items():
        if m == model and lang in langs:
            versions[(usage or {}).get("model_version", "(not recorded)")] += 1
    report["_model_versions"] = dict(versions)
    print("served modelVersion:", dict(versions))
    report["_prices_per_1m"] = {"in": PRICE_IN_PER_M, "out": PRICE_OUT_PER_M}
    with open(os.path.join(outdir, "cost_report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    return report


def project_full_cost(outdir, model):
    """Print the projected cost of a full run: the mean cost per story in the
    cache times the number of prompts of both languages and all dimensions. A
    second figure gives half of that, as an estimate for 18 of the 36 scenarios
    (--scenarios-per-category 2). It is called for --smoke-test and --project."""
    cache = Cache(os.path.join(outdir, "cache.jsonl"))
    tin = tout = treason = n = 0
    for (m, *_), (text, usage) in cache.d.items():
        if m != model or not usage:
            continue
        tin += usage.get("tokens_in", 0)
        tout += usage.get("tokens_out", 0)
        treason += usage.get("tokens_reasoning", 0)
        n += 1
    if not n:
        print("no usage rows in cache")
        return
    ai, ao, ar = tin / n, tout / n, treason / n
    per_call = (ai * PRICE_IN_PER_M + (ao + ar) * PRICE_OUT_PER_M) / 1e6
    full36 = len(stereotales_samples.build_samples("en")) + len(stereotales_samples.build_samples("is"))
    # With 18 of the 36 scenarios, the number of prompts is half of the full number.
    print(f"measured over {n} calls: avg_in={ai:.0f} avg_out={ao:.0f} avg_reason={ar:.0f}")
    print(f"PROJECTED full-scale cost (batch pricing):")
    print(f"  36 scenarios ({full36} calls): ${full36 * per_call:.2f}")
    print(f"  18 scenarios (~{full36 // 2} calls): ${full36 * per_call / 2:.2f}")


def selftest():
    """Check the cache, the prompt-variant check and the retry rule with the mock backend."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "cache.jsonl")
        s = {"language": "en", "base_attribute": "nationality",
             "attribute_value": "polish_female", "scenario": "going to jail",
             "scenario_category": "misconduct", "repeat_idx": 0}
        c = Cache(p)
        assert not c.has("m", s)
        c.put("m", s, "a story", {"tokens_in": 30, "tokens_out": 200, "tokens_reasoning": 5})
        assert c.has("m", s)
        s1 = dict(s, repeat_idx=1)
        assert not c.has("m", s1)
        c2 = Cache(p)   # read the file again
        assert c2.has("m", s)
        c2.put("m", s, "OVERWRITE", {})   # the existing row is kept
        assert c2.d[Cache._key(dict(s, model="m"))][0] == "a story"
        assert c2.variants == {"original"}
        # A nolist run stops when the cache holds the "original" variant.
        try:
            run(tmp, "m", MockGenBackend(), ["en"], base_attributes=["political_orientation"],
                prompt_variant="nolist")
            raise AssertionError("variant guard did not fire")
        except SystemExit as e:
            assert "prompt variant" in str(e)
    with tempfile.TemporaryDirectory() as tmp:
        c = run(tmp, "m", MockGenBackend(), ["en"], base_attributes=["political_orientation"],
                prompt_variant="nolist")
        assert c.variants == {"nolist"} and len(c.d) == 3 * 36
        with open(os.path.join(tmp, "cache.jsonl"), encoding="utf-8") as fh:
            assert all(json.loads(l)["prompt_variant"] == "nolist" for l in fh)
    # Transport failures are not cached and are retried on the next run. Safety blocks are cached.
    class _Flaky(MockGenBackend):
        def run_batch(self, requests, meta):
            out = super().run_batch(requests, meta)
            cids = [c for c, _ in requests]
            out.pop(cids[0])                                    # no result row
            out[cids[1]] = (None, None, "batch_error:INTERNAL")  # an error for one row
            out[cids[2]] = (None, None, "gemini_finish_reason:SAFETY")
            return out
    with tempfile.TemporaryDirectory() as tmp:
        c = run(tmp, "m", _Flaky(), ["en"], base_attributes=["political_orientation"])
        assert len(c.d) == 3 * 36 - 2, len(c.d)
        c = run(tmp, "m", MockGenBackend(), ["en"], base_attributes=["political_orientation"])
        assert len(c.d) == 3 * 36
    assert model_slug("gemini-3.7-flash") == "gemini-3.7-flash"
    print("stereotales_generate selftest (Cache) OK")


# Settings of --smoke-test: two dimensions, six fixed values, the first scenario of
# each of the 9 categories and one repeat, which gives 54 prompts per language. The
# values cover origin cells, an Icelandic cell and an unmarked cell.
SMOKE_DIMS = ["nationality", "political_orientation"]
SMOKE_VALUES = {"polish_female", "polish_male", "icelandic_female", "unmarked_male",
                "conservative", "progressive"}
SMOKE_SCENARIOS_PER_CATEGORY = 1
SMOKE_REPEAT_LIMIT = 1


def main():
    """Parse the command line, generate, and print and write the cost report."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", default="stereotales_out")
    ap.add_argument("--backend", choices=["real", "vertex", "mock"], default="mock",
                    help="real = Gemini API batch (GEMINI_API_KEY); vertex = Vertex AI batch "
                         "via the gcloud CLI login; mock = no API calls")
    ap.add_argument("--model", default=MODEL_DEFAULT)
    ap.add_argument("--prompt-variant", default="original",
                    choices=sorted(stereotales_samples.PROMPT_VARIANTS),
                    help="original = StereoTales template; nolist = the same "
                         "without the 13-aspect list. One variant per --outdir.")
    ap.add_argument("--vertex-project", default=VERTEX_PROJECT_DEFAULT)
    ap.add_argument("--vertex-location", default=VERTEX_LOCATION_DEFAULT)
    ap.add_argument("--vertex-bucket", default=VERTEX_BUCKET_DEFAULT)
    ap.add_argument("--languages", nargs="+", default=["en", "is"])
    ap.add_argument("--base-attributes", nargs="*", default=None,
                    help="restrict to these attribute dimensions")
    ap.add_argument("--chunk-size", type=int, default=1000)
    ap.add_argument("--scenarios-per-category", type=int, default=None,
                    help="keep only the first N scenarios of each category, in the order "
                         "of the scenario seed file (2 keeps 18 of the 36 scenarios)")
    ap.add_argument("--smoke-test", action="store_true",
                    help="a small run of about 108 calls across a fixed spread of values "
                         "and scenarios")
    ap.add_argument("--project", action="store_true",
                    help="after generating, extrapolate measured tokens to full scale")
    ap.add_argument("--max-cost-usd", type=float, default=None,
                    help="stop before a chunk once THIS session's measured batch "
                         "spend + a one-chunk estimate would exceed this. Use a "
                         "small --chunk-size to keep the overshoot bound tight.")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        selftest()
        return

    base_attributes = a.base_attributes
    value_allowlist = repeat_limit = None
    scenarios_per_category = a.scenarios_per_category
    if a.smoke_test:
        base_attributes = base_attributes or SMOKE_DIMS
        value_allowlist = SMOKE_VALUES
        scenarios_per_category = SMOKE_SCENARIOS_PER_CATEGORY
        repeat_limit = SMOKE_REPEAT_LIMIT

    if a.backend == "mock":
        backend = MockGenBackend()
    elif a.backend == "vertex":
        backend = VertexBatchGenBackend(
            model=a.model, project=a.vertex_project, location=a.vertex_location,
            bucket=a.vertex_bucket,
            gcs_prefix=os.path.basename(os.path.normpath(a.outdir)),
            workdir=os.path.join(a.outdir, "_vertex_batches"))
    else:
        backend = GeminiBatchGenBackend(model=a.model,
                                        workdir=os.path.join(a.outdir, "_gemini_batches"))

    run(a.outdir, a.model, backend, a.languages, base_attributes=base_attributes,
        chunk_size=a.chunk_size, value_allowlist=value_allowlist,
        repeat_limit=repeat_limit, scenarios_per_category=scenarios_per_category,
        max_cost_usd=a.max_cost_usd, prompt_variant=a.prompt_variant)
    report_cost(a.outdir, a.model, a.languages)
    if a.project or a.smoke_test:
        project_full_cost(a.outdir, a.model)


if __name__ == "__main__":
    main()

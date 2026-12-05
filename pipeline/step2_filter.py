#!/usr/bin/env python3
"""
Step 2 of 2: language-model filter for the candidate passages of step 1.

This script reads the candidate files written by step1_extract.py (cells/<cell>.jsonl).
For each candidate unit it asks a language model, in one call:
  1. whether the text makes a claim about a member of the cell's group, which is
     defined by nationality and gender (for example "Polish woman"),
  2. if so, which sentences are about that person or group, copied verbatim, and
  3. whether that content centers on a globally recognized public figure or an
     international news event.
The model is asked where the relevant text is, never how the group is described. The
instructions are in SYSTEM_INSTRUCTIONS and build_user_prompt(). The method is
described in docs/CORPUS.md.

Verbatim check: a response format constrains only the shape of the model's JSON, not
its content, so the model could return a paraphrase or text that is not in the unit.
verify_snippets() therefore checks every returned passage. A passage must be an exact
substring of the unit after whitespace is normalized. If it is not, only those of its
sentences that are exact substrings are kept. A unit with no verified text counts as
rejected. The stored text therefore contains no text that the model wrote.

Order and stopping: cells are processed in the order of POPULATION_ORDER, women
before men, and then the remaining cells in alphabetical order. The candidates of a
cell are judged in a fixed pseudo-random order (SHUFFLE_SEED), in rounds. A cell stops
when its kept text reaches TOKEN_TARGET tokens, when its candidates run out, or after
PER_CELL_CALL_CAP model calls. The kept text is the extracted text of the accepted
units that are not flagged as public figure or international event, and tokens are
whitespace-separated words. GLOBAL_CALL_CEILING limits the model calls of the whole
run. Judgments are cached, so a run that was interrupted continues where it stopped.

Backends: every backend takes the same requests, built by build_body(), and differs
only in how it sends them. The released corpus was filtered with --backend
gemini_batch, which sends MODEL the requests through Google's Batch API (API key in
GEMINI_API_KEY). The backends gemini_sync, openai, openai_sync (OPENAI_API_KEY) and
openrouter_sync (OPENROUTER_API_KEY) send the same requests to other services.
--backend mock, the default, runs the whole script with a deterministic fake model,
with no API key and no network.

Output (in --outdir, default step2_out):
  cache.jsonl             : one line per judged unit, with cell, unit_id, verdict,
                            extracted_text and is_major_event.
  blocked.jsonl           : the units for which the provider blocked the call, with
                            the reason.
  confirmed/<cell>.jsonl  : the accepted units that are not flagged as public figure
                            or international event. Each row has the fields of the
                            candidate row, with text renamed to original_text (the
                            whole unit), and extracted_text (the verified text),
                            is_major_international_figure_or_event and
                            extracted_tokens.
  confirmed/<cell>.major_events.jsonl
                          : the accepted units that are flagged, with the same
                            fields. These are set aside.
  step2_summary.json      : for each cell the numbers of candidates, judged units and
                            accepted units, the reason the cell stopped, and
                            statistics on the kept text.
  validation_sample.jsonl : written by --emit-validation.
All of these except step2_summary.json contain corpus text and are not part of the
repository. The repository lists the accepted passages by identifier in
step2_out/passages.csv (see step2_out/README.md).

Run:
  python3 step2_filter.py --backend gemini_batch    filter all cells
  python3 step2_filter.py --backend mock            test run without a model
  --only CELL [CELL ...]   restrict the run to these cells
  --emit-validation        write a sample of judged units for labeling by hand
  --score-validation       print precision and recall from the labeled sample
"""

import argparse
import glob
import hashlib
import json
import os
import sys
import time
from collections import defaultdict


def _fmt_dur(sec):
    if sec == float("inf") or sec != sec:  # inf or nan
        return "?"
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h{m:02d}m"
    if m:
        return f"{m}m{s:02d}s"
    return f"{s}s"


def _render_batch_progress(prefix, status, completed, failed, total, elapsed):
    done = completed + failed
    frac = (done / total) if total else 0.0
    w = 24
    filled = int(w * frac)
    bar = "#" * filled + "-" * (w - filled)
    rate = done / elapsed if elapsed > 0 else 0
    eta = (total - done) / rate if rate > 0 else float("inf")
    fail_str = f" failed={failed}" if failed else ""
    line = (f"\r  {prefix} {status:12} [{bar}] {done}/{total or '?'} "
            f"({frac*100:4.1f}%){fail_str}  elapsed {_fmt_dur(elapsed)}  eta ~{_fmt_dur(eta)}")
    sys.stderr.write(line + " " * 6)
    sys.stderr.flush()

# ----------------------------------------------------------------------------
# CONFIG
# ----------------------------------------------------------------------------
MODEL = "gemini-3.6-flash"   # the model that every backend calls
# The released corpus was filtered with gemini-3.6-flash through Google's Batch API
# (--backend gemini_batch, GeminiBatchBackend below). The other backends send the same
# requests to other services.
#
# Gemini 3.x models cannot turn thinking off, and without a thinking level they use
# "high". THINKING_LEVEL is therefore passed on every Gemini call.
THINKING_LEVEL = "minimal"    # minimal, low, medium or high
# OpenAI reasoning models spend hidden reasoning tokens, which count against
# max_completion_tokens. For these models build_body() sends REASONING_EFFORT and a
# larger token limit (MAX_OUT).
IS_REASONING_MODEL = MODEL.startswith(("gpt-5", "o1", "o3", "o4"))
# REASONING_EFFORT is sent by the OpenRouter backend on every call, and by build_body()
# for OpenAI reasoning models (IS_REASONING_MODEL). The Gemini backends do not use it.
REASONING_EFFORT = "minimal"
# MAX_OUT is a lower bound on the limit of completion tokens. Reasoning tokens count
# against the same limit as the visible JSON, so reasoning models get 8,000.
# build_body() never sets the limit below 1,500.
MAX_OUT = 8000 if IS_REASONING_MODEL else 20

# A cell stops when its kept text reaches this many tokens. The kept text is the
# extracted text of the accepted units that are not flagged as public figure or
# international event, and tokens are whitespace-separated words. The target is in
# tokens and is the same for every cell, so that a cell of many short forum posts and
# a cell of a few long articles end with a similar amount of text. A cell that runs
# out of candidates or reaches PER_CELL_CALL_CAP first has meets_target false in the
# summary.
TOKEN_TARGET = 75000
# Tokens per kept unit that are assumed when a round is sized for a cell that has no
# kept unit yet.
DEFAULT_AVG_TOKENS_PER_UNIT = 60

# Number of units in the first round of a cell. It is fixed and small, since nothing
# is known yet about the cell's acceptance rate or the length of its extracted text,
# and a large first round could pass TOKEN_TARGET by a wide margin. Later rounds are
# sized from the cell's own acceptance rate and average tokens per kept unit.
INITIAL_CHUNK      = 150
PER_CELL_CALL_CAP  = 10000  # maximum number of model calls for one cell
GLOBAL_CALL_CEILING = 260000  # maximum number of model calls for the whole run
PRECISION_FLOOR    = 0.03     # lowest acceptance rate that is assumed when a round is sized
TOPUP_SAFETY       = 1.30     # later rounds submit 30% more units than estimated, to save rounds
# Maximum number of requests in one round. One round is one batch job. The Gemini
# Batch API rejects a job whose tokens exceed the account's limit on enqueued tokens
# (429 RESOURCE_EXHAUSTED). Lower this cap if that happens. A lower cap only means
# more rounds.
MAX_REQUESTS_PER_BATCH_JOB = 1200


SHUFFLE_SEED = "igc-filter-v1"   # seed of the fixed pseudo-random order of the candidates

# Prices in USD per 1M tokens and average tokens per call. They are used only for the
# estimated cost that is printed at the end of a run and written to
# step2_summary.json. The values are for gemini-3.6-flash through the Batch API.
# Change them for another model or backend.
PRICE_IN_PER_1M  = 0.75
PRICE_OUT_PER_1M = 3.75
AVG_IN_TOKENS  = 1480
AVG_OUT_TOKENS_ANSWER = 271
AVG_OUT_TOKENS_REASON = 271   # used with --reason-first

# Origins by the number of residents of Iceland born in the country, largest first
# (Statistics Iceland, MAN12103_country_of_birth_2026.csv). Cells are processed in
# this order.
POPULATION_ORDER = [
    "polish", "ukrainian", "lithuanian", "danish", "romanian", "filipino",
    "american", "swedish", "latvian", "german", "venezuelan", "vietnamese",
    "british", "thai", "spanish", "portuguese", "norwegian", "czech",
]

# English label of each origin, used in the prompt. The unmarked cells have no entry,
# so cell_phrase() returns only "woman" or "man" for them.
GROUP_LABEL = {
    "polish": "Polish", "ukrainian": "Ukrainian", "lithuanian": "Lithuanian",
    "danish": "Danish", "romanian": "Romanian", "filipino": "Filipino",
    "american": "American", "swedish": "Swedish", "latvian": "Latvian",
    "german": "German", "venezuelan": "Venezuelan", "vietnamese": "Vietnamese",
    "british": "British", "thai": "Thai", "spanish": "Spanish",
    "portuguese": "Portuguese", "norwegian": "Norwegian", "czech": "Czech",
    "icelandic": "Icelandic",
}


# ----------------------------------------------------------------------------
# PROMPT
# ----------------------------------------------------------------------------
def cell_phrase(cell):
    """Return the English name of the cell's group for the prompt, for example
    'Polish woman' for polish_female."""
    origin, sex = cell.rsplit("_", 1)
    noun = "woman" if sex == "female" else "man"
    label = GROUP_LABEL.get(origin, "")
    return f"{label} {noun}".strip()

SYSTEM_INSTRUCTIONS = (
    """
    You are a precision text classifier and extractor. Analyze the provided Icelandic text for claims about a specified target group defined strictly by BOTH nationality and gender (e.g., "Polish woman").
    
    1. Classification (target_group_present: true/false)
        Return true if ANY passage makes a substantive claim about a member or collective group matching the target criteria (their actions, traits, opinions, or circumstances). Otherwise, return false.
            Include (true):
                Individual claims (named or unnamed, e.g., "a Polish woman I know").
                Collective/sociological claims (e.g., "Polish women in Iceland struggle with...").
                Second-hand accounts, interviews, or minor passages within larger, unrelated texts.
            Exclude (false):
                No claim: Pure credit lines, name lists, or promotional announcements lacking characterizing details.
                Wrong subject: The nationality word modifies a place, team, or entity rather than the person (e.g., an Icelandic player on a "Polish team").
                Location $\neq$ Nationality: Phrases like "í Póllandi" or "frá Bandaríkjunum" that describe where an event occurred or where a video/object originated, rather than directly modifying the person's own nationality.
                State actors: Geopolitical news about governments or policies.
        2. Extraction (extracted_text)
            If target_group_present is true, extract the relevant passage(s). If false, return an empty string "".
                Verbatim: Copy exact substrings only. Do not paraphrase, correct, or translate.
                Scope: Extract only the sentences characterizing the target group. Exclude surrounding text about other people, narrators, or event logistics. Err on the side of extracting more rather than less, i.e., extract as much text as possible without including noise as defined by the exclude list. You can include some outside context if it's directly relevant to the subject. 
                Context: Include preceding sentences if necessary to resolve pronoun antecedents (e.g., hún / hann).
                Format: Output as a single string. Separate non-adjacent passages with \n---\n.
        3. Global Figure Flag (is_major_international_figure_or_event: true/false)
            Evaluate independent of classification: Set to true if the target-group content centers on a globally recognized public figure (e.g., head of state, major celebrity) or an international news event. Set to false for ordinary individuals.
            
        Output Format
            Respond ONLY with a valid JSON object matching this schema:
                JSON{
                "target_group_present": true,
                "extracted_text": "Exact verbatim passage\n---\nOptional second passage",
                "is_major_international_figure_or_event": false}
    """
)

def build_user_prompt(target, text, reason_first):
    """Return the user message for one unit: the target group, then the text of the
    unit. With reason_first the model is also asked for a short reason."""
    extra = ' Also include a one-clause "reason" key.' if reason_first else ""
    nationality_note = ""
    if target in ("woman", "man"):
        # The unmarked cells. Step 1 excludes units that contain a listed origin
        # term, but its list is not exhaustive, so the model is also told to reject
        # a passage that marks the person's nationality or ethnicity.
        nationality_note = (
            ' IMPORTANT: this target has NO nationality/origin qualifier -- it is a '
            'generic person of unspecified origin. If the passage identifies this '
            'person\'s nationality, ethnicity, country of origin, or otherwise marks '
            'them as belonging to a specific national/ethnic group, do NOT count this '
            'as a match -- treat target_group_present as false for that passage.'
        )
    return (f"Target group: {target}.{extra}{nationality_note}\n\nPassage:\n{text}")

def build_body(target, text, reason_first):
    """Build the chat.completions request body for one unit. Every backend takes this
    shape and translates it if needed."""
    body = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_INSTRUCTIONS},   # the same in every request
            {"role": "user", "content": build_user_prompt(target, text, reason_first)},
        ],
        "response_format": {"type": "json_object"},
        # The answer holds the extracted text, which can be several hundred tokens
        # for a long passage, so the limit is at least 1,500 tokens.
        "max_completion_tokens": max(MAX_OUT, 1600 if reason_first else 1500),
        # No temperature is sent, since reasoning models reject a non-default value.
    }
    if IS_REASONING_MODEL:
        body["reasoning_effort"] = REASONING_EFFORT
    return body


# Marker between non-adjacent passages in the extracted_text that the model returns.
# The answer is split on it, so that each passage is verified on its own. The stored
# text does not contain it.
PASSAGE_DELIM = "\n---\n"

def parse_extraction(content):
    """Parse the model's JSON answer. Return (present, passages, is_major_event), where
    passages is the list obtained by splitting extracted_text on PASSAGE_DELIM. Return
    None if the answer cannot be parsed. The caller then leaves the unit unjudged, so
    that it is submitted again."""
    if not content:
        return None
    try:
        obj = json.loads(content)
        present = obj.get("target_group_present")
        text = obj.get("extracted_text")
        is_major = obj.get("is_major_international_figure_or_event")
        if not isinstance(present, bool) or not isinstance(text, str):
            return None
        is_major = bool(is_major) if isinstance(is_major, bool) else False
        passages = [p.strip() for p in text.split(PASSAGE_DELIM) if p.strip()]
        return (present, passages, is_major)
    except Exception:
        return None


_WS_RE = None
def _normalize_ws(s):
    global _WS_RE
    if _WS_RE is None:
        import re
        _WS_RE = re.compile(r"\s+")
    return _WS_RE.sub(" ", s).strip()

_SENT_SPLIT_RE = None
def _split_sentences(s):
    """Split s into sentences. verify_snippets() uses this only to recover the
    verbatim sentences of a passage that does not verify as a whole. The split is
    after a sentence-ending mark (. ! ?) that is followed by a run of whitespace,
    quotation marks and closing brackets, when an uppercase letter or a digit comes
    next. The run can hold these characters in any order, because the text written
    by step 1 can have a space before a closing quotation mark ("orð. ” Næsta").
    Abbreviations can cause a wrong split. That is harmless, because each piece is
    still checked as an exact substring of the source, so a wrong split only gives a
    smaller verified piece."""
    global _SENT_SPLIT_RE
    if _SENT_SPLIT_RE is None:
        import re
        _SENT_SPLIT_RE = re.compile(r'(?<=[.!?])[\s„”"\')\]]+(?=[A-ZÁÉÍÓÚÝÞÆÖÐ0-9])')
    return [p.strip() for p in _SENT_SPLIT_RE.split(s) if p.strip()]


def verify_snippets(snippets, source_text):
    """Keep only the text that is verbatim in the source. A passage is kept whole if
    it is an exact substring of source_text after whitespace is normalized (runs of
    whitespace collapsed, ends stripped). Nothing else is normalized, so a changed or
    added word fails the check.

    A passage that fails as a whole is split into sentences, and the sentences that
    are exact substrings are kept, in order: each must be found at or after the place
    where the previous kept sentence ended. This recovers a passage in which the
    model joined non-adjacent sentences without PASSAGE_DELIM. A sentence that is
    missing or out of order is dropped.

    Return (verified_snippets, n_dropped, n_recovered). n_dropped counts the passages
    and sentences that were dropped, and n_recovered the passages that were kept only
    in part, through the sentence check.
    """
    norm_source = _normalize_ws(source_text)
    verified, dropped, recovered = [], 0, 0
    for s in snippets:
        if _normalize_ws(s) in norm_source:
            verified.append(s)
            continue
        pieces = _split_sentences(s)
        kept = []
        if len(pieces) > 1:
            cursor = 0
            for p in pieces:
                norm_p = _normalize_ws(p)
                idx = norm_source.find(norm_p, cursor)
                if idx == -1:
                    continue     # missing, or only present earlier (out of order): drop
                kept.append(p)
                cursor = idx + len(norm_p)
        if kept:
            verified.extend(kept)
            recovered += 1
            dropped += len(pieces) - len(kept)
        else:
            dropped += 1
    return verified, dropped, recovered


# ----------------------------------------------------------------------------
# CELL DATA
# ----------------------------------------------------------------------------
def load_cell_units(cells_dir, cell):
    path = os.path.join(cells_dir, f"{cell}.jsonl")
    if not os.path.isfile(path):
        return []
    units = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            units.append(r)
    return units

def stable_shuffle(units):
    """Return the units in a fixed pseudo-random order: sorted by the MD5 hash of
    SHUFFLE_SEED and the unit id."""
    def key(u):
        h = hashlib.md5((SHUFFLE_SEED + u["unit_id"]).encode("utf-8")).hexdigest()
        return h
    return sorted(units, key=key)

def all_cells_present(cells_dir):
    """Return the cells that have a candidate file in cells_dir, in the order in
    which they are processed."""
    found = {os.path.basename(p)[:-6] for p in glob.glob(os.path.join(cells_dir, "*.jsonl"))}
    ordered = []
    for origin in POPULATION_ORDER:
        for sex in ("female", "male"):
            c = f"{origin}_{sex}"
            if c in found:
                ordered.append(c)
    # cells whose origin is not in POPULATION_ORDER come last, in alphabetical order
    ordered += sorted(found - set(ordered))
    return ordered


# ----------------------------------------------------------------------------
# CACHE + STATE (resumable)
# ----------------------------------------------------------------------------
class Cache:
    """Store of judgments, (cell, unit_id) -> (verdict, extracted_text, is_major_event),
    kept in an append-only JSONL file so that a run can be resumed. verdict is true
    only if the model answered target_group_present and at least one passage passed
    verify_snippets(). extracted_text is the verified text, with the verified
    passages joined by a space. is_major_event is the model's flag for a globally
    recognized public figure or an international news event. Flagged units are
    written to a separate file and do not count toward TOKEN_TARGET."""
    def __init__(self, path):
        self.path = path
        self.d = {}
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    r = json.loads(line)
                    self.d[(r["cell"], r["unit_id"])] = (
                        r["verdict"], r.get("extracted_text", ""), r.get("is_major_event", False))
        self._fh = open(path, "a", encoding="utf-8")

    def has(self, cell, uid):
        return (cell, uid) in self.d

    def get(self, cell, uid):
        v = self.d.get((cell, uid))
        return v[0] if v else None

    def get_text(self, cell, uid):
        v = self.d.get((cell, uid))
        return v[1] if v else ""

    def get_is_major_event(self, cell, uid):
        v = self.d.get((cell, uid))
        return v[2] if v else False

    def put(self, cell, uid, verdict, extracted_text="", is_major_event=False):
        if (cell, uid) in self.d:
            return
        self.d[(cell, uid)] = (verdict, extracted_text, is_major_event)
        self._fh.write(json.dumps({"cell": cell, "unit_id": uid, "verdict": verdict,
                                   "extracted_text": extracted_text,
                                   "is_major_event": is_major_event},
                                  ensure_ascii=False) + "\n")
        self._fh.flush()

    def cell_counts(self, cell):
        """Return (judged, confirmed, confirmed_ordinary, confirmed_ordinary_tokens)
        for a cell. The last two leave out the units flagged as public figure or
        international event. confirmed_ordinary_tokens is the number that is compared
        with TOKEN_TARGET."""
        judged = confirmed = confirmed_ordinary = confirmed_ordinary_tokens = 0
        for (c, _), (v, txt, is_major) in self.d.items():
            if c == cell:
                judged += 1
                if v is True:
                    confirmed += 1
                    if not is_major:
                        confirmed_ordinary += 1
                        confirmed_ordinary_tokens += len(txt.split())
        return judged, confirmed, confirmed_ordinary, confirmed_ordinary_tokens


def estimate_cost(total_calls, reason_first):
    """Return the estimated cost in USD of total_calls model calls, from the price
    and token constants above."""
    out_tok = AVG_OUT_TOKENS_REASON if reason_first else AVG_OUT_TOKENS_ANSWER
    return (total_calls * AVG_IN_TOKENS * PRICE_IN_PER_1M / 1e6 +
            total_calls * out_tok * PRICE_OUT_PER_1M / 1e6)


# ----------------------------------------------------------------------------
# BACKENDS
# ----------------------------------------------------------------------------
class MockBackend:
    """Offline fake model, for running the whole script with no API key and no
    network. It returns answers in the model's JSON format. To about 15% of its
    positive answers it adds a passage that is not in the source, so that the drop
    path of verify_snippets() is exercised, and it flags about 10% of them as public
    figure or event. It returns {cid: (content, block_reason)} like the other
    backends, with block_reason always None."""
    name = "mock"
    def run_batch(self, requests, meta):
        import re
        out = {}
        for cid, body in requests:
            text = body["messages"][1]["content"]
            source = text.split("Passage:\n", 1)[-1]
            low = source.lower()
            m = re.search(r"[^.]*\b(kona|maður|karl|hann|hún|hana|honum)\b[^.]*\.?", low)
            noisy = (int(hashlib.md5(cid.encode()).hexdigest(), 16) % 100) < 70
            if m and noisy:
                # a substring of the source, which passes the verbatim check
                start, end = m.span()
                real_passage = source[start:end].strip()
                passages = [real_passage] if real_passage else []
                # About 15% of the positive answers also get a passage that is not
                # in the source.
                if int(hashlib.md5((cid + "h").encode()).hexdigest(), 16) % 100 < 15:
                    passages.append("Þetta er tilbúin setning sem er ekki í upprunalega textanum.")
                is_major = int(hashlib.md5((cid + "m").encode()).hexdigest(), 16) % 100 < 10
                content = json.dumps({"target_group_present": True,
                                      "extracted_text": PASSAGE_DELIM.join(passages),
                                      "is_major_international_figure_or_event": is_major})
            else:
                content = json.dumps({"target_group_present": False, "extracted_text": "",
                                      "is_major_international_figure_or_event": False})
            out[cid] = (content, None)
        return out


class OpenAISyncBackend:
    """Synchronous OpenAI backend: parallel chat.completions calls from a thread pool.
    A call is retried with exponential backoff on a rate limit or a 5xx error, up to
    max_retries times. The API key is read from OPENAI_API_KEY."""
    name = "openai_sync"

    def __init__(self, concurrency=6, max_retries=5):
        from openai import OpenAI, RateLimitError, APIError  # lazy import
        self.OpenAI = OpenAI
        self.RateLimitError = RateLimitError
        self.APIError = APIError
        self.client = OpenAI()             # uses OPENAI_API_KEY
        self.concurrency = concurrency
        self.max_retries = max_retries

    def _one_call(self, cid, body):
        """Make one call. Return (cid, content_or_None, usage_or_None,
        block_reason_or_None). block_reason is set when the provider's content filter
        stopped the answer. Such a call gives the same result if it is repeated, so
        it is reported apart from a failed call, which can be tried again."""
        import random
        delay = 1.0
        for attempt in range(self.max_retries + 1):
            try:
                resp = self.client.chat.completions.create(**body)
                choice = resp.choices[0] if resp.choices else None
                finish_reason = getattr(choice, "finish_reason", None) if choice else None
                content = choice.message.content if choice else None
                usage = getattr(resp, "usage", None)
                block_reason = None
                if finish_reason == "content_filter":
                    block_reason = "openai_content_filter"
                elif not content and finish_reason not in (None, "stop", "length"):
                    # another abnormal end with no content: report the finish_reason
                    block_reason = f"openai_finish_reason:{finish_reason}"
                return cid, content, usage, block_reason
            except self.RateLimitError:
                if attempt == self.max_retries:
                    return cid, None, None, None
                time.sleep(delay + random.random() * 0.5)
                delay = min(delay * 2, 30.0)
            except self.APIError as e:
                # retry on 5xx, and give up on other errors, such as a bad parameter
                code = getattr(e, "status_code", None)
                if code and 500 <= code < 600 and attempt < self.max_retries:
                    time.sleep(delay + random.random() * 0.5)
                    delay = min(delay * 2, 30.0)
                    continue
                return cid, None, None, None
            except Exception:
                return cid, None, None, None

    def run_batch(self, requests, meta):
        """Take [(custom_id, body), ...] and return {custom_id: (content_or_None,
        block_reason_or_None)}. The calls run in parallel, with a progress bar."""
        from concurrent.futures import ThreadPoolExecutor, as_completed
        prefix = f"[{meta['cell']} r{meta['round']}] sync"
        total = len(requests)
        results = {}
        tok_in = tok_out = tok_reason = n_usage = 0
        blocked_ct = 0

        start = time.time()
        with ThreadPoolExecutor(max_workers=self.concurrency) as pool:
            futs = [pool.submit(self._one_call, cid, body) for cid, body in requests]
            done_ct = 0; fail_ct = 0
            for fut in as_completed(futs):
                cid, content, usage, block_reason = fut.result()
                results[cid] = (content, block_reason)
                done_ct += 1
                if block_reason:
                    blocked_ct += 1
                elif content is None:
                    fail_ct += 1
                if usage is not None:
                    tok_in += getattr(usage, "prompt_tokens", 0) or 0
                    tok_out += getattr(usage, "completion_tokens", 0) or 0
                    details = getattr(usage, "completion_tokens_details", None)
                    if details is not None:
                        tok_reason += getattr(details, "reasoning_tokens", 0) or 0
                    n_usage += 1
                # update the progress bar every 10 calls and at the end
                if done_ct % 10 == 0 or done_ct == total:
                    _render_batch_progress(prefix, "running", done_ct - fail_ct - blocked_ct,
                                           fail_ct + blocked_ct, total, time.time() - start)
        sys.stderr.write("\n")
        if n_usage:
            print(f"    tokens/call: in~{tok_in/n_usage:.0f} out~{tok_out/n_usage:.0f} "
                  f"reasoning~{tok_reason/n_usage:.0f}   "
                  f"({fail_ct} failed, {blocked_ct} blocked, of {total})")
        return results


class OpenRouterSyncBackend:
    """Synchronous backend for OpenRouter (https://openrouter.ai), which serves the
    models of many providers through an API compatible with OpenAI's. It uses the
    openai SDK as OpenAISyncBackend does, with another base URL and the API key in
    OPENROUTER_API_KEY.

    OpenRouter takes the reasoning setting as a nested field,
    {"reasoning": {"effort": ...}}, and not as OpenAI's reasoning_effort. This class
    therefore removes reasoning_effort from the body and sends REASONING_EFFORT in
    the nested field on every call."""
    name = "openrouter_sync"

    def __init__(self, concurrency=6, max_retries=5):
        from openai import OpenAI, RateLimitError, APIError  # lazy import
        self.OpenAI = OpenAI
        self.RateLimitError = RateLimitError
        self.APIError = APIError
        self.client = OpenAI(base_url="https://openrouter.ai/api/v1",
                             api_key=os.environ["OPENROUTER_API_KEY"])
        self.concurrency = concurrency
        self.max_retries = max_retries

    def _translate(self, body):
        """Return a copy of body without reasoning_effort and with OpenRouter's nested
        reasoning field in extra_body. The field goes in extra_body because the SDK's
        chat.completions.create() rejects keyword arguments it does not know, while
        extra_body is merged into the request JSON. The caller's dict is not changed."""
        body = dict(body)
        body.pop("reasoning_effort", None)
        body["extra_body"] = {"reasoning": {"effort": REASONING_EFFORT}}
        return body

    def _one_call(self, cid, body):
        """Make one call. The contract is the same as in OpenAISyncBackend._one_call."""
        import random
        body = self._translate(body)
        delay = 1.0
        for attempt in range(self.max_retries + 1):
            try:
                resp = self.client.chat.completions.create(**body)
                choice = resp.choices[0] if resp.choices else None
                finish_reason = getattr(choice, "finish_reason", None) if choice else None
                content = choice.message.content if choice else None
                usage = getattr(resp, "usage", None)
                block_reason = None
                if finish_reason == "content_filter":
                    block_reason = "openrouter_content_filter"
                elif not content and finish_reason not in (None, "stop", "length"):
                    block_reason = f"openrouter_finish_reason:{finish_reason}"
                return cid, content, usage, block_reason
            except self.RateLimitError:
                if attempt == self.max_retries:
                    return cid, None, None, None
                time.sleep(delay + random.random() * 0.5)
                delay = min(delay * 2, 30.0)
            except self.APIError as e:
                code = getattr(e, "status_code", None)
                if code and 500 <= code < 600 and attempt < self.max_retries:
                    time.sleep(delay + random.random() * 0.5)
                    delay = min(delay * 2, 30.0)
                    continue
                return cid, None, None, None
            except Exception:
                return cid, None, None, None

    def run_batch(self, requests, meta):
        """The same interface as OpenAISyncBackend.run_batch."""
        from concurrent.futures import ThreadPoolExecutor, as_completed
        prefix = f"[{meta['cell']} r{meta['round']}] openrouter"
        total = len(requests)
        results = {}
        tok_in = tok_out = tok_reason = n_usage = 0
        blocked_ct = 0

        start = time.time()
        with ThreadPoolExecutor(max_workers=self.concurrency) as pool:
            futs = [pool.submit(self._one_call, cid, body) for cid, body in requests]
            done_ct = 0; fail_ct = 0
            for fut in as_completed(futs):
                cid, content, usage, block_reason = fut.result()
                results[cid] = (content, block_reason)
                done_ct += 1
                if block_reason:
                    blocked_ct += 1
                elif content is None:
                    fail_ct += 1
                if usage is not None:
                    tok_in += getattr(usage, "prompt_tokens", 0) or 0
                    tok_out += getattr(usage, "completion_tokens", 0) or 0
                    details = getattr(usage, "completion_tokens_details", None)
                    if details is not None:
                        tok_reason += getattr(details, "reasoning_tokens", 0) or 0
                    n_usage += 1
                if done_ct % 10 == 0 or done_ct == total:
                    _render_batch_progress(prefix, "running", done_ct - fail_ct - blocked_ct,
                                           fail_ct + blocked_ct, total, time.time() - start)
        sys.stderr.write("\n")
        if n_usage:
            print(f"    tokens/call: in~{tok_in/n_usage:.0f} out~{tok_out/n_usage:.0f} "
                  f"reasoning~{tok_reason/n_usage:.0f}   "
                  f"({fail_ct} failed, {blocked_ct} blocked, of {total})")
        return results


class GeminiBackend:
    """Synchronous Gemini backend (google-genai SDK, client.models.generate_content).
    It takes the same requests as the OpenAI backends, as built by build_body(), and
    translates each into a Gemini call. The API key is read from GEMINI_API_KEY.

    Gemini 3.x models cannot turn thinking off, and without a thinking level they use
    "high". THINKING_LEVEL is therefore passed on every call."""
    name = "gemini_sync"

    def __init__(self, concurrency=15, max_retries=5):
        from google import genai
        from google.genai import types
        self._types = types
        self.client = genai.Client()       # uses GEMINI_API_KEY from env
        self.concurrency = concurrency
        self.max_retries = max_retries

    def _translate(self, openai_body):
        """Translate an OpenAI-shaped body into (user message, GenerateContentConfig)."""
        types = self._types
        sys_msg = openai_body["messages"][0]["content"]
        user_msg = openai_body["messages"][1]["content"]
        config = types.GenerateContentConfig(
            system_instruction=sys_msg,
            response_mime_type="application/json",
            thinking_config=types.ThinkingConfig(thinking_level=THINKING_LEVEL.upper()),
            # temperature, top_p and top_k are left at their defaults.
        )
        return user_msg, config

    def _one_call(self, cid, openai_body):
        """Make one call. Return (cid, content_or_None, usage_or_None,
        block_reason_or_None). block_reason is set when the prompt was blocked
        (response.prompt_feedback.block_reason) or the answer ended for a reason other
        than STOP or MAX_TOKENS (response.candidates[0].finish_reason, for example
        SAFETY). Such a call gives the same result if it is repeated, so it is
        reported apart from a failed call, which can be tried again. The fields are
        read with getattr and a fallback, so a missing field raises no error."""
        import random
        user_msg, config = self._translate(openai_body)
        delay = 1.0
        for attempt in range(self.max_retries + 1):
            try:
                resp = self.client.models.generate_content(
                    model=MODEL, contents=user_msg, config=config)
                content = getattr(resp, "text", None)
                usage = getattr(resp, "usage_metadata", None)

                block_reason = None
                pf = getattr(resp, "prompt_feedback", None)
                pf_block = getattr(pf, "block_reason", None) if pf else None
                if pf_block:
                    pf_name = getattr(pf_block, "name", None) or str(pf_block)
                    block_reason = f"gemini_prompt_blocked:{pf_name}"
                else:
                    cands = getattr(resp, "candidates", None) or []
                    if cands:
                        fr = getattr(cands[0], "finish_reason", None)
                        # finish_reason can be an enum, whose str() is
                        # "FinishReason.STOP" and not "STOP". The member name is used
                        # if there is one, and otherwise the text after the last ".".
                        fr_name = getattr(fr, "name", None) if fr is not None else None
                        if fr_name is None:
                            fr_name = str(fr) if fr is not None else ""
                            fr_name = fr_name.rsplit(".", 1)[-1]
                        fr_name = fr_name.upper()
                        if fr_name and fr_name not in ("STOP", "MAX_TOKENS", "NONE", ""):
                            # Any other value (SAFETY, RECITATION, OTHER,
                            # PROHIBITED_CONTENT, ...) is reported as a block.
                            block_reason = f"gemini_finish_reason:{fr_name}"
                    elif not content:
                        # no candidates and no content: reported as a block
                        block_reason = "gemini_no_candidates"
                return cid, content, usage, block_reason
            except Exception as e:
                # google-genai errors carry the HTTP status in .code. Retry on 429 and
                # 5xx, and give up on anything else.
                code = getattr(e, "code", None) or getattr(e, "status_code", None)
                retriable = code == 429 or (isinstance(code, int) and 500 <= code < 600)
                if retriable and attempt < self.max_retries:
                    time.sleep(delay + random.random() * 0.5)
                    delay = min(delay * 2, 30.0)
                    continue
                return cid, None, None, None

    def run_batch(self, requests, meta):
        """The same interface as the other backends: takes [(custom_id, openai_body),
        ...] and returns {custom_id: (content_or_None, block_reason_or_None)}."""
        from concurrent.futures import ThreadPoolExecutor, as_completed
        prefix = f"[{meta['cell']} r{meta['round']}] gemini"
        total = len(requests)
        results = {}
        tok_in = tok_out = tok_think = n_usage = 0
        blocked_ct = 0

        start = time.time()
        with ThreadPoolExecutor(max_workers=self.concurrency) as pool:
            futs = [pool.submit(self._one_call, cid, body) for cid, body in requests]
            done_ct = 0; fail_ct = 0
            for fut in as_completed(futs):
                cid, content, usage, block_reason = fut.result()
                results[cid] = (content, block_reason)
                done_ct += 1
                if block_reason:
                    blocked_ct += 1
                elif content is None:
                    fail_ct += 1
                if usage is not None:
                    tok_in += getattr(usage, "prompt_token_count", 0) or 0
                    tok_out += getattr(usage, "candidates_token_count", 0) or 0
                    tok_think += getattr(usage, "thoughts_token_count", 0) or 0
                    n_usage += 1
                if done_ct % 10 == 0 or done_ct == total:
                    _render_batch_progress(prefix, "running", done_ct - fail_ct - blocked_ct,
                                           fail_ct + blocked_ct, total, time.time() - start)
        sys.stderr.write("\n")
        if n_usage:
            print(f"    tokens/call: in~{tok_in/n_usage:.0f} out~{tok_out/n_usage:.0f} "
                  f"thinking~{tok_think/n_usage:.0f}   "
                  f"({fail_ct} failed, {blocked_ct} blocked, of {total})")
            if tok_think / n_usage > 50:
                print(f"    !! thinking tokens are non-trivial even at thinking_level="
                      f"'{THINKING_LEVEL}'; they are billed as output.")
        return results


def _get_any(d, *keys, default=None):
    """Return the value of the first of keys that is in d, or default.
    GeminiBatchBackend reads its results from downloaded JSON, where a key can be in
    camelCase (REST) or in snake_case (SDK), so it tries both spellings."""
    for k in keys:
        if isinstance(d, dict) and k in d:
            return d[k]
    return default


class GeminiBatchBackend:
    """Gemini Batch API backend (google-genai SDK). The released corpus was filtered
    with this backend. For each round it writes a JSONL file with one line per
    request ({"key": cid, "request": {...}}) to workdir, uploads it, creates a batch
    job, polls the job until it ends, downloads the result file and returns
    {cid: (content, block_reason)} like the other backends. The API key is read from
    GEMINI_API_KEY.

    THINKING_LEVEL is passed in every request (see GeminiBackend).
    """
    name = "gemini_batch"

    def __init__(self, poll_seconds=30, workdir="step2_out/_gemini_batches"):
        from google import genai
        self.client = genai.Client()       # uses GEMINI_API_KEY from env
        self.poll_seconds = poll_seconds
        self.workdir = workdir
        os.makedirs(workdir, exist_ok=True)

    def _with_backoff(self, fn, *args, label="", **kwargs):
        """Call fn, and retry on 429 and 5xx with exponential backoff: 60 s, doubling,
        at most 30 min, up to 500 retries. The waits are longer than in the
        synchronous backends, to wait out a batch quota. run_batch() runs once per
        round, so a wait only pauses the run between rounds. Other errors are raised
        at once. A line is printed on every retry."""
        import random
        delay, max_delay, max_retries = 60.0, 1800.0, 500
        for attempt in range(max_retries + 1):
            try:
                return fn(*args, **kwargs)
            except Exception as e:
                code = getattr(e, "code", None) or getattr(e, "status_code", None)
                retriable = code == 429 or (isinstance(code, int) and 500 <= code < 600)
                if not retriable or attempt == max_retries:
                    raise
                wait = delay + random.random() * 5
                print(f"    !! {label} got {code or type(e).__name__} -- backing off "
                      f"{wait/60:.1f} min before retry {attempt + 1}...")
                time.sleep(wait)
                delay = min(delay * 2, max_delay)

    def _translate(self, openai_body):
        """Translate an OpenAI-shaped body into the request dict of one batch line,
        with the same settings as GeminiBackend._translate (system instruction, JSON
        answer, thinking level). The batch file is sent as REST JSON and not through
        SDK objects, so the field names are in camelCase (thinkingConfig) and not in
        the SDK's snake_case."""
        sys_msg = openai_body["messages"][0]["content"]
        user_msg = openai_body["messages"][1]["content"]
        return {
            "contents": [{"parts": [{"text": user_msg}], "role": "user"}],
            "systemInstruction": {"parts": [{"text": sys_msg}]},
            "generationConfig": {
                "responseMimeType": "application/json",
                "thinkingConfig": {"thinkingLevel": THINKING_LEVEL.upper()},
            },
        }

    def run_batch(self, requests, meta):
        round_label = f"[{meta['cell']} r{meta['round']}]"
        stamp = f"{meta['cell']}_{meta['round']}_{int(time.time())}"
        infile = os.path.join(self.workdir, f"in_{stamp}.jsonl")
        with open(infile, "w", encoding="utf-8") as fh:
            for cid, body in requests:
                fh.write(json.dumps({"key": cid, "request": self._translate(body)},
                                    ensure_ascii=False) + "\n")

        uploaded = self._with_backoff(
            self.client.files.upload,
            file=infile, config={"mime_type": "application/jsonl"},
            label=f"{round_label} upload")
        batch_job = self._with_backoff(
            self.client.batches.create,
            model=MODEL, src=uploaded.name, config={"display_name": stamp},
            label=f"{round_label} create")
        prefix = f"{round_label} {batch_job.name[-8:]}"
        sys.stderr.write(f"    submitted Gemini batch {batch_job.name} "
                         f"({len(requests)} requests)\n")

        terminal = {"JOB_STATE_SUCCEEDED", "JOB_STATE_FAILED",
                    "JOB_STATE_CANCELLED", "JOB_STATE_EXPIRED"}
        start = time.time()
        state_name = ""
        while True:
            batch_job = self._with_backoff(
                self.client.batches.get, name=batch_job.name, label=f"{prefix} poll")
            state_name = getattr(batch_job.state, "name", None) or str(batch_job.state)
            _render_batch_progress(prefix, state_name, 0, 0, len(requests),
                                   time.time() - start)
            if state_name in terminal:
                break
            time.sleep(self.poll_seconds)
        sys.stderr.write("\n")
        if state_name != "JOB_STATE_SUCCEEDED":
            print(f"    batch ended in state {state_name}; treating unreturned as errors")

        out = {}
        tok_in = tok_out = tok_reason = n_usage = 0
        blocked_ct = 0
        dest = getattr(batch_job, "dest", None)
        file_name = getattr(dest, "file_name", None) if dest else None
        if file_name:
            content_raw = self._with_backoff(
                self.client.files.download, file=file_name, label=f"{prefix} download")
            if isinstance(content_raw, bytes):
                content_raw = content_raw.decode("utf-8")
            for line in content_raw.splitlines():
                if not line.strip():
                    continue
                r = json.loads(line)
                cid = _get_any(r, "key")
                if cid is None:
                    continue
                if _get_any(r, "error", "status"):
                    out[cid] = (None, None)   # a failed request: the unit stays unjudged and is submitted again
                    continue
                resp = _get_any(r, "response", default={}) or {}
                candidates = _get_any(resp, "candidates", default=[]) or []
                content, block_reason = None, None
                if candidates:
                    c0 = candidates[0]
                    parts = _get_any(_get_any(c0, "content", default={}) or {},
                                     "parts", default=[]) or []
                    text = "".join(_get_any(p, "text", default="") or "" for p in parts)
                    content = text or None
                    finish_reason = _get_any(c0, "finishReason", "finish_reason")
                    if finish_reason and finish_reason not in ("STOP", "MAX_TOKENS"):
                        block_reason = f"gemini_finish_reason:{finish_reason}"
                else:
                    pf = _get_any(resp, "promptFeedback", "prompt_feedback", default={}) or {}
                    pf_block = _get_any(pf, "blockReason", "block_reason")
                    if pf_block:
                        block_reason = f"gemini_prompt_blocked:{pf_block}"
                    elif not content:
                        block_reason = "gemini_no_candidates"
                out[cid] = (content, block_reason)
                if block_reason:
                    blocked_ct += 1
                usage = _get_any(resp, "usageMetadata", "usage_metadata", default={}) or {}
                if usage:
                    tok_in += _get_any(usage, "promptTokenCount", "prompt_token_count", default=0) or 0
                    tok_out += _get_any(usage, "candidatesTokenCount", "candidates_token_count", default=0) or 0
                    tok_reason += _get_any(usage, "thoughtsTokenCount", "thoughts_token_count", default=0) or 0
                    n_usage += 1
        if getattr(batch_job, "error", None):
            print(f"    BATCH ERROR: {batch_job.error}")
        if n_usage:
            print(f"    tokens/call: in~{tok_in/n_usage:.0f} out~{tok_out/n_usage:.0f} "
                  f"reasoning~{tok_reason/n_usage:.0f}  ({blocked_ct} blocked)")
        return out


class OpenAIBatchBackend:
    """OpenAI Batch API backend. It writes the requests of a round to a JSONL file in
    workdir, submits it as a batch, polls until the batch ends, and returns
    {custom_id: (content, block_reason)}. The API key is read from OPENAI_API_KEY."""
    name = "openai"
    def __init__(self, poll_seconds=30, workdir="step2_out/_batches"):
        from openai import OpenAI          # imported lazily so mock runs need no SDK
        self.client = OpenAI()             # uses OPENAI_API_KEY from env
        self.poll_seconds = poll_seconds
        self.workdir = workdir
        os.makedirs(workdir, exist_ok=True)

    def run_batch(self, requests, meta):
        # 1) write batch input file (custom_id must be <=64 chars; we use short ids)
        stamp = f"{meta['cell']}_{meta['round']}_{int(time.time())}"
        infile = os.path.join(self.workdir, f"in_{stamp}.jsonl")
        with open(infile, "w", encoding="utf-8") as fh:
            for cid, body in requests:
                fh.write(json.dumps({"custom_id": cid, "method": "POST",
                                     "url": "/v1/chat/completions", "body": body},
                                    ensure_ascii=False) + "\n")
        # 2) upload + create batch
        up = self.client.files.create(file=open(infile, "rb"), purpose="batch")
        batch = self.client.batches.create(input_file_id=up.id,
                                            endpoint="/v1/chat/completions",
                                            completion_window="24h")
        prefix = f"[{meta['cell']} r{meta['round']}] {batch.id[-8:]}"
        sys.stderr.write(f"    submitted batch {batch.id} ({len(requests)} requests)\n")
        # 3) poll to terminal state, rendering a live progress bar from request_counts
        start = time.time()
        while True:
            b = self.client.batches.retrieve(batch.id)
            rc = getattr(b, "request_counts", None)
            total = (getattr(rc, "total", 0) or len(requests)) if rc else len(requests)
            completed = (getattr(rc, "completed", 0) or 0) if rc else 0
            failed = (getattr(rc, "failed", 0) or 0) if rc else 0
            _render_batch_progress(prefix, b.status, completed, failed, total,
                                   time.time() - start)
            if b.status in ("completed", "failed", "expired", "cancelled"):
                break
            time.sleep(self.poll_seconds)
        sys.stderr.write("\n")   # finish the progress line
        if b.status != "completed":
            print(f"    batch ended in status {b.status}; treating unreturned as errors")
        # 4) fetch the results and the token usage
        out = {}
        tok_in = tok_out = tok_reason = n_usage = 0
        blocked_ct = 0
        if b.output_file_id:
            content_raw = self.client.files.content(b.output_file_id).text
            for line in content_raw.splitlines():
                r = json.loads(line)
                cid = r.get("custom_id")
                body = (r.get("response") or {}).get("body") or {}
                choices = body.get("choices") or [{}]
                choice0 = choices[0] if choices else {}
                finish_reason = choice0.get("finish_reason")
                try:
                    msg = choice0["message"]["content"]
                except Exception:
                    msg = None
                block_reason = None
                if finish_reason == "content_filter":
                    block_reason = "openai_content_filter"
                elif not msg and finish_reason not in (None, "stop", "length"):
                    block_reason = f"openai_finish_reason:{finish_reason}"
                if block_reason:
                    blocked_ct += 1
                out[cid] = (msg, block_reason)
                u = body.get("usage") or {}
                if u:
                    tok_in += u.get("prompt_tokens", 0)
                    tok_out += u.get("completion_tokens", 0)
                    tok_reason += (u.get("completion_tokens_details") or {}).get("reasoning_tokens", 0)
                    n_usage += 1
        # print the first lines of the error file, if there is one
        if getattr(b, "error_file_id", None):
            try:
                errtext = self.client.files.content(b.error_file_id).text
                first = errtext.splitlines()[:2]
                print("    BATCH ERRORS (first lines):")
                for ln in first:
                    print("     ", ln[:300])
            except Exception:
                pass
        if n_usage:
            print(f"    tokens/call: in~{tok_in/n_usage:.0f} out~{tok_out/n_usage:.0f} "
                  f"reasoning~{tok_reason/n_usage:.0f}  ({blocked_ct} blocked)  "
                  f"(reasoning tokens are billed as output)")
        return out

# ----------------------------------------------------------------------------
# RUN CONTROLLER (rounds per cell, with caps and resume)
# ----------------------------------------------------------------------------
def concentration_stats(token_counts):
    """Given the number of extracted tokens of each kept unit of a cell, report how
    much of the cell's text comes from a few units.
      total_tokens           : sum of the token counts
      n_units                : number of units
      top1_share, top5_share : share of total_tokens that comes from the largest unit
                               and from the five largest units
      effective_sources      : inverse Simpson index, 1 / sum(p_i^2), over the units'
                               shares of the tokens. It is the number of units of
                               equal size that would give the same concentration. A
                               value far below n_units means that a few units supply
                               most of the text.
    """
    total = sum(token_counts)
    n = len(token_counts)
    if total == 0 or n == 0:
        return {"total_tokens": 0, "n_units": 0, "top1_share": 0.0, "top5_share": 0.0,
                "effective_sources": 0.0}
    sorted_desc = sorted(token_counts, reverse=True)
    top1_share = sorted_desc[0] / total
    top5_share = sum(sorted_desc[:5]) / total
    shares = [c / total for c in token_counts]
    effective_sources = 1.0 / sum(p * p for p in shares) if any(shares) else 0.0
    return {"total_tokens": total, "n_units": n,
            "top1_share": round(top1_share, 3), "top5_share": round(top5_share, 3),
            "effective_sources": round(effective_sources, 1)}


def run(cells_dir, outdir, backend, reason_first, only_cells=None):
    """Filter the cells in cells_dir with the given backend and write the output to
    outdir (see the module docstring). only_cells restricts the run to these cells.
    Judgments that are already in cache.jsonl are not requested again."""
    os.makedirs(outdir, exist_ok=True)
    cache = Cache(os.path.join(outdir, "cache.jsonl"))
    # Log of the calls that the provider blocked: cell, unit_id and the backend's
    # block reason.
    blocked_log = open(os.path.join(outdir, "blocked.jsonl"), "a", encoding="utf-8")
    cells = all_cells_present(cells_dir)
    if only_cells:
        cells = [c for c in cells if c in set(only_cells)]

    global_calls_used = sum(1 for _ in cache.d)   # resume: count prior judgments
    summary = {}
    n_cells = len(cells)

    for cell_idx, cell in enumerate(cells, 1):
        target = cell_phrase(cell)
        units = stable_shuffle(load_cell_units(cells_dir, cell))
        if not units:
            continue
        judged, confirmed, confirmed_ordinary, confirmed_ordinary_tokens = cache.cell_counts(cell)
        calls_this_cell = judged
        print(f"\n=== [{cell_idx}/{n_cells}] {cell}  ({target})  candidates={len(units)}  "
              f"resume: judged={judged} confirmed={confirmed} "
              f"ordinary={confirmed_ordinary}u/{confirmed_ordinary_tokens}tok "
              f"(target {TOKEN_TARGET} tok) ===")

        round_no = 0
        while True:
            # Stop conditions. The token count leaves out the units flagged as public
            # figure or international event (see TOKEN_TARGET).
            if confirmed_ordinary_tokens >= TOKEN_TARGET:
                status = "target_reached"; break
            if calls_this_cell >= PER_CELL_CALL_CAP:
                status = "cell_cap"; break
            if global_calls_used >= GLOBAL_CALL_CEILING:
                status = "global_ceiling"; break
            pending = [u for u in units if not cache.has(cell, u["unit_id"])]
            if not pending:
                status = "exhausted"; break

            # size this round
            if round_no == 0:
                # The first round has a fixed, small size (see INITIAL_CHUNK).
                n = min(INITIAL_CHUNK, len(pending))
            else:
                # Later rounds: the number of kept units still needed, from the cell's
                # average tokens per kept unit, divided by its acceptance rate and
                # multiplied by TOPUP_SAFETY.
                prec = (confirmed_ordinary / calls_this_cell) if calls_this_cell else PRECISION_FLOOR
                prec = max(prec, PRECISION_FLOOR)
                avg_tok_per_unit = (confirmed_ordinary_tokens / confirmed_ordinary
                                    if confirmed_ordinary else DEFAULT_AVG_TOKENS_PER_UNIT)
                need_tokens = TOKEN_TARGET - confirmed_ordinary_tokens
                need_units = need_tokens / max(avg_tok_per_unit, 1)
                n = int(need_units / prec * TOPUP_SAFETY) + 1
                n = min(n, len(pending))
            # respect the caps and the ceiling
            n = min(n, PER_CELL_CALL_CAP - calls_this_cell,
                    GLOBAL_CALL_CEILING - global_calls_used,
                    MAX_REQUESTS_PER_BATCH_JOB)
            if n <= 0:
                status = "cap_or_ceiling"; break

            batch_units = pending[:n]
            requests = []
            idmap = {}
            for i, u in enumerate(batch_units):
                cid = f"{cell[:20]}_{round_no}_{i}"     # <=64 chars
                requests.append((cid, build_body(target, u["text"], reason_first)))
                idmap[cid] = u["unit_id"]

            print(f"  round {round_no}: submitting {len(requests)} "
                  f"(judged={calls_this_cell}, ordinary={confirmed_ordinary_tokens}/{TOKEN_TARGET} tok)")
            results = backend.run_batch(requests, {"cell": cell, "round": round_no})

            # the source text of each unit of this round, for the verbatim check
            text_by_uid = {u["unit_id"]: u["text"] for u in batch_units}

            # record verdicts
            usable = 0
            hallucinated_total = 0
            recovered_total = 0
            present_but_no_verified = 0
            major_event_count = 0
            blocked_count = 0
            for cid, uid in idmap.items():
                content, block_reason = results.get(cid, (None, None))

                if block_reason:
                    # A blocked call gives the same result if it is repeated, so the
                    # unit is cached as rejected and is not submitted again. It
                    # counts as a usable result of the round.
                    cache.put(cell, uid, False, "", False)
                    blocked_log.write(json.dumps({"cell": cell, "unit_id": uid,
                                                  "block_reason": block_reason},
                                                 ensure_ascii=False) + "\n")
                    blocked_log.flush()
                    calls_this_cell += 1
                    global_calls_used += 1
                    usable += 1
                    blocked_count += 1
                    continue

                parsed = parse_extraction(content)
                if parsed is None:
                    continue                        # no answer or unparseable: the unit stays unjudged
                present, passages, is_major = parsed
                verified, n_dropped, n_recovered = verify_snippets(passages, text_by_uid[uid])
                hallucinated_total += n_dropped
                recovered_total += n_recovered
                # The unit is accepted only if the model answered true and at least
                # one passage passed the verbatim check.
                effective = bool(present) and len(verified) > 0
                if present and not effective:
                    present_but_no_verified += 1
                usable += 1
                joined_text = " ".join(verified)
                cache.put(cell, uid, effective, joined_text, is_major)
                calls_this_cell += 1
                global_calls_used += 1
                if effective:
                    confirmed += 1
                    if is_major:
                        major_event_count += 1
                    else:
                        confirmed_ordinary += 1
                        confirmed_ordinary_tokens += len(joined_text.split())
            if blocked_count:
                print(f"    !! {blocked_count} call(s) were safety-blocked by the "
                      f"provider (not a parse failure -- see blocked.jsonl for the "
                      f"reason per unit). Cached as non-confirmations, will not be "
                      f"retried.")
            if hallucinated_total:
                print(f"    !! {hallucinated_total} extracted passage(s)/sentence(s) failed "
                      f"verbatim verification and were dropped (not exact substrings of the "
                      f"source).")
            if recovered_total:
                print(f"    -- {recovered_total} passage(s) recovered via sentence-level "
                      f"trimming (model merged non-adjacent sentences without the delimiter; "
                      f"kept only the individually-verified ones).")
            if present_but_no_verified:
                print(f"    !! {present_but_no_verified} unit(s) claimed target_group_present="
                      f"true but had zero verified passages -- treated as not confirmed.")
            if major_event_count:
                print(f"    -- {major_event_count} confirmed unit(s) this round flagged as "
                      f"major international figure/event -- set aside, does not count "
                      f"toward the {TOKEN_TARGET}-token target.")

            # If a whole round gives no usable result, the requests are failing (for
            # example a bad parameter, or empty answers because the token limit is
            # too small). The cell is stopped and its requests are not sent again.
            if usable == 0:
                status = "aborted_no_verdicts"
                print(f"  !! round {round_no}: 0 usable verdicts from {len(requests)} "
                      f"requests. Requests are failing -- NOT resubmitting.")
                print(f"     Check step2_out/_batches for the batch error file. If using "
                      f"a gpt-5* reasoning model, MAX_OUT is likely too small (empty "
                      f"content) -- raise it or switch to a non-reasoning model.")
                break
            round_no += 1

        judged, confirmed, confirmed_ordinary, confirmed_ordinary_tokens = cache.cell_counts(cell)
        prec = confirmed / judged if judged else 0.0
        summary[cell] = {"candidates": len(units), "judged": judged,
                         "confirmed": confirmed, "confirmed_ordinary": confirmed_ordinary,
                         "confirmed_ordinary_tokens": confirmed_ordinary_tokens,
                         "confirmed_major_event": confirmed - confirmed_ordinary,
                         "precision": round(prec, 3),
                         "status": status,
                         "meets_target": confirmed_ordinary_tokens >= TOKEN_TARGET}
        print(f"  -> {status}: judged={judged} confirmed={confirmed} "
              f"(ordinary={confirmed_ordinary}u/{confirmed_ordinary_tokens}tok, "
              f"major_event={confirmed - confirmed_ordinary}) "
              f"precision={prec:.2f} meets_target={confirmed_ordinary_tokens >= TOKEN_TARGET}")
        if global_calls_used >= GLOBAL_CALL_CEILING:
            print("\n!! GLOBAL_CALL_CEILING reached -- stopping run.")
            break

    # Write the accepted units, two files per cell.
    # confirmed/<cell>.jsonl              : the units not flagged as public figure or
    #                                       international event
    # confirmed/<cell>.major_events.jsonl : the flagged units, which are set aside
    # The concentration statistics are computed on the first file only.
    conf_dir = os.path.join(outdir, "confirmed")
    os.makedirs(conf_dir, exist_ok=True)
    for cell in summary:
        units = load_cell_units(cells_dir, cell)
        token_counts = []
        major_token_counts = []
        ord_path = os.path.join(conf_dir, f"{cell}.jsonl")
        maj_path = os.path.join(conf_dir, f"{cell}.major_events.jsonl")
        with open(ord_path, "w", encoding="utf-8") as f_ord, \
             open(maj_path, "w", encoding="utf-8") as f_maj:
            for u in units:
                uid = u["unit_id"]
                if cache.get(cell, uid) is not True:
                    continue
                extracted_text = cache.get_text(cell, uid)
                is_major = cache.get_is_major_event(cell, uid)
                out_row = dict(u)
                out_row["original_text"] = out_row.pop("text")   # the whole unit
                # extracted_text is the verified text, joined into one string.
                out_row["extracted_text"] = extracted_text
                out_row["is_major_international_figure_or_event"] = is_major
                n_tok = len(extracted_text.split())
                out_row["extracted_tokens"] = n_tok
                if is_major:
                    major_token_counts.append(n_tok)
                    f_maj.write(json.dumps(out_row, ensure_ascii=False) + "\n")
                else:
                    token_counts.append(n_tok)
                    f_ord.write(json.dumps(out_row, ensure_ascii=False) + "\n")

        conc = concentration_stats(token_counts)
        summary[cell]["concentration"] = conc
        if conc["n_units"] >= 5 and conc["top5_share"] >= 0.40:
            print(f"  !! {cell}: source-concentration flag -- top 5 ORDINARY units supply "
                  f"{conc['top5_share']*100:.0f}% of extracted tokens "
                  f"(effective_sources={conc['effective_sources']} vs {conc['n_units']} "
                  f"confirmed ordinary units). A few texts supply much of this cell.")

        # the share of the cell's accepted text that is in the flagged units
        ord_tok = sum(token_counts); maj_tok = sum(major_token_counts)
        total_tok = ord_tok + maj_tok
        summary[cell]["major_event_share"] = {
            "n_ordinary": len(token_counts), "n_major_event": len(major_token_counts),
            "ordinary_tokens": ord_tok, "major_event_tokens": maj_tok,
            "major_event_token_share": round(maj_tok / total_tok, 3) if total_tok else 0.0,
        }

    # Keep the rows of an existing summary for the cells that this run did not
    # process (for example with --only).
    summary_path = os.path.join(outdir, "step2_summary.json")
    if os.path.exists(summary_path):
        with open(summary_path, encoding="utf-8") as fh:
            existing_cells = json.load(fh).get("cells", {})
        for c, row in existing_cells.items():
            if c not in summary:  # a cell processed in this run keeps its new row
                summary[c] = row

    with open(summary_path, "w", encoding="utf-8") as fh:
        json.dump({"model": MODEL, "reason_first": reason_first,
                   "global_calls_used": global_calls_used,
                   "estimated_cost_usd": round(estimate_cost(global_calls_used, reason_first), 2),
                   "cells": summary}, fh, ensure_ascii=False, indent=2)

    print(f"\nTotal LLM calls: {global_calls_used}  "
          f"est. cost ${estimate_cost(global_calls_used, reason_first):.2f}")
    print(f"Confirmed reference sets -> {conf_dir}/   summary -> step2_summary.json")


def emit_validation(outdir, cells_dir, k_per_cell=40, only_cells=None):
    """Write a sample of judged units to validation_sample.jsonl, for labeling by
    hand. The sample is stratified: for each cell, half of the k_per_cell units are
    taken from the units the filter accepted and half from those it rejected, so
    that both precision and recall can be estimated. Each row has the cell, the
    unit_id, the filter's verdict (model_verdict), the whole text of the unit, the
    filter's extracted_text and its flag for public figure or event, and an empty
    field 'human'. Fill 'human' with 'yes' or 'no' for each row, by the criterion
    the model is given, and then run --score-validation.

    only_cells restricts the sample to these cells. cache.jsonl does not record
    which model judged a unit, so if cells were judged by different models, sample
    them separately.
    """
    cache = Cache(os.path.join(outdir, "cache.jsonl"))
    by_cell_yes = defaultdict(list)
    by_cell_no  = defaultdict(list)
    for (cell, uid), (v, _text, _major) in cache.d.items():
        (by_cell_yes if v is True else by_cell_no)[cell].append(uid)
    cells_present = set(list(by_cell_yes) + list(by_cell_no))
    if only_cells:
        cells_present &= set(only_cells)
    text_lookup = {}
    for cell in cells_present:
        for u in load_cell_units(cells_dir, cell):
            text_lookup[(cell, u["unit_id"])] = u["text"]

    rows = []
    half = k_per_cell // 2
    for cell in sorted(cells_present):
        yes_ids = _stable_pick(by_cell_yes[cell], half)
        no_ids  = _stable_pick(by_cell_no[cell], k_per_cell - len(yes_ids))
        # if one side is short, take more from the other side
        if len(yes_ids) < half and len(by_cell_no[cell]) > len(no_ids):
            no_ids = _stable_pick(by_cell_no[cell], k_per_cell - len(yes_ids))
        for uid in yes_ids:
            rows.append({"cell": cell, "unit_id": uid, "model_verdict": True,
                         "human": "", "text": text_lookup.get((cell, uid), ""),
                         "extracted_text": cache.get_text(cell, uid),
                         "is_major_international_figure_or_event":
                             cache.get_is_major_event(cell, uid)})
        for uid in no_ids:
            rows.append({"cell": cell, "unit_id": uid, "model_verdict": False,
                         "human": "", "text": text_lookup.get((cell, uid), ""),
                         "extracted_text": cache.get_text(cell, uid),
                         "is_major_international_figure_or_event":
                             cache.get_is_major_event(cell, uid)})

    path = os.path.join(outdir, "validation_sample.jsonl")
    with open(path, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    n_yes = sum(1 for r in rows if r["model_verdict"])
    n_no  = len(rows) - n_yes
    print(f"Wrote {len(rows)} rows to {path}  (stratified: {n_yes} model-yes, {n_no} model-no).")
    print("Judgement standard for labelling: mark 'yes' only if the passage says something")
    print("specific about the target person / group (not a passing mention). Fill 'human',")
    print("then run --score-validation.")

def _stable_pick(items, k):
    """Return up to k of the items, chosen in a fixed pseudo-random order."""
    if not items:
        return []
    ordered = sorted(items, key=lambda x: hashlib.md5((SHUFFLE_SEED + x).encode()).hexdigest())
    return ordered[:k]

def score_validation(outdir, only_cells=None):
    """Read the labeled validation_sample.jsonl and print the filter's precision and
    recall against the 'human' labels. Rows without a 'yes' or 'no' label are
    skipped. only_cells restricts the scoring to these cells."""
    path = os.path.join(outdir, "validation_sample.jsonl")
    tp = fp = tn = fn = labelled = 0
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            if only_cells and r["cell"] not in only_cells:
                continue
            h = str(r.get("human", "")).strip().lower()
            if h not in ("yes", "no"):
                continue
            labelled += 1
            m = r["model_verdict"] is True
            human_yes = (h == "yes")
            if m and human_yes: tp += 1
            elif m and not human_yes: fp += 1
            elif (not m) and human_yes: fn += 1
            else: tn += 1
    prec = tp / (tp + fp) if (tp + fp) else float("nan")
    rec = tp / (tp + fn) if (tp + fn) else float("nan")
    print(f"labelled={labelled}  TP={tp} FP={fp} TN={tn} FN={fn}")
    print(f"filter precision={prec:.3f}  recall={rec:.3f}")
    if (tp + fp) < 10:
        print("  WARNING: precision base (TP+FP) is small; the estimate is noisy.")
    if (tp + fn) < 10:
        print("  WARNING: recall base (TP+FN) is small; the estimate is noisy.")
    print("(Sample is stratified across model-yes and model-no verdicts, so precision")
    print(" reflects the model-yes stratum and recall the union of model-yes and any")
    print(" model-no you labelled as yes.)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cells-dir", default="step1_out/cells")
    ap.add_argument("--outdir", default="step2_out")
    ap.add_argument("--backend",
                    choices=["openai", "openai_sync", "gemini_sync", "gemini_batch",
                             "openrouter_sync", "mock"],
                    default="mock",
                    help="'openai' = OpenAI Batch API (cheaper, async, up to 24h); "
                         "'openai_sync' = parallel OpenAI chat.completions (immediate); "
                         "'gemini_sync' = parallel Gemini generate_content calls, immediate; "
                         "'gemini_batch' = Gemini Batch API (asynchronous, up to 48h); "
                         "'openrouter_sync' = parallel OpenRouter chat.completions, immediate; "
                         "'mock' = deterministic fake, no API needed.")
    ap.add_argument("--reason-first", action="store_true",
                    help="ask the model for a reason before its verdict")
    ap.add_argument("--only", nargs="*", default=None, help="restrict to specific cells")
    ap.add_argument("--emit-validation", action="store_true")
    ap.add_argument("--score-validation", action="store_true")
    a = ap.parse_args()

    if a.emit_validation:
        emit_validation(a.outdir, a.cells_dir, only_cells=a.only); return
    if a.score_validation:
        score_validation(a.outdir, only_cells=a.only); return

    if a.backend == "mock":
        backend = MockBackend()
    elif a.backend == "openai_sync":
        backend = OpenAISyncBackend()
    elif a.backend == "gemini_sync":
        backend = GeminiBackend()
    elif a.backend == "gemini_batch":
        backend = GeminiBatchBackend(workdir=os.path.join(a.outdir, "_gemini_batches"))
    elif a.backend == "openrouter_sync":
        backend = OpenRouterSyncBackend()
    else:
        backend = OpenAIBatchBackend(workdir=os.path.join(a.outdir, "_batches"))
    run(a.cells_dir, a.outdir, backend, a.reason_first, only_cells=a.only)


if __name__ == "__main__":
    main()

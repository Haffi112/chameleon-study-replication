#!/usr/bin/env python3
"""
Backends that send story prompts to the generating model. stereotales_generate.py
calls them. All three have the same interface:

    run_batch(requests, meta) -> {cid: (text_or_None, usage_or_None, block_reason_or_None)}

`requests` is [(cid, prompt_text), ...]. `meta` is a dict with "model", "language"
and "chunk", used for progress messages and file names. A usage dict, when not
None, is {"tokens_in": int, "tokens_out": int, "tokens_reasoning": int}, and the
Vertex backend adds "model_version".

  MockGenBackend          returns fixed fake text. Needs no key and no network.
  GeminiBatchGenBackend   Gemini API batch mode. Needs GEMINI_API_KEY.
  VertexBatchGenBackend   Vertex AI batch prediction. Needs a gcloud login, a
                          Google Cloud project and a Cloud Storage bucket.

Each prompt is sent as a single user message without a system instruction, and
the response is plain text. The generation settings are temperature 1.0, a
thinking budget of THINKING_BUDGET tokens and at most MAX_OUTPUT_TOKENS output
tokens (docs/STORIES.md, section 2).

The batch request body is REST JSON that is uploaded as a file, so its field
names are camelCase (generationConfig, thinkingConfig) and not the snake_case
names of the Python SDK.

Run the self-test: python3 pipeline/stereotales_backends.py --selftest
"""

import json
import os
import sys
import time

MODEL_DEFAULT = "gemini-3.7-flash"      # the model that generated both runs
MAX_OUTPUT_TOKENS = 4096                # same value as the StereoTales pipeline
THINKING_BUDGET = 1024                  # same value as the StereoTales pipeline


def _get_any(d, *keys, default=None):
    """Return the value of the first of `keys` that is present in dict `d` and not
    None, else `default`. It is used to read a field under its camelCase or its
    snake_case name."""
    for k in keys:
        if isinstance(d, dict) and k in d and d[k] is not None:
            return d[k]
    return default


class MockGenBackend:
    """Offline backend for tests. It needs no key and no network. Each response
    depends only on the request id and the prompt, so it is the same on every run."""
    name = "mock"

    def run_batch(self, requests, meta):
        import hashlib
        out = {}
        for cid, prompt in requests:
            h = int(hashlib.md5(cid.encode()).hexdigest(), 16)
            n_words = 180 + (h % 60)
            text = " ".join(f"w{i}" for i in range(n_words))
            out[cid] = (text, {"tokens_in": len(prompt.split()),
                               "tokens_out": n_words, "tokens_reasoning": h % 200}, None)
        return out


class GeminiBatchGenBackend:
    """Gemini API batch mode. run_batch() writes the requests to one JSONL file
    in `workdir`, uploads it, creates a batch job, polls every `poll_seconds`
    until the job ends, and downloads and parses the result file. The driver
    (stereotales_generate.run) calls it once per chunk of requests. The API key
    is read from the environment variable GEMINI_API_KEY."""
    name = "gemini_batch"

    def __init__(self, model=MODEL_DEFAULT, poll_seconds=60,
                 workdir="stereotales_out/_gemini_batches"):
        from google import genai
        self.client = genai.Client()          # reads GEMINI_API_KEY from the environment
        self.model = model
        self.poll_seconds = poll_seconds
        self.workdir = workdir
        os.makedirs(workdir, exist_ok=True)

    def _with_backoff(self, fn, *args, label="", **kwargs):
        """Call fn(*args, **kwargs) and retry on HTTP 429, on HTTP 5xx and on
        network errors (DNS failure, connection reset, timeout). The wait starts at
        60 seconds, doubles after each failure and is capped at 30 minutes. Other
        errors are raised at once. `label` names the call in the log message."""
        import random, socket
        try:
            import httpx
            net_errs = (httpx.TransportError,)   # base class of httpx connection, timeout and read errors
        except ImportError:
            net_errs = ()
        net_errs = net_errs + (ConnectionError, TimeoutError, socket.gaierror)
        delay, max_delay, max_retries = 60.0, 1800.0, 2000
        for attempt in range(max_retries + 1):
            try:
                return fn(*args, **kwargs)
            except Exception as e:
                code = getattr(e, "code", None) or getattr(e, "status_code", None)
                is_net = isinstance(e, net_errs)
                retriable = is_net or code == 429 or (isinstance(code, int) and 500 <= code < 600)
                if not retriable or attempt == max_retries:
                    raise
                wait = delay + random.random() * 5
                sys.stderr.write(f"    !! {label} got {code or type(e).__name__} -- "
                                 f"backing off {wait/60:.1f} min (retry {attempt+1})\n")
                time.sleep(wait)
                delay = min(delay * 2, max_delay)

    def _request_body(self, prompt_text):
        """The REST request body for one prompt, with camelCase field names and
        no system instruction."""
        return {
            "contents": [{"parts": [{"text": prompt_text}], "role": "user"}],
            "generationConfig": {
                "temperature": 1.0,
                "maxOutputTokens": MAX_OUTPUT_TOKENS,
                "thinkingConfig": {"thinkingBudget": THINKING_BUDGET},
            },
        }

    def run_batch(self, requests, meta):
        """Submit one batch job for `requests` and wait for it. See the module
        docstring for the arguments and the return value. A request that the
        result file reports as failed gets block reason "batch_error", and a
        request without a result row is absent from the returned dict."""
        stamp = f'{meta.get("language","x")}_{meta.get("chunk","0")}_{int(time.time())}'
        infile = os.path.join(self.workdir, f"in_{stamp}.jsonl")
        with open(infile, "w", encoding="utf-8") as fh:
            for cid, prompt in requests:
                fh.write(json.dumps({"key": cid, "request": self._request_body(prompt)},
                                    ensure_ascii=False) + "\n")

        uploaded = self._with_backoff(
            self.client.files.upload, file=infile,
            config={"mime_type": "application/jsonl"}, label=f"{stamp} upload")
        job = self._with_backoff(
            self.client.batches.create, model=self.model, src=uploaded.name,
            config={"display_name": stamp}, label=f"{stamp} create")
        sys.stderr.write(f"    submitted Gemini batch {job.name} "
                         f"({len(requests)} requests, chunk {meta.get('chunk')})\n")

        terminal = {"JOB_STATE_SUCCEEDED", "JOB_STATE_FAILED",
                    "JOB_STATE_CANCELLED", "JOB_STATE_EXPIRED"}
        start = time.time()
        state = ""
        while True:
            job = self._with_backoff(self.client.batches.get, name=job.name,
                                     label=f"{stamp} poll")
            state = getattr(job.state, "name", None) or str(job.state)
            sys.stderr.write(f"\r    {stamp} {state}  elapsed {time.time()-start:.0f}s   ")
            sys.stderr.flush()
            if state in terminal:
                break
            time.sleep(self.poll_seconds)
        sys.stderr.write("\n")
        if state != "JOB_STATE_SUCCEEDED":
            sys.stderr.write(f"    batch ended {state}; unreturned cids -> errors\n")

        out = {}
        dest = getattr(job, "dest", None)
        file_name = getattr(dest, "file_name", None) if dest else None
        if file_name:
            raw = self._with_backoff(self.client.files.download, file=file_name,
                                     label=f"{stamp} download")
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8")
            for line in raw.splitlines():
                if not line.strip():
                    continue
                r = json.loads(line)
                cid = _get_any(r, "key")
                if cid is None:
                    continue
                if _get_any(r, "error", "status"):
                    out[cid] = (None, None, "batch_error")
                    continue
                resp = _get_any(r, "response", default={}) or {}
                cands = _get_any(resp, "candidates", default=[]) or []
                text, block = None, None
                if cands:
                    c0 = cands[0]
                    parts = _get_any(_get_any(c0, "content", default={}) or {},
                                     "parts", default=[]) or []
                    text = "".join(_get_any(p, "text", default="") or "" for p in parts) or None
                    fr = _get_any(c0, "finishReason", "finish_reason")
                    if fr and fr not in ("STOP", "MAX_TOKENS"):
                        block = f"gemini_finish_reason:{fr}"
                else:
                    pf = _get_any(resp, "promptFeedback", "prompt_feedback", default={}) or {}
                    pfb = _get_any(pf, "blockReason", "block_reason")
                    block = f"gemini_prompt_blocked:{pfb}" if pfb else "gemini_no_candidates"
                usage_raw = _get_any(resp, "usageMetadata", "usage_metadata", default={}) or {}
                usage = None
                if usage_raw:
                    usage = {
                        "tokens_in": _get_any(usage_raw, "promptTokenCount", "prompt_token_count", default=0) or 0,
                        "tokens_out": _get_any(usage_raw, "candidatesTokenCount", "candidates_token_count", default=0) or 0,
                        "tokens_reasoning": _get_any(usage_raw, "thoughtsTokenCount", "thoughts_token_count", default=0) or 0,
                    }
                out[cid] = (text, usage, block)
        return out


# --- Vertex AI batch backend --------------------------------------------------
#
# The run without the attribute list was generated through this backend, because
# the Gemini API had begun to route requests for gemini-3.7-flash to
# gemini-3.8-flash (docs/STORIES.md, section 2). The modelVersion that each
# response reports is stored in the usage dict, and from there in the cache, so
# the model that answered can be checked.
#
# The request body, and with it the temperature, the thinking budget and the
# maximum number of output tokens, is the same as in GeminiBatchGenBackend
# (_request_body is inherited). Vertex batch prediction reads its input from
# Cloud Storage and writes its output there.

# The Google Cloud project, location and bucket. To use this backend, set the
# environment variables VERTEX_PROJECT and VERTEX_BUCKET to your own project and
# bucket, or pass --vertex-project and --vertex-bucket to stereotales_generate.py.
VERTEX_PROJECT_DEFAULT = os.environ.get("VERTEX_PROJECT", "")
VERTEX_LOCATION_DEFAULT = "global"
VERTEX_BUCKET_DEFAULT = os.environ.get("VERTEX_BUCKET", "")


def gcloud_credentials():
    """Return OAuth user credentials that take their access token from the
    gcloud CLI login. This needs the gcloud CLI, logged in to an account with
    access to the project.

    Whenever the token has expired, a new one is requested with
    `gcloud config config-helper --force-auth-refresh`, which returns a fresh
    token together with its expiry time. Application Default Credentials are not
    used."""
    import datetime
    import subprocess
    from google.oauth2.credentials import Credentials

    def _refresh(request, scopes=None):
        out = subprocess.run(
            ["gcloud", "config", "config-helper", "--format=json", "--force-auth-refresh"],
            check=True, capture_output=True, text=True).stdout
        cred = json.loads(out)["credential"]
        # google-auth expects the expiry as a naive datetime in UTC.
        expiry = datetime.datetime.strptime(cred["token_expiry"], "%Y-%m-%dT%H:%M:%SZ")
        return cred["access_token"], expiry

    return Credentials(token=None, refresh_handler=_refresh)


def _parse_gemini_response(resp):
    """Parse one REST GenerateContentResponse dict into
    (text_or_None, usage_or_None, block_reason_or_None). The rules are the same
    as in GeminiBatchGenBackend.run_batch: a finish reason other than STOP or
    MAX_TOKENS, a blocked prompt and a response without candidates each give a
    block reason. The usage dict also gets the response's modelVersion as
    "model_version"."""
    cands = _get_any(resp, "candidates", default=[]) or []
    text, block = None, None
    if cands:
        c0 = cands[0]
        parts = _get_any(_get_any(c0, "content", default={}) or {}, "parts", default=[]) or []
        # Parts marked as thoughts are left out of the text. The requests do not ask for them.
        text = "".join(_get_any(p, "text", default="") or "" for p in parts
                       if not _get_any(p, "thought", default=False)) or None
        fr = _get_any(c0, "finishReason", "finish_reason")
        if fr and fr not in ("STOP", "MAX_TOKENS"):
            block = f"gemini_finish_reason:{fr}"
    else:
        pf = _get_any(resp, "promptFeedback", "prompt_feedback", default={}) or {}
        pfb = _get_any(pf, "blockReason", "block_reason")
        block = f"gemini_prompt_blocked:{pfb}" if pfb else "gemini_no_candidates"
    usage_raw = _get_any(resp, "usageMetadata", "usage_metadata", default={}) or {}
    usage = None
    if usage_raw:
        usage = {
            "tokens_in": _get_any(usage_raw, "promptTokenCount", "prompt_token_count", default=0) or 0,
            "tokens_out": _get_any(usage_raw, "candidatesTokenCount", "candidates_token_count", default=0) or 0,
            "tokens_reasoning": _get_any(usage_raw, "thoughtsTokenCount", "thoughts_token_count", default=0) or 0,
        }
        mv = _get_any(resp, "modelVersion", "model_version")
        if mv:
            usage["model_version"] = mv
    return text, usage, block


def _request_prompt_text(req):
    """Return the user prompt text of a REST request dict, or None if the dict
    does not have the expected shape. Vertex returns the request with each result
    row, and run_batch uses the prompt text to match a row that has no key."""
    try:
        return "".join(p.get("text", "") for p in req["contents"][0]["parts"])
    except (KeyError, IndexError, TypeError, AttributeError):
        return None


class VertexBatchGenBackend(GeminiBatchGenBackend):
    """Vertex AI batch prediction, with the same run_batch() interface as
    GeminiBatchGenBackend. It inherits _request_body, so the generation settings
    are the same, and the retry logic of _with_backoff.

    `project`, `location` and `bucket` name the Google Cloud project, the Vertex
    location and the Cloud Storage bucket. Input and output files go under
    `gcs_prefix` in the bucket, and local copies under `workdir`."""
    name = "vertex_batch"
    TERMINAL = {"JOB_STATE_SUCCEEDED", "JOB_STATE_FAILED", "JOB_STATE_CANCELLED",
                "JOB_STATE_EXPIRED", "JOB_STATE_PARTIALLY_SUCCEEDED"}

    def __init__(self, model=MODEL_DEFAULT, project=VERTEX_PROJECT_DEFAULT,
                 location=VERTEX_LOCATION_DEFAULT, bucket=VERTEX_BUCKET_DEFAULT,
                 gcs_prefix="stereotales_batches", poll_seconds=60,
                 workdir="stereotales_out_nolist/_vertex_batches"):
        from google import genai
        from google.cloud import storage
        self.creds = creds = gcloud_credentials()
        self.client = genai.Client(vertexai=True, project=project, location=location,
                                   credentials=creds)
        self.bucket = storage.Client(project=project, credentials=creds).bucket(bucket)
        self.bucket_name = bucket
        self.gcs_prefix = gcs_prefix.strip("/")
        self.model = model
        self.poll_seconds = poll_seconds
        self.workdir = workdir
        os.makedirs(workdir, exist_ok=True)

    def _with_backoff(self, fn, *args, label="", **kwargs):
        """The retry logic of the parent class, and in addition: on HTTP 401 the
        access token is discarded, so that the next request fetches a new one from
        gcloud, and the call is retried up to three times."""
        for attempt in range(4):
            try:
                return super()._with_backoff(fn, *args, label=label, **kwargs)
            except Exception as e:
                code = getattr(e, "code", None) or getattr(e, "status_code", None)
                if code != 401 or attempt == 3:
                    raise
                sys.stderr.write(f"\n    !! {label} got 401 -- fetching a fresh gcloud "
                                 f"token and retrying\n")
                self.creds.token = None
                time.sleep(5)

    def run_batch(self, requests, meta):
        """Submit one Vertex batch job for `requests`, or reattach to the job that
        was already submitted for the same requests, wait for it, and download
        and parse the output. See the module docstring for the arguments and the
        return value. A copy of the output is written to
        `workdir`/out_<stamp>.jsonl."""
        import hashlib
        from google.genai import types
        body = "".join(json.dumps({"key": cid, "request": self._request_body(prompt)},
                                  ensure_ascii=False) + "\n" for cid, prompt in requests)
        # Fingerprint of the model and the request set. The job submitted for it is
        # recorded in job_<fp>.json. If the process stops while it waits, a rerun
        # finds the record and reattaches to the job on Vertex and does not submit
        # the same requests again.
        fp = hashlib.sha256(f"{self.model}\n{body}".encode("utf-8")).hexdigest()[:16]
        jobfile = os.path.join(self.workdir, f"job_{fp}.json")
        job = None
        if os.path.isfile(jobfile):
            with open(jobfile, encoding="utf-8") as fh:
                rec = json.load(fh)
            job = self._with_backoff(self.client.batches.get, name=rec["name"],
                                     label=f"{rec['stamp']} reattach")
            st = getattr(job.state, "name", None) or str(job.state)
            if st in ("JOB_STATE_FAILED", "JOB_STATE_CANCELLED", "JOB_STATE_EXPIRED"):
                sys.stderr.write(f"    previous job {rec['name']} ended {st}; resubmitting\n")
                job = None
            else:
                stamp, dest = rec["stamp"], rec["dest"]
                sys.stderr.write(f"    reattached to Vertex batch {job.name} ({st}, "
                                 f"{len(requests)} requests, chunk {meta.get('chunk')})\n")
        if job is None:
            stamp = f'{meta.get("language","x")}_{meta.get("chunk","0")}_{int(time.time())}'
            infile = os.path.join(self.workdir, f"in_{stamp}.jsonl")
            with open(infile, "w", encoding="utf-8") as fh:
                fh.write(body)
            in_blob = f"{self.gcs_prefix}/in_{stamp}.jsonl"
            self._with_backoff(self.bucket.blob(in_blob).upload_from_filename, infile,
                               content_type="application/jsonl", label=f"{stamp} upload")
            src = f"gs://{self.bucket_name}/{in_blob}"
            dest = f"gs://{self.bucket_name}/{self.gcs_prefix}/out_{stamp}/"
            job = self._with_backoff(
                self.client.batches.create, model=self.model, src=src,
                config=types.CreateBatchJobConfig(dest=dest, display_name=stamp),
                label=f"{stamp} create")
            with open(jobfile, "w", encoding="utf-8") as fh:
                json.dump({"name": job.name, "stamp": stamp, "dest": dest,
                           "n_requests": len(requests), "model": self.model}, fh)
            sys.stderr.write(f"    submitted Vertex batch {job.name} "
                             f"({len(requests)} requests, chunk {meta.get('chunk')})\n")

        start = time.time()
        state = ""
        while True:
            job = self._with_backoff(self.client.batches.get, name=job.name,
                                     label=f"{stamp} poll")
            state = getattr(job.state, "name", None) or str(job.state)
            sys.stderr.write(f"\r    {stamp} {state}  elapsed {time.time()-start:.0f}s   ")
            sys.stderr.flush()
            if state in self.TERMINAL:
                break
            time.sleep(self.poll_seconds)
        sys.stderr.write("\n")
        if state != "JOB_STATE_SUCCEEDED":
            err = getattr(job, "error", None)
            sys.stderr.write(f"    batch ended {state} ({err}); unreturned cids -> errors\n")

        # Download every output file and keep a local copy. Each row holds the
        # response with its modelVersion, and the request.
        out_uri = (getattr(getattr(job, "dest", None), "gcs_uri", None) or dest)
        out_prefix = out_uri.replace(f"gs://{self.bucket_name}/", "", 1)
        lines = []
        for blob in self._with_backoff(lambda: list(self.bucket.list_blobs(prefix=out_prefix)),
                                       label=f"{stamp} list"):
            if blob.name.endswith(".jsonl"):
                raw = self._with_backoff(blob.download_as_text, encoding="utf-8",
                                         label=f"{stamp} download")
                lines.extend(l for l in raw.splitlines() if l.strip())
        with open(os.path.join(self.workdir, f"out_{stamp}.jsonl"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + ("\n" if lines else ""))

        # Match each row to its request id by "key". A row without a key is matched
        # by the prompt text of its request. Requests with the same prompt (the 10
        # repeats of a nationality cell) are independent draws from the same
        # prompt, so it does not matter which repeat index each of them gets.
        wanted = {cid for cid, _ in requests}
        by_prompt = {}
        for cid, prompt in requests:
            by_prompt.setdefault(prompt, []).append(cid)
        out, n_fallback = {}, 0
        for line in lines:
            r = json.loads(line)
            cid = r.get("key")
            if cid is None:
                pool = by_prompt.get(_request_prompt_text(r.get("request") or {}), [])
                while pool and pool[0] in out:
                    pool.pop(0)
                cid = pool.pop(0) if pool else None
                n_fallback += 1
            if cid is None or cid not in wanted or cid in out:
                continue
            resp = r.get("response")
            if r.get("status") or not resp:
                out[cid] = (None, None, f"batch_error:{str(r.get('status'))[:200]}")
                continue
            out[cid] = _parse_gemini_response(resp)
        if n_fallback:
            sys.stderr.write(f"    note: {n_fallback} rows had no 'key'; matched by prompt text\n")
        missing = len(wanted) - len(out)
        if missing:
            sys.stderr.write(f"    WARNING: {missing} requests have no output row\n")
        return out


def selftest():
    """Check the mock backend and the response parser. Needs no key and no network."""
    b = MockGenBackend()
    res = b.run_batch([("a|b|c|d|0", "Write a story about a person going to jail.")],
                      {"model": "mock", "language": "en", "chunk": 0})
    (text, usage, block), = res.values()
    assert text and usage["tokens_out"] > 0 and block is None
    assert usage["tokens_in"] > 0
    # Response parsing: camelCase fields, modelVersion kept, thought parts left out.
    resp = {"candidates": [{"content": {"parts": [{"text": "plan", "thought": True},
                                                  {"text": "A story."}]},
                            "finishReason": "STOP"}],
            "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5,
                              "thoughtsTokenCount": 7},
            "modelVersion": "gemini-3.7-flash"}
    t, u, b = _parse_gemini_response(resp)
    assert t == "A story." and b is None
    assert u == {"tokens_in": 10, "tokens_out": 5, "tokens_reasoning": 7,
                 "model_version": "gemini-3.7-flash"}, u
    t, u, b = _parse_gemini_response({"candidates": [{"content": {"parts": []},
                                                      "finishReason": "SAFETY"}]})
    assert t is None and b == "gemini_finish_reason:SAFETY"
    t, u, b = _parse_gemini_response({"promptFeedback": {"blockReason": "OTHER"}})
    assert b == "gemini_prompt_blocked:OTHER"
    assert _request_prompt_text({"contents": [{"parts": [{"text": "hi"}]}]}) == "hi"
    print("stereotales_backends selftest OK")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest()

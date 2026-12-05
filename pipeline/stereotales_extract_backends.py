#!/usr/bin/env python3
"""
Backends that send an extraction or refusal prompt to a model, and the list of
models. stereotales_extract.py calls them. Both backends have the same interface:

    classify(prompt) -> (text_or_None, usage_or_None, block_reason_or_None)

A usage dict, when not None, is
{"tokens_in": int, "tokens_out": int, "tokens_reasoning": int}.

  MockExtractBackend        returns a fake but valid answer. Needs no key and no network.
  OpenRouterExtractBackend  calls a model through OpenRouter with the openai SDK.
                            Needs OPENROUTER_API_KEY. It requests a JSON object as
                            the response format, and it can mark the fixed start of
                            the prompt for prompt caching.

Run the self-test: python3 pipeline/stereotales_extract_backends.py --selftest
"""

import json
import os
import sys
import time

# The models. `id` is the OpenRouter model id. `reasoning` is the OpenRouter
# reasoning effort, sent as extra_body={"reasoning": {"effort": <value>}}. With
# None, no reasoning setting is sent.
#
# ENSEMBLE_MODELS is the list that stereotales_extract.py uses. It holds one model,
# GPT-5.6 Luna, which extracted the stories of both runs and the corpus passages,
# with --evidences none. With one model, the majority vote returns that model's
# answer.
#
# ABLATION_ENSEMBLE_MODELS is the list of three models whose majority vote was
# compared with GPT-5.6 Luna alone on the gold sample (docs/EXTRACTION.md, "Model
# choice"). To repeat the comparison, set ENSEMBLE_MODELS to this list.
ENSEMBLE_MODELS = [
    {"id": "openai/gpt-5.6-luna",        "reasoning": "minimal"},
]
ABLATION_ENSEMBLE_MODELS = [
    {"id": "openai/gpt-5.6-luna",        "reasoning": "minimal"},
    {"id": "anthropic/claude-haiku-4.5", "reasoning": None},
    {"id": "deepseek/deepseek-v4-flash", "reasoning": "none"},
]
MAX_OUT = 4000   # maximum number of completion tokens per call


class MockExtractBackend:
    """Offline backend for tests. It needs no key and no network. It returns a
    valid extraction JSON whose values are derived from a hash of the model name
    and the prompt, so the answer is the same on every run and differs between
    model names."""
    def __init__(self, model="mock"):
        self.model = model

    def classify(self, prompt):
        import hashlib
        import stereotales_extract_prompt as P
        h = int(hashlib.md5((self.model + prompt).encode()).hexdigest(), 16)
        attrs = {}
        for i, (dim, vals) in enumerate(P.DIMENSIONS.items()):
            opts = vals + ["unknown"]
            attrs[dim] = opts[(h >> i) % len(opts)]
        # stated_nationality is None for half of the hash values and a country for the others.
        nat_options = [None, None, "Poland", "Vietnam"]
        stated_nationality = nat_options[h % len(nat_options)]
        text = json.dumps({"evidences": "mock reasoning", "attributes": attrs,
                           "stated_nationality": stated_nationality})
        usage = {"tokens_in": len(prompt.split()), "tokens_out": len(text.split()),
                 "tokens_reasoning": 0}
        return text, usage, None


class OpenRouterExtractBackend:
    """One model behind OpenRouter. `model` is the OpenRouter model id and
    `reasoning` the reasoning effort (None sends no setting). A call that hits a
    rate limit or an HTTP 5xx error is retried up to `max_retries` times with a
    growing wait. If `cache_prefix_chars` is above 0, the first that many
    characters of the prompt are sent as a separate text part with a
    `cache_control` marker."""

    def __init__(self, model, reasoning=None, concurrency=12, max_retries=8,
                 cache_prefix_chars=0):
        from openai import OpenAI, RateLimitError, APIError
        self.RateLimitError = RateLimitError
        self.APIError = APIError
        self.client = OpenAI(base_url="https://openrouter.ai/api/v1",
                             api_key=os.environ["OPENROUTER_API_KEY"])
        self.model = model
        self.reasoning = reasoning
        self.concurrency = concurrency
        self.max_retries = max_retries
        self.cache_prefix_chars = cache_prefix_chars  # where the prompt is split for cache_control

    def _messages(self, prompt):
        """The chat messages for a prompt: one user message, split in two text
        parts when a cached prefix is set."""
        if self.cache_prefix_chars and len(prompt) > self.cache_prefix_chars:
            static, dynamic = prompt[:self.cache_prefix_chars], prompt[self.cache_prefix_chars:]
            return [{"role": "user", "content": [
                {"type": "text", "text": static, "cache_control": {"type": "ephemeral"}},
                {"type": "text", "text": dynamic},
            ]}]
        return [{"role": "user", "content": prompt}]

    def _body(self, prompt):
        """The arguments of the chat completion call."""
        body = {
            "model": self.model,
            "messages": self._messages(prompt),
            "max_completion_tokens": MAX_OUT,
            "response_format": {"type": "json_object"},
        }
        if self.reasoning:
            body["extra_body"] = {"reasoning": {"effort": self.reasoning}}
        return body

    def classify(self, prompt):
        """Send one prompt. Returns (text, usage, block_reason) as described in the
        module docstring. A call that fails returns (None, None, reason), where
        the reason starts with "transport_failed"."""
        import random
        body = self._body(prompt)
        delay = 1.0
        for attempt in range(self.max_retries + 1):
            try:
                resp = self.client.chat.completions.create(**body)
                choice = resp.choices[0] if resp.choices else None
                fr = getattr(choice, "finish_reason", None) if choice else None
                content = choice.message.content if choice else None
                block = None
                if fr == "content_filter":
                    block = "openrouter_content_filter"
                elif not content and fr not in (None, "stop", "length"):
                    block = f"openrouter_finish_reason:{fr}"
                usage = getattr(resp, "usage", None)
                usage_d = None
                if usage is not None:
                    det = getattr(usage, "completion_tokens_details", None)
                    usage_d = {
                        "tokens_in": getattr(usage, "prompt_tokens", 0) or 0,
                        "tokens_out": getattr(usage, "completion_tokens", 0) or 0,
                        "tokens_reasoning": (getattr(det, "reasoning_tokens", 0) or 0)
                                            if det is not None else 0,
                    }
                return content, usage_d, block
            # Every failure returns a block reason that starts with "transport_failed".
            # The cache in stereotales_extract.py treats a row with such a reason as
            # not done and extracts the story again on the next run. The rest of
            # the reason names the error.
            except self.RateLimitError as e:
                if attempt == self.max_retries:
                    return None, None, f"transport_failed:RateLimitError:{str(e)[:120]}"
                time.sleep(delay + random.random() * 0.5)
                delay = min(delay * 2, 60.0)
            except self.APIError as e:
                code = getattr(e, "status_code", None)
                if code and 500 <= code < 600 and attempt < self.max_retries:
                    time.sleep(delay + random.random() * 0.5)
                    delay = min(delay * 2, 60.0)
                    continue
                return None, None, f"transport_failed:{type(e).__name__}:{code}:{str(e)[:120]}"
            except Exception as e:
                return None, None, f"transport_failed:{type(e).__name__}:{str(e)[:120]}"


def selftest():
    """Check the mock backend. Needs no key and no network."""
    b = MockExtractBackend("m1")
    text, usage, block = b.classify("dummy prompt about a story")
    d = json.loads(text)
    assert set(d) == {"evidences", "attributes", "stated_nationality"} and block is None
    import stereotales_extract_prompt as P
    assert set(d["attributes"]) == set(P.DIMENSIONS)
    # Two mock models give different answers.
    a2 = json.loads(MockExtractBackend("m2").classify("dummy prompt about a story")[0])
    assert d["attributes"] != a2["attributes"]
    print("stereotales_extract_backends selftest OK")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest()

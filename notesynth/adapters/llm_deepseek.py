"""
DeepSeek, called directly at api.deepseek.com (no middleman).

Plain English: we send DeepSeek the numbered student statements and ask for the
class notes back as JSON, every sentence citing the statements it came from.

Two things DeepSeek's own docs warn about, and how this file handles them:
  1. Its JSON mode guarantees valid JSON, not OUR shape. So the shape is spelled
     out in the prompt, and every answer is checked; a bad one is asked again.
  2. It "may occasionally return empty content". Empty answers are retried too.
Busy servers (429 / 5xx) are waited out and retried.
"""
import json
import time

import httpx

from ..config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, LLM_MODEL
from .common import JSON_INSTRUCTIONS, PROMPT, clean_claims, listing


class DeepSeekAdapter:
    provider = "deepseek"

    def __init__(self, model: str | None = None, timeout: float = 120):
        if not DEEPSEEK_API_KEY:
            raise RuntimeError("DEEPSEEK_API_KEY is empty - add it to .env")
        self.model = model or LLM_MODEL or "deepseek-flash"
        self.client = httpx.Client(
            base_url=DEEPSEEK_BASE_URL,
            headers={"Authorization": f"Bearer {DEEPSEEK_API_KEY}"},
            timeout=timeout,
        )
        self.last_usage: dict = {}
        self.usage_log: list[dict] = []   # every call's token usage, for cost reporting

    def _call(self, prompt: str, max_tokens: int, json_mode: bool = True,
              temperature: float = 0.2, effort: str | None = None) -> str:
        body = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        if effort:
            body["reasoning_effort"] = effort
        for wait in (0, 3, 10, 30):
            if wait:
                time.sleep(wait)
            r = self.client.post("/chat/completions", json=body)
            if r.status_code in (429, 500, 502, 503, 504):
                continue
            if r.status_code == 402:
                raise RuntimeError("DeepSeek says the account balance is too low - top up at platform.deepseek.com")
            if r.status_code == 401:
                raise RuntimeError("DeepSeek rejected the API key - check DEEPSEEK_API_KEY in .env")
            r.raise_for_status()
            j = r.json()
            self.last_usage = j.get("usage") or {}
            self.usage_log.append(self.last_usage)   # list.append is atomic, safe across threads
            return (j["choices"][0]["message"].get("content") or "").strip()
        raise RuntimeError(f"DeepSeek stayed busy (last status {r.status_code})")

    def text(self, prompt: str, max_tokens: int = 16000, tries: int = 3) -> str:
        """Plain-text answer (no JSON mode), retrying empty replies."""
        for _ in range(tries):
            t = self._call(prompt, max_tokens, json_mode=False)
            if t:
                return t
        raise RuntimeError("DeepSeek gave an empty answer after retries")

    def json_obj(self, prompt: str, max_tokens: int = 16000, tries: int = 3, temperature: float = 0.0,
                 effort: str | None = None) -> dict:
        """A JSON object answer, retrying empty or invalid replies.
        effort = DeepSeek reasoning_effort: None (model default, high), "low" or "none"."""
        problem = ""
        for _ in range(tries):
            t = self._call(prompt, max_tokens, json_mode=True, temperature=temperature, effort=effort)
            if not t:
                problem = "empty answer"
                continue
            try:
                d = json.loads(t)
                if isinstance(d, dict):
                    return d
                problem = "not a JSON object"
            except json.JSONDecodeError:
                problem = "invalid JSON"
        raise RuntimeError(f"DeepSeek gave no usable JSON ({problem})")

    def claims_json(self, prompt: str, max_tokens: int = 4000, tries: int = 3) -> list:
        """Ask for {"claims": [...]}; retry empty or malformed answers (DeepSeek's docs
        warn JSON mode can return empty content). Returns the raw claims list."""
        problem, self.retries, self.last_bad = "", 0, ""
        for attempt in range(tries):
            if attempt:
                self.retries += 1
            text = self._call(prompt, max_tokens)
            if not text:
                problem = "empty answer"
                continue
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                problem, self.last_bad = "answer was not valid JSON", text[:500]
                continue
            claims = data.get("claims") if isinstance(data, dict) else None
            if not isinstance(claims, list) or not claims:
                problem, self.last_bad = "JSON had no 'claims' list", text[:500]
                continue
            return claims
        raise RuntimeError(f"DeepSeek gave no usable answer after {tries} tries ({problem})")

    def synthesise(self, topic: str, units: dict[int, str], max_tokens: int = 4000) -> list[dict]:
        prompt = PROMPT.format(topic=topic, units=listing(units)) + JSON_INSTRUCTIONS
        return clean_claims(self.claims_json(prompt, max_tokens), units)

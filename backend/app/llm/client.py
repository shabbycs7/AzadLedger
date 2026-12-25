"""Optional language model. The system is complete without one (LLM_PROVIDER=mock).

Rules enforced here, not left to the prompt:
- nothing is sent to a remote provider without the worker's EXTERNAL_AI_PROCESSING consent (checked by callers via `allowed`)
- phone numbers, CNICs and known names are removed first
- any number in the output that is not in the input makes the output rejected (no invented amounts, dates or sections)
"""
import json
import re
from urllib.parse import urlparse

import httpx

from ..config import get_settings
from ..services.textnorm import ascii_digits

CNIC = re.compile(r"\b\d{5}-?\d{7}-?\d\b")
PHONE = re.compile(r"(?:\+92|0092|0)[\s-]?3\d{2}[\s-]?\d{7}\b")
SYSTEM = ("You help an NGO organise reports from workers in Sindh, Pakistan. Use only facts in the text. Never add names, amounts, dates or laws. "
          "Never judge honesty or guilt. If something is unclear, say it is unclear.")


class LLMUnavailable(Exception):
    pass


def redact(text: str, names: list[str] | None = None) -> str:
    text = PHONE.sub("[phone removed]", CNIC.sub("[CNIC removed]", ascii_digits(text)))
    for n in names or []:
        if n and len(n) > 2:
            text = re.sub(re.escape(n), "[name removed]", text, flags=re.I)
    return text


def invented_numbers(source: str, output: str) -> set[str]:
    def nums(s: str) -> set[str]:
        return {n.replace(",", "").rstrip(".") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", ascii_digits(s))}

    return nums(output) - nums(source)


class LLMClient:
    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self.s = get_settings()
        self.transport = transport

    @property
    def enabled(self) -> bool:
        return self.s.llm_provider in ("anthropic", "openai_compatible") and bool(self.s.llm_model)

    @property
    def is_local(self) -> bool:
        host = urlparse(self.s.llm_base_url).hostname or ""
        return self.s.llm_provider == "openai_compatible" and host in ("localhost", "127.0.0.1", "::1", "host.docker.internal")

    @property
    def mode(self) -> str:
        return f"{self.s.llm_provider}:{self.s.llm_model}"[:30] if self.enabled else "rules (mock mode)"

    def allowed(self, external_consent: bool) -> bool:
        return self.enabled and (self.is_local or external_consent)

    def complete(self, prompt: str, *, max_tokens: int = 900) -> str:
        if not self.enabled:
            raise LLMUnavailable("mock mode")
        with httpx.Client(timeout=90, transport=self.transport) as c:
            if self.s.llm_provider == "anthropic":
                base = (self.s.llm_base_url or "https://api.anthropic.com").rstrip("/")
                resp = c.post(f"{base}/v1/messages", headers={"x-api-key": self.s.llm_api_key, "anthropic-version": "2023-06-01"},
                              json={"model": self.s.llm_model, "max_tokens": max_tokens, "system": SYSTEM, "messages": [{"role": "user", "content": prompt}]})
                resp.raise_for_status()
                return "".join(b.get("text", "") for b in resp.json()["content"]).strip()
            headers = {"Authorization": f"Bearer {self.s.llm_api_key}"} if self.s.llm_api_key else {}
            resp = c.post(f"{self.s.llm_base_url.rstrip('/')}/chat/completions", headers=headers,
                          json={"model": self.s.llm_model, "max_tokens": max_tokens,
                                "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]})
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"].strip()

    def grounded(self, instruction: str, source: str, *, names: list[str] | None = None) -> str:
        """Run a text task and reject the result if it contains a number the source does not."""
        clean = redact(source, names)
        out = self.complete(f"{instruction}\n\n<report>\n{clean}\n</report>")
        extra = invented_numbers(clean, out)
        if extra:
            raise LLMUnavailable(f"output rejected: numbers not in the source ({', '.join(sorted(extra))})")
        return out


def dumps(data) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)

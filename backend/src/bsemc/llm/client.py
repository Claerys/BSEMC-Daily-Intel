"""Provider-independent LLM access (docs/08-llm-strategy.md).

- `typed_call` sends a JSON schema from a Pydantic model, validates the reply and allows one repair
  retry (FlatJai's pattern). Every call is logged to `llm_call` and cached by input hash, so a rerun
  or a backtest with the same prompt version gets the same answer at zero cost.
- Providers: `openai_compatible` (Ollama, vLLM, LM Studio, OpenAI itself) and `anthropic`.
  Which one each task uses is configuration (BSEMC_LLM_* settings), never code.
- Prompts live in bsemc/llm/prompts/<task>.yaml; the prompt version is the file's content hash.
"""

import hashlib
import json
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol, TypeVar

import httpx
import yaml
from jinja2 import Environment, StrictUndefined
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.errors import PermanentError, RetryableError
from ..core.logging import get_logger
from .models import LLMCall

log = get_logger(__name__)
T = TypeVar("T", bound=BaseModel)
PROMPTS = Path(__file__).parent / "prompts"
_jinja = Environment(undefined=StrictUndefined, autoescape=False, keep_trailing_newline=True)  # noqa: S701 (prompts are not HTML)


@dataclass(frozen=True)
class Prompt:
    task: str
    version: str
    system: str
    user_template: str
    max_output_tokens: int

    def render(self, **kw: Any) -> str:
        return _jinja.from_string(self.user_template).render(**kw)


@lru_cache
def load_prompt(task: str) -> Prompt:
    raw = (PROMPTS / f"{task}.yaml").read_text(encoding="utf-8")
    data = yaml.safe_load(raw)
    version = f"{task}@{hashlib.sha256(raw.encode()).hexdigest()[:10]}"
    return Prompt(task, version, data["system"], data["user"], int(data.get("max_output_tokens", 1200)))


@dataclass
class Completion:
    text: str
    input_tokens: int
    output_tokens: int
    finish_reason: str | None


class Provider(Protocol):
    name: str
    model: str

    def complete(
        self, system: str, messages: list[dict[str, str]], schema: dict[str, Any], max_tokens: int
    ) -> Completion: ...


class OpenAICompatible:
    """Any server speaking the OpenAI chat API with JSON-schema output (Ollama, vLLM, OpenAI)."""

    name = "openai_compatible"

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "unused",
        timeout_s: float = 180,
        no_thinking: bool = True,
    ) -> None:
        from openai import OpenAI

        self.model = model
        # Qwen3 and other reasoning models otherwise spend most tokens on hidden reasoning (measured
        # 2026-11-29 on qwen3:8b: 120 completion tokens for a 6-token JSON reply).
        self.extra = {"reasoning_effort": "none"} if no_thinking else {}
        self._c = OpenAI(base_url=base_url, api_key=api_key, timeout=timeout_s, max_retries=0)

    def complete(
        self, system: str, messages: list[dict[str, str]], schema: dict[str, Any], max_tokens: int
    ) -> Completion:
        import openai

        try:
            r = self._c.chat.completions.create(  # type: ignore[call-overload]
                model=self.model,
                messages=[{"role": "system", "content": system}, *messages],
                response_format={"type": "json_schema", "json_schema": {"name": "out", "schema": schema}},
                temperature=0,
                max_tokens=max_tokens,
                extra_body=self.extra or None,
            )
        except (openai.APITimeoutError, openai.APIConnectionError, openai.InternalServerError) as e:
            raise RetryableError(f"LLM unavailable: {e}") from e
        ch = r.choices[0]
        return Completion(
            ch.message.content or "",
            r.usage.prompt_tokens if r.usage else 0,
            r.usage.completion_tokens if r.usage else 0,
            ch.finish_reason,
        )


class Anthropic:
    """Anthropic Messages API over plain HTTP (no SDK dependency). JSON is requested in the prompt
    and validated by the caller, like every other provider."""

    name = "anthropic"

    def __init__(self, model: str, api_key: str, timeout_s: float = 120) -> None:
        self.model = model
        self._h = httpx.Client(
            base_url="https://api.anthropic.com",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            timeout=timeout_s,
        )

    def complete(
        self, system: str, messages: list[dict[str, str]], schema: dict[str, Any], max_tokens: int
    ) -> Completion:
        sys = f"{system}\n\nReply with one JSON object matching this JSON schema, and nothing else:\n{json.dumps(schema)}"
        try:
            r = self._h.post(
                "/v1/messages",
                json={
                    "model": self.model,
                    "system": sys,
                    "messages": messages,
                    "max_tokens": max_tokens,
                    "temperature": 0,
                },
            )
        except httpx.HTTPError as e:
            raise RetryableError(f"Anthropic unavailable: {e}") from e
        if r.status_code in (429, 500, 502, 503, 529):
            raise RetryableError(f"Anthropic HTTP {r.status_code}")
        if r.status_code >= 400:
            raise PermanentError(f"Anthropic HTTP {r.status_code}: {r.text[:300]}")
        d = r.json()
        text = "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text")
        u = d.get("usage", {})
        return Completion(text, u.get("input_tokens", 0), u.get("output_tokens", 0), d.get("stop_reason"))


def _strip(text: str) -> str:
    if "</think>" in text:
        text = text.split("</think>", 1)[1]
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    return text.strip()


class LLMUnavailable(PermanentError):
    pass


class LLM:
    def __init__(
        self, provider: Provider, price_in_per_mtok: float = 0.0, price_out_per_mtok: float = 0.0
    ) -> None:
        self.provider = provider
        self.price_in, self.price_out = price_in_per_mtok, price_out_per_mtok

    def typed_call(
        self, session: Session, task: str, out: type[T], use_cache: bool = True, **vars: Any
    ) -> tuple[T, int]:
        """Returns (parsed output, llm_call id). Raises PermanentError if the reply never validates."""
        prompt = load_prompt(task)
        user = prompt.render(**vars)
        schema = out.model_json_schema()
        key = hashlib.sha256(
            json.dumps(
                [self.provider.name, self.provider.model, prompt.version, prompt.system, user, schema],
                sort_keys=True,
            ).encode()
        ).hexdigest()
        if use_cache:
            hit = session.scalars(
                select(LLMCall)
                .where(LLMCall.input_hash == key, LLMCall.parsed_ok.is_(True))
                .order_by(LLMCall.id.desc())
            ).first()
            if hit and hit.response_text is not None:
                return out.model_validate_json(_strip(hit.response_text)), hit.id
        messages = [{"role": "user", "content": user}]
        t0 = time.perf_counter()
        tokens_in = tokens_out = 0
        text, err, parsed = "", None, None
        for attempt in (1, 2):
            c = self.provider.complete(prompt.system, messages, schema, prompt.max_output_tokens)
            tokens_in, tokens_out, text = tokens_in + c.input_tokens, tokens_out + c.output_tokens, c.text
            try:
                parsed = out.model_validate_json(_strip(text))
                err = None
                break
            except ValueError as e:
                err = str(e)[:1500]
                if attempt == 1:
                    messages += [
                        {"role": "assistant", "content": text},
                        {
                            "role": "user",
                            "content": f"That JSON is invalid:\n{err}\nReply with corrected JSON only.",
                        },
                    ]
        call = LLMCall(
            task=task,
            provider=self.provider.name,
            model=self.provider.model,
            prompt_version=prompt.version,
            input_hash=key,
            request={"system": prompt.system, "user": user},
            response_text=text,
            parsed_ok=parsed is not None,
            error=err,
            input_tokens=tokens_in,
            output_tokens=tokens_out,
            cost_usd=(tokens_in * self.price_in + tokens_out * self.price_out) / 1e6,
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )
        session.add(call)
        session.flush()
        if parsed is None:
            raise PermanentError(f"{task}: model output never validated: {err}")
        return parsed, call.id


def default_llm() -> LLM | None:
    """The configured LLM, or None when none is configured or reachable (the pipeline then degrades
    to deterministic templates instead of failing)."""
    s = get_settings()
    if s.llm_provider == "none":
        return None
    if s.llm_provider == "anthropic":
        if not s.anthropic_api_key:
            return None
        return LLM(Anthropic(s.llm_model, s.anthropic_api_key), s.llm_price_in, s.llm_price_out)
    try:
        httpx.get(s.llm_base_url.rstrip("/").removesuffix("/v1") + "/", timeout=10)
    except httpx.HTTPError:
        log.warning("llm.unreachable", base_url=s.llm_base_url)
        return None
    return LLM(
        OpenAICompatible(s.llm_base_url, s.llm_model, s.openai_api_key or "unused"),
        s.llm_price_in,
        s.llm_price_out,
    )

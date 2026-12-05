"""Small OpenAI Chat Completions client (standard library only).

- Strict JSON-schema structured output, then validated again here (`validate`).
- Timeout (default 20 s) and one retry on timeout, 429 or 5xx.
- Prompts are versioned files: prompts/<name>.v<version>.txt.
- One JSON log line per call: model, prompt_version, tokens, cost_usd, latency_ms, ok.
- AI_DISABLED=true raises AIDisabled before any network call.

The API key comes from OPENAI_API_KEY and is never logged.
"""

from __future__ import annotations

import base64
import json
import os
import re
import socket
import time
import urllib.error
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from ai_core.httpkit import log

API_URL = "https://api.openai.com/v1/chat/completions"
DEFAULT_TIMEOUT = 20.0
PROMPT_DIR = Path(__file__).parent / "prompts"
_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,40}$")
_MIN_ATTEMPT_S = 2.0  # don't start an attempt with less time than this left

_sleep = time.sleep


class LLMError(Exception):
    """The model call failed or returned output that doesn't match the schema."""


class AIDisabled(LLMError):
    """The AI_DISABLED kill switch is on."""


class SchemaError(LLMError):
    """Model output failed local schema validation."""


@dataclass
class LLMResult:
    data: Any
    model: str
    prompt_version: str
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    latency_ms: int


def ai_disabled() -> bool:
    return os.environ.get("AI_DISABLED", "").strip().lower() in ("1", "true", "yes", "on")


def load_prompt(name: str, version: int) -> str:
    if not _NAME_RE.match(str(name)) or not isinstance(version, int) or version < 1:
        raise LLMError("bad prompt name or version")
    path = PROMPT_DIR / f"{name}.v{version}.txt"
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        raise LLMError(f"prompt not found: {name}.v{version}") from exc


# --- local schema validation -------------------------------------------------

_TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, int | float) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "null": lambda v: v is None,
}


def validate(value: Any, schema: dict, path: str = "$") -> None:
    """Check `value` against the subset of JSON Schema we use. Raises SchemaError."""
    types = schema.get("type")
    if types is not None:
        types = [types] if isinstance(types, str) else types
        if not any(_TYPES[t](value) for t in types):
            raise SchemaError(f"{path}: expected {'|'.join(types)}")
    if "enum" in schema and value not in schema["enum"]:
        raise SchemaError(f"{path}: not an allowed value")
    if _TYPES["number"](value):
        if "minimum" in schema and value < schema["minimum"]:
            raise SchemaError(f"{path}: below minimum")
        if "maximum" in schema and value > schema["maximum"]:
            raise SchemaError(f"{path}: above maximum")
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            raise SchemaError(f"{path}: too short")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            raise SchemaError(f"{path}: too long")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            raise SchemaError(f"{path}: does not match pattern")
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            raise SchemaError(f"{path}: too few items")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            raise SchemaError(f"{path}: too many items")
        if "items" in schema:
            for i, item in enumerate(value):
                validate(item, schema["items"], f"{path}[{i}]")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                raise SchemaError(f"{path}.{key}: missing")
        if schema.get("additionalProperties") is False:
            extra = set(value) - set(props)
            if extra:
                raise SchemaError(f"{path}: unexpected keys {sorted(extra)}")
        for key, sub in props.items():
            if key in value:
                validate(value[key], sub, f"{path}.{key}")


# --- the call ------------------------------------------------------------------


def _price(name: str) -> float:
    try:
        return float(os.environ.get(name, "0") or 0)
    except ValueError:
        return 0.0


def _usage(usage: dict) -> tuple[int, int, float]:
    p_tok = int(usage.get("prompt_tokens") or 0)
    c_tok = int(usage.get("completion_tokens") or 0)
    cost = (
        p_tok * _price("OPENAI_PRICE_IN_PER_1M") + c_tok * _price("OPENAI_PRICE_OUT_PER_1M")
    ) / 1_000_000
    return p_tok, c_tok, round(cost, 8)


def _is_timeout(exc: BaseException) -> bool:
    if isinstance(exc, TimeoutError | socket.timeout):
        return True
    if isinstance(exc, urllib.error.URLError):
        return isinstance(exc.reason, TimeoutError | socket.timeout)
    return False


def _post(body: bytes, key: str, timeout: float) -> dict:
    req = Request(  # noqa: S310 - fixed https URL
        API_URL,
        data=body,
        method="POST",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    with urlopen(req, timeout=timeout) as resp:  # noqa: S310
        return json.loads(resp.read())


def complete_json(
    *,
    prompt: str,
    version: int,
    schema_name: str,
    schema: dict,
    user_text: str,
    image: tuple[bytes, str] | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    deadline: float | None = None,
    request_id: str | None = None,
) -> LLMResult:
    """Run one prompt and return schema-valid JSON, or raise LLMError/AIDisabled."""
    prompt_version = f"{prompt}.v{version}"
    model = os.environ.get("OPENAI_MODEL", "").strip()
    started = time.monotonic()
    usage: dict = {}
    attempts = 0
    error: str | None = "unexpected"
    try:
        if ai_disabled():
            raise AIDisabled("AI is turned off (AI_DISABLED).")
        key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not model:
            raise LLMError("OPENAI_MODEL is not set")
        if not key:
            raise LLMError("OPENAI_API_KEY is not set")
        system = load_prompt(prompt, version)

        content: list[dict] = [{"type": "text", "text": user_text}]
        if image is not None:
            data, ctype = image
            url = f"data:{ctype};base64,{base64.b64encode(data).decode('ascii')}"
            content.append({"type": "image_url", "image_url": {"url": url, "detail": "low"}})
        body = json.dumps(
            {
                "model": model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": content},
                ],
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": schema_name, "strict": True, "schema": schema},
                },
            }
        ).encode()

        raw = None
        last_exc: Exception | None = None
        for attempt in range(2):
            this_timeout = timeout
            if deadline is not None:
                left = deadline - time.monotonic()
                if left < _MIN_ATTEMPT_S:
                    break
                this_timeout = min(timeout, left)
            if attempt:
                _sleep(0.3)
            attempts += 1
            try:
                raw = _post(body, key, this_timeout)
                break
            except urllib.error.HTTPError as exc:
                last_exc = exc
                if exc.code == 429 or exc.code >= 500:
                    continue
                raise LLMError(f"OpenAI HTTP {exc.code}") from exc
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                if _is_timeout(exc):
                    continue
                raise LLMError(f"OpenAI request failed: {type(exc).__name__}") from exc
        if raw is None:
            if last_exc is None:
                raise LLMError("no time left for the model call")
            if isinstance(last_exc, urllib.error.HTTPError):
                raise LLMError(f"OpenAI HTTP {last_exc.code}") from last_exc
            raise LLMError("OpenAI timed out") from last_exc

        usage = raw.get("usage") or {}
        try:
            message = raw["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("unexpected response shape") from exc
        if message.get("refusal"):
            raise LLMError("model refused")
        text = message.get("content")
        if not isinstance(text, str):
            raise LLMError("empty model output")
        try:
            data = json.loads(text)
        except ValueError as exc:
            raise LLMError("model output is not valid JSON") from exc
        validate(data, schema)

        p_tok, c_tok, cost = _usage(usage)
        error = None
        return LLMResult(
            data=data,
            model=model,
            prompt_version=prompt_version,
            prompt_tokens=p_tok,
            completion_tokens=c_tok,
            cost_usd=cost,
            latency_ms=int((time.monotonic() - started) * 1000),
        )
    except LLMError as exc:
        error = type(exc).__name__ + ": " + str(exc)[:200]
        raise
    finally:
        p_tok, c_tok, cost = _usage(usage)
        log(
            "llm_call",
            request_id,
            model=model or None,
            prompt_version=prompt_version,
            prompt_tokens=p_tok,
            completion_tokens=c_tok,
            cost_usd=cost,
            latency_ms=int((time.monotonic() - started) * 1000),
            attempts=attempts,
            ok=error is None,
            error=error,
        )

from __future__ import annotations

import json
import re
import time
from typing import Any

import httpx

from .config import env, llm_max_retries, llm_model, llm_provider, llm_temperature, llm_timeout


class LLMError(RuntimeError):
    pass


def complete_json(
    system: str,
    user: str,
    *,
    agent: str,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    last_error: Exception | None = None
    retries = llm_max_retries()
    for attempt in range(1, retries + 1):
        started = time.time()
        try:
            raw, usage = _complete(system, user)
            parsed = extract_json(raw)
            return {
                "ok": True,
                "agent": agent,
                "attempt": attempt,
                "raw": raw,
                "parsed": parsed,
                "usage": usage,
                "latency_sec": round(time.time() - started, 3),
                "provider": llm_provider(),
                "model": llm_model(),
                "metadata": metadata or {},
            }
        except Exception as exc:  # noqa: BLE001 - bounded retry around provider/parse errors
            last_error = exc
            user = (
                user
                + "\n\nPrevious response was invalid. Return ONLY valid JSON. Error: "
                + str(exc)
            )
    raise LLMError(f"{agent} failed after {retries} attempts: {last_error}")


def _complete(system: str, user: str) -> tuple[str, dict[str, Any]]:
    provider = llm_provider()
    if provider == "openai":
        return _openai(system, user)
    if provider == "ollama":
        return _ollama(system, user)
    raise LLMError(f"Unknown LLM_PROVIDER '{provider}'")


def _ollama(system: str, user: str) -> tuple[str, dict[str, Any]]:
    base = env("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    payload = {
        "model": llm_model(),
        "stream": False,
        "format": "json",
        "options": {
            "temperature": llm_temperature(),
            "num_ctx": int(env("LLM_NUM_CTX", "16384") or "16384"),
            "num_predict": int(env("LLM_NUM_PREDICT", "3500") or "3500"),
        },
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    timeout = httpx.Timeout(llm_timeout(), connect=15.0)
    with httpx.Client(timeout=timeout) as client:
        response = client.post(f"{base}/api/chat", json=payload)
        response.raise_for_status()
        data = response.json()
    content = ((data.get("message") or {}).get("content")) or data.get("response") or ""
    usage = {
        "prompt_tokens": data.get("prompt_eval_count"),
        "completion_tokens": data.get("eval_count"),
        "total_tokens": _sum_tokens(data.get("prompt_eval_count"), data.get("eval_count")),
        "measured": True,
        "cost_usd": None,
        "cost_note": "Local Ollama run; cloud cost not applicable.",
    }
    return content, usage


def _openai(system: str, user: str) -> tuple[str, dict[str, Any]]:
    key = env("OPENAI_API_KEY")
    if not key:
        raise LLMError("OPENAI_API_KEY is missing")
    base = env("OPENAI_BASE_URL", "https://api.openai.com/v1")
    payload = {
        "model": llm_model(),
        "temperature": llm_temperature(),
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    with httpx.Client(timeout=llm_timeout()) as client:
        response = client.post(f"{base}/chat/completions", json=payload, headers=headers)
        response.raise_for_status()
        data = response.json()
    content = data["choices"][0]["message"]["content"]
    usage_raw = data.get("usage") or {}
    usage = {
        "prompt_tokens": usage_raw.get("prompt_tokens"),
        "completion_tokens": usage_raw.get("completion_tokens"),
        "total_tokens": usage_raw.get("total_tokens"),
        "measured": True,
        "cost_usd": None,
        "cost_note": "Token counts measured; dollar cost not estimated.",
    }
    return content, usage


def extract_json(text: str) -> Any:
    text = (text or "").strip()
    if not text:
        raise ValueError("empty model response")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    match = re.search(r"(\{.*\}|\[.*\])", text, flags=re.DOTALL)
    if not match:
        raise ValueError("no JSON object found in model response")
    return json.loads(match.group(1))


def _sum_tokens(a: Any, b: Any) -> int | None:
    if isinstance(a, int) and isinstance(b, int):
        return a + b
    return None

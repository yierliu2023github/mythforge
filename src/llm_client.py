"""OpenAI-compatible chat client. `requests` is imported lazily."""
from __future__ import annotations

import json
import re
import time

from .config import Config, StageError, require_llm

TIMEOUT_S = 120
RETRIES = 2
BACKOFF_S = 5


def chat(messages: list, cfg: Config, *, json_mode: bool = True) -> str:
    """POST to {base}/chat/completions; return the assistant message text."""
    require_llm(cfg)
    try:
        import requests
    except ImportError:
        raise StageError("llm", "the 'requests' package is not installed (pip install requests)")

    url = cfg.llm_base_url.rstrip("/") + "/chat/completions"
    headers = {
        "Authorization": f"Bearer {cfg.llm_api_key}",
        "Content-Type": "application/json",
    }
    body = {"model": cfg.llm_model, "messages": messages}
    if json_mode:
        body["response_format"] = {"type": "json_object"}

    last_error = "unknown error"
    for attempt in range(RETRIES + 1):
        if attempt:
            time.sleep(BACKOFF_S)
        try:
            resp = requests.post(url, headers=headers, json=body, timeout=TIMEOUT_S)
            if resp.status_code >= 500 or resp.status_code == 429:
                last_error = f"HTTP {resp.status_code}"
                continue
            if resp.status_code >= 400:
                # client errors will not improve on retry; never echo headers
                if (resp.status_code == 400 and "response_format" in body
                        and "response_format" in resp.text):
                    # provider rejects JSON mode; retry once without it
                    body.pop("response_format")
                    resp = requests.post(url, headers=headers, json=body, timeout=TIMEOUT_S)
                    if resp.status_code < 400:
                        data = resp.json()
                        return data["choices"][0]["message"]["content"] or ""
                raise StageError("llm", f"HTTP {resp.status_code}: {resp.text[:200]}")
            data = resp.json()
            return data["choices"][0]["message"]["content"] or ""
        except StageError:
            raise
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            last_error = f"unexpected response shape: {exc}"
        except Exception as exc:  # network errors, timeouts
            last_error = f"{type(exc).__name__}: {str(exc)[:200]}"
    raise StageError("llm", f"request failed after {RETRIES + 1} attempts: {last_error}")


def strip_fences(text: str) -> str:
    text = text.strip()
    m = re.match(r"^```[a-zA-Z0-9]*\s*\n(.*?)\n?```\s*$", text, re.DOTALL)
    if m:
        return m.group(1).strip()
    return text


def _parse(text: str):
    cleaned = strip_fences(text)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        # tolerate prose around a JSON object/array
        for open_c, close_c in (("{", "}"), ("[", "]")):
            i, j = cleaned.find(open_c), cleaned.rfind(close_c)
            if i != -1 and j > i:
                try:
                    return json.loads(cleaned[i : j + 1])
                except json.JSONDecodeError:
                    pass
        raise


def chat_json(messages: list, cfg: Config, schema_hint: str = "the requested JSON schema"):
    """chat() then parse JSON; one repair retry; then StageError('llm')."""
    text = chat(messages, cfg)
    try:
        return _parse(text)
    except json.JSONDecodeError:
        pass
    repair = list(messages) + [
        {"role": "assistant", "content": text},
        {
            "role": "user",
            "content": "Return only valid JSON matching this schema: "
            + schema_hint
            + ". No prose, no code fences.",
        },
    ]
    text2 = chat(repair, cfg)
    try:
        return _parse(text2)
    except json.JSONDecodeError as exc:
        raise StageError("llm", f"invalid JSON after one repair retry: {exc}")

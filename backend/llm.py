from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import urllib.request
from contextlib import nullcontext
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlparse
from gpu_lease import GenerationBusyError, generation_gpu


@dataclass
class AIConfig:
    enabled: bool = False
    base_url: str = ""
    model: str = ""
    api_key: str = ""
    timeout: float = 120.0
    terminal_failure: str = ""


class LLMUnavailableError(ConnectionError):
    """The configured LLM service and its optional local CLI are unavailable."""


def is_llm_unavailable_error(exc: BaseException) -> bool:
    if isinstance(exc, LLMUnavailableError):
        return True
    if isinstance(exc, FileNotFoundError) and getattr(exc, "filename", "") == "ollama":
        return True
    text = str(exc).lower()
    return (
        "connection refused" in text
        or "failed to establish a new connection" in text
        or "no route to host" in text
        or "name or service not known" in text
        or "temporary failure in name resolution" in text
        or "ollama cli is not installed" in text
    )


def resolve_base_url(base_url: str) -> str:
    # Inside Docker, localhost points at the container, not the host. Rewrite to
    # host.docker.internal so a user-supplied localhost endpoint still works.
    base_url = normalize_openai_base_url(base_url)
    if os.environ.get("IN_DOCKER") != "1":
        return base_url
    return base_url.replace("localhost", "host.docker.internal").replace("127.0.0.1", "host.docker.internal")


def candidate_base_urls(base_url: str) -> list[str]:
    base = normalize_openai_base_url(base_url).strip().rstrip("/")
    if not base:
        return []

    candidates: list[str] = []
    for item in (
        resolve_base_url(base),
        base,
        base.replace("localhost", "127.0.0.1"),
        base.replace("127.0.0.1", "localhost"),
        base.replace("localhost", "host.docker.internal").replace("127.0.0.1", "host.docker.internal"),
    ):
        cleaned = item.strip().rstrip("/")
        if cleaned and cleaned not in candidates:
            candidates.append(cleaned)
    return candidates


def normalize_openai_base_url(base_url: str) -> str:
    base = base_url.strip().rstrip("/")
    parsed = urlparse(base)
    if parsed.port in {11434, 1234, 1337, 8080, 20128} and not parsed.path.rstrip("/").endswith("/v1"):
        return base + "/v1"
    return base


def _http_error_is_retryable(exc: HTTPError) -> bool:
    return exc.code in {408, 409, 425, 429} or 500 <= exc.code <= 599


def _message_character_count(messages: list[dict]) -> int:
    return sum(
        len(json.dumps(message, ensure_ascii=False, separators=(",", ":")))
        for message in messages
    )


def _freellmapi_fallback_config() -> AIConfig | None:
    if os.environ.get("FREELLMAPI_ENABLED", "").strip().casefold() not in {
        "1",
        "true",
        "yes",
        "on",
    }:
        return None
    base_url = os.environ.get("FREELLMAPI_BASE_URL", "").strip()
    api_key = os.environ.get("FREELLMAPI_API_KEY", "").strip()
    if not base_url or not api_key:
        return None
    try:
        timeout = max(
            10.0,
            float(os.environ.get("FREELLMAPI_TIMEOUT_SECONDS", "120")),
        )
    except ValueError:
        timeout = 120.0
    return AIConfig(
        enabled=True,
        base_url=base_url,
        model=os.environ.get("FREELLMAPI_MODEL", "auto:reliable").strip()
        or "auto:reliable",
        api_key=api_key,
        timeout=timeout,
    )


def _completion_request(
    config: AIConfig,
    messages: list[dict],
    *,
    json_mode: bool,
    temperature: float,
    freellmapi: bool = False,
) -> str:
    payload: dict[str, Any] = {
        "model": config.model,
        "messages": messages,
        "temperature": temperature,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    body = json.dumps(payload).encode("utf-8")

    last_error: Exception | None = None
    for base_url in candidate_base_urls(config.base_url):
        url = base_url + "/chat/completions"
        request = urllib.request.Request(url, data=body, method="POST")
        request.add_header("Content-Type", "application/json")
        request.add_header("Accept", "application/json")
        if config.api_key:
            request.add_header("Authorization", f"Bearer {config.api_key}")
        if "openrouter.ai" in base_url:
            request.add_header(
                "X-OpenRouter-Title",
                os.environ.get("OPENROUTER_APP_TITLE", "Fendy Clipper").strip()
                or "Fendy Clipper",
            )
            referer = os.environ.get("OPENROUTER_HTTP_REFERER", "").strip()
            if referer:
                request.add_header("HTTP-Referer", referer)
        if freellmapi:
            request.add_header(
                "X-FreeLLM-Cache",
                os.environ.get("FREELLMAPI_CACHE", "on").strip() or "on",
            )
            request.add_header(
                "X-FreeLLM-Compress",
                os.environ.get("FREELLMAPI_COMPRESSION", "lossless").strip()
                or "lossless",
            )
            request.add_header("X-FreeLLM-Task-Type", "chat")

        try:
            local_gpu = (urlparse(base_url).hostname in {'localhost','127.0.0.1','::1','host.docker.internal'}
                         and urlparse(base_url).port == 11434)
            with (generation_gpu(timeout=2400) if local_gpu else nullcontext()), urllib.request.urlopen(request, timeout=config.timeout) as response:
                raw = response.read().decode("utf-8")
            return _content_from_response(raw)
        except GenerationBusyError:
            raise
        except HTTPError as exc:
            if not _http_error_is_retryable(exc):
                raise
            last_error = exc
        except Exception as exc:
            last_error = exc
    if last_error is not None:
        raise last_error
    raise ValueError("LLM base_url is not set")


def chat_completion(
    config: AIConfig,
    messages: list[dict],
    *,
    json_mode: bool = True,
    temperature: float = 0.2,
) -> str:
    last_error: Exception | None = None
    try:
        return _completion_request(
            config,
            messages,
            json_mode=json_mode,
            temperature=temperature,
        )
    except GenerationBusyError:
        raise
    except HTTPError as exc:
        # Invalid credentials, unsupported models, and oversized/context errors
        # are deterministic. Retrying the same payload through another provider
        # can consume quota without any chance of success.
        if not _http_error_is_retryable(exc):
            raise
        last_error = exc
    except Exception as exc:
        last_error = exc

    if _is_ollama_base_url(config.base_url):
        if shutil.which("ollama"):
            try:
                with generation_gpu(timeout=2400):
                    return _ollama_cli_chat_completion(config,messages,json_mode=json_mode)
            except GenerationBusyError:
                raise
            except Exception as exc:
                last_error = exc

    freellmapi_config = _freellmapi_fallback_config()
    if freellmapi_config is not None:
        try:
            configured_max_chars = int(
                os.environ.get("FREELLMAPI_MAX_REQUEST_CHARS", "180000")
            )
        except ValueError:
            configured_max_chars = 180000
        max_chars = max(10000, configured_max_chars)
        if _message_character_count(messages) <= max_chars:
            return _completion_request(
                freellmapi_config,
                messages,
                json_mode=json_mode,
                temperature=temperature,
                freellmapi=True,
            )

    if _is_ollama_base_url(config.base_url):
        detail = f" ({last_error})" if last_error is not None else ""
        raise LLMUnavailableError(
            "Ollama API tidak terjangkau dan fallback LLM tidak tersedia; fallback lokal digunakan"
            + detail
        )
    if last_error is not None:
        raise last_error
    raise ValueError("LLM base_url is not set")


def _is_ollama_base_url(base_url: str) -> bool:
    return ":11434" in base_url


def _messages_to_prompt(messages: list[dict], *, json_mode: bool = True) -> str:
    parts: list[str] = []
    for message in messages:
        role = str(message.get("role") or "user").upper()
        content = str(message.get("content") or "").strip()
        if content:
            parts.append(f"{role}:\n{content}")
    parts.append(
        "ASSISTANT:\nReturn only the requested strict JSON."
        if json_mode
        else "ASSISTANT:\nFollow the requested output format exactly."
    )
    return "\n\n".join(parts)


def _ollama_cli_chat_completion(
    config: AIConfig,
    messages: list[dict],
    *,
    json_mode: bool = True,
) -> str:
    if not config.model:
        raise ValueError("Ollama model is not set")
    try:
        result = subprocess.run(
            ["ollama", "run", config.model],
            input=_messages_to_prompt(messages, json_mode=json_mode),
            capture_output=True,
            text=True,
            timeout=config.timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise LLMUnavailableError(
            "Ollama CLI tidak terpasang; fallback lokal digunakan"
        ) from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise ValueError(f"Ollama CLI failed: {detail or result.returncode}")
    return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", result.stdout).strip()


def _content_value(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, (dict, list)):
        if isinstance(value, list):
            text_parts = [
                str(item.get("text") or "")
                for item in value
                if isinstance(item, dict) and item.get("text")
            ]
            if text_parts:
                return "".join(text_parts)
        return json.dumps(value, ensure_ascii=False)
    return ""


def _payload_content(payload: dict) -> str:
    choices = payload.get("choices")
    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
        choice = choices[0]
        message = choice.get("message")
        if isinstance(message, dict):
            content = _content_value(message.get("content"))
            if content:
                return content
        delta = choice.get("delta")
        if isinstance(delta, dict):
            content = _content_value(delta.get("content"))
            if content:
                return content
        content = _content_value(choice.get("text"))
        if content:
            return content
    for key in ("response", "content", "text"):
        content = _content_value(payload.get(key))
        if content:
            return content
    return ""


def _content_from_response(raw: str) -> str:
    raw = raw.strip()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        payload = None
    if isinstance(payload, dict):
        content = _payload_content(payload)
        if content:
            return content

    # Some OpenAI-compatible servers always reply as text/event-stream. Join
    # every delta instead of keeping only the final (often empty) DONE chunk.
    streamed: list[str] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line.startswith("data:"):
            continue
        chunk = line[len("data:") :].strip()
        if not chunk or chunk == "[DONE]":
            continue
        try:
            event = json.loads(chunk)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            content = _payload_content(event)
            if content:
                streamed.append(content)
    if streamed:
        return "".join(streamed)
    raise ValueError("LLM response did not contain usable content")


def _sanitize_json_unicode(value: Any) -> Any:
    if isinstance(value, str):
        # JSON accepts lone UTF-16 surrogates, but UTF-8 files do not. This also
        # combines valid surrogate pairs without changing normal Unicode text.
        return value.encode("utf-16", errors="surrogatepass").decode("utf-16", errors="replace")
    if isinstance(value, list):
        return [_sanitize_json_unicode(item) for item in value]
    if isinstance(value, dict):
        return {
            _sanitize_json_unicode(key): _sanitize_json_unicode(item)
            for key, item in value.items()
        }
    return value


def _loads_lenient(text: str) -> dict:
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        # Models sometimes emit raw (unescaped) newlines/tabs inside string
        # values, which is invalid JSON. Escape control chars within strings.
        repaired: list[str] = []
        in_string = False
        escaped = False
        for char in text:
            if in_string:
                if escaped:
                    repaired.append(char)
                    escaped = False
                    continue
                if char == "\\":
                    repaired.append(char)
                    escaped = True
                    continue
                if char == '"':
                    in_string = False
                    repaired.append(char)
                    continue
                if char == "\n":
                    repaired.append("\\n")
                    continue
                if char == "\r":
                    repaired.append("\\r")
                    continue
                if char == "\t":
                    repaired.append("\\t")
                    continue
                repaired.append(char)
            else:
                if char == '"':
                    in_string = True
                repaired.append(char)
        parsed = json.loads("".join(repaired))
    return _sanitize_json_unicode(parsed)


def extract_json(raw: str) -> Any:
    raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    raw = re.sub(r"```[a-zA-Z]*\n?", "", raw).replace("```", "").strip()
    positions = [position for position in (raw.find('{'), raw.find('[')) if position >= 0]
    if not positions:
        return _loads_lenient(raw)
    start = min(positions)
    depth = 0
    in_string = False
    escaped = False
    for idx in range(start, len(raw)):
        char = raw[idx]
        if in_string:
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in '{[':
            depth += 1
        elif char in '}]':
            depth -= 1
            if depth == 0:
                return _loads_lenient(raw[start : idx + 1])
    return _loads_lenient(raw[start:])

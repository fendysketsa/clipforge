import json
import urllib.error

import pytest

import llm
from llm import (
    AIConfig,
    LLMUnavailableError,
    _content_from_response,
    chat_completion,
    extract_json,
    normalize_openai_base_url,
    resolve_base_url,
)


@pytest.fixture(autouse=True)
def isolated_gpu_queue(tmp_path,monkeypatch):
    import gpu_lease
    monkeypatch.setattr(gpu_lease,'LOCK_PATH',tmp_path/'gpu.lock')


def test_busy_local_gpu_never_starts_cli_or_remote_fallback(monkeypatch):
    from contextlib import contextmanager
    from gpu_lease import GenerationBusyError
    @contextmanager
    def busy(**kwargs):
        raise GenerationBusyError('render active')
        yield
    monkeypatch.setattr(llm,'generation_gpu',busy)
    monkeypatch.setattr(llm.shutil,'which',lambda name:'/usr/bin/ollama')
    monkeypatch.setattr(llm,'_freellmapi_fallback_config',lambda:pytest.fail('busy GPU is not a provider outage'))
    monkeypatch.setattr(llm,'_ollama_cli_chat_completion',lambda *a,**k:pytest.fail('competing CLI'))
    with pytest.raises(GenerationBusyError):
        chat_completion(AIConfig(enabled=True,base_url='http://localhost:11434/v1',model='local'),[])


def test_extract_json_plain():
    assert extract_json('{"a": 1}') == {"a": 1}


@pytest.mark.parametrize('payload', [
    {'reason': 'Kurung } tetap bagian kutipan, bukan akhir JSON.', 'clips': [{'id': 1}]},
    {'reason': 'Kutipan " lalu \\ dan { [ ] } tetap teks.'},
    [{'id': 0, 'reason': 'Awal [ dan akhir }'}],
])
def test_extract_json_balances_only_outside_strings(payload):
    assert extract_json('```json\n' + json.dumps(payload) + '\n``` trailing data') == payload


def test_extract_json_does_not_invent_truncated_dialogue():
    with pytest.raises(ValueError):
        extract_json('{"clips":[{"id":0,"reason":"cerita belum')


def test_extract_json_strips_think_tags():
    raw = '<think>reasoning {ignored}</think>\n{"clips": [{"id": 0}]}'
    assert extract_json(raw) == {"clips": [{"id": 0}]}


def test_extract_json_strips_code_fence():
    raw = '```json\n{"ok": true}\n```'
    assert extract_json(raw) == {"ok": True}


def test_extract_json_trailing_data():
    # Object followed by extra junk (e.g. SSE "data: [DONE]" leftovers).
    raw = '{"caption": "hi"}\nsome trailing text'
    assert extract_json(raw) == {"caption": "hi"}


def test_extract_json_repairs_literal_newline_in_string():
    # Models sometimes emit raw newlines inside string values (invalid JSON).
    raw = '{"caption": "line1\nline2", "tags": ["#a"]}'
    parsed = extract_json(raw)
    assert parsed["caption"] == "line1\nline2"
    assert parsed["tags"] == ["#a"]


def test_extract_json_repairs_tab_and_cr():
    raw = '{"v": "a\tb\rc"}'
    assert extract_json(raw) == {"v": "a\tb\rc"}


def test_extract_json_replaces_unpaired_surrogates():
    parsed = extract_json(r'{"caption": "aman\udaca", "tags": ["#baik\ud800"]}')

    assert parsed == {"caption": "aman\ufffd", "tags": ["#baik\ufffd"]}
    json.dumps(parsed, ensure_ascii=False).encode("utf-8")


def test_extract_json_preserves_valid_surrogate_pair():
    parsed = extract_json(r'{"caption": "halo \ud83d\ude00"}')

    assert parsed == {"caption": "halo 😀"}
    assert parsed["caption"].encode("utf-8") == b"halo \xf0\x9f\x98\x80"


def test_content_from_response_plain_json():
    body = json.dumps({"choices": [{"message": {"content": "hello"}}]})
    assert _content_from_response(body) == "hello"


def test_content_from_response_sse_stream():
    inner = json.dumps({"choices": [{"message": {"content": "streamed"}}]})
    body = f"data: {inner}\ndata: [DONE]\n\n"
    assert _content_from_response(body) == "streamed"


def test_content_from_response_joins_multiple_sse_deltas():
    first = json.dumps({"choices": [{"delta": {"content": "naskah "}}]})
    second = json.dumps({"choices": [{"delta": {"content": "baru"}}]})

    assert _content_from_response(f"data: {first}\ndata: {second}\ndata: [DONE]\n") == "naskah baru"


def test_content_from_response_serializes_object_content():
    body = json.dumps(
        {"choices": [{"message": {"content": {"naskah": "isi", "sudut": "baru"}}}]}
    )

    assert json.loads(_content_from_response(body)) == {"naskah": "isi", "sudut": "baru"}


def test_content_from_response_invalid_raises():
    with pytest.raises(ValueError, match="usable content"):
        _content_from_response("not json at all")


def test_resolve_base_url_no_docker(monkeypatch):
    monkeypatch.delenv("IN_DOCKER", raising=False)
    assert resolve_base_url("http://localhost:20128/v1") == "http://localhost:20128/v1"


def test_resolve_base_url_in_docker(monkeypatch):
    monkeypatch.setenv("IN_DOCKER", "1")
    assert resolve_base_url("http://localhost:20128/v1") == "http://host.docker.internal:20128/v1"
    assert resolve_base_url("http://127.0.0.1:20128/v1") == "http://host.docker.internal:20128/v1"


def test_normalize_openai_base_url_adds_v1_for_local_providers():
    assert normalize_openai_base_url("http://localhost:11434") == "http://localhost:11434/v1"
    assert normalize_openai_base_url("http://localhost:1234/v1") == "http://localhost:1234/v1"


def test_offline_ollama_without_cli_uses_unavailable_error(monkeypatch):
    monkeypatch.setattr(
        llm.urllib.request,
        "urlopen",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            urllib.error.URLError("[Errno 111] Connection refused")
        ),
    )
    monkeypatch.setattr(llm.shutil, "which", lambda name: None)
    monkeypatch.setattr(
        llm.subprocess,
        "run",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("Ollama CLI must not run when executable is missing")
        ),
    )

    with pytest.raises(LLMUnavailableError, match="fallback lokal digunakan"):
        chat_completion(
            AIConfig(
                enabled=True,
                base_url="http://127.0.0.1:11434/v1",
                model="demo",
            ),
            [{"role": "user", "content": "test"}],
        )


def test_reachable_ollama_model_error_is_not_reported_as_offline(monkeypatch):
    model_error = urllib.error.HTTPError(
        "http://127.0.0.1:11434/v1/chat/completions",
        402,
        "subscription required",
        {},
        None,
    )
    monkeypatch.setattr(
        llm.urllib.request,
        "urlopen",
        lambda *args, **kwargs: (_ for _ in ()).throw(model_error),
    )
    monkeypatch.setattr(llm.shutil, "which", lambda name: None)

    with pytest.raises(urllib.error.HTTPError) as raised:
        chat_completion(
            AIConfig(
                enabled=True,
                base_url="http://127.0.0.1:11434/v1",
                model="cloud-model",
            ),
            [{"role": "user", "content": "test"}],
        )

    assert raised.value.code == 402


def test_chat_completion_plain_mode_omits_json_response_format(monkeypatch):
    captured = {}

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return json.dumps(
                {"choices": [{"message": {"content": "naskah biasa"}}]}
            ).encode("utf-8")

    def fake_urlopen(request, timeout):
        captured.update(json.loads(request.data.decode("utf-8")))
        return Response()

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)

    result = chat_completion(
        AIConfig(base_url="http://local.test/v1", model="demo"),
        [{"role": "user", "content": "Tulis naskah"}],
        json_mode=False,
        temperature=0.35,
    )

    assert result == "naskah biasa"
    assert captured["temperature"] == 0.35
    assert "response_format" not in captured


def test_transient_primary_failure_can_use_opt_in_freellmapi(monkeypatch):
    requests = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return json.dumps(
                {"choices": [{"message": {"content": '{"ok": true}'}}]}
            ).encode("utf-8")

    def fake_urlopen(request, timeout):
        requests.append((request, timeout))
        if "primary.test" in request.full_url:
            raise urllib.error.URLError("temporary unavailable")
        return Response()

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setenv("FREELLMAPI_ENABLED", "true")
    monkeypatch.setenv("FREELLMAPI_BASE_URL", "http://gateway.test/v1")
    monkeypatch.setenv("FREELLMAPI_API_KEY", "test-unified-key")
    monkeypatch.setenv("FREELLMAPI_MODEL", "auto:reliable")

    result = chat_completion(
        AIConfig(base_url="http://primary.test/v1", model="primary-model"),
        [{"role": "user", "content": "test"}],
    )

    assert result == '{"ok": true}'
    assert len(requests) == 2
    fallback_request = requests[-1][0]
    fallback_payload = json.loads(fallback_request.data.decode("utf-8"))
    fallback_headers = {key.casefold(): value for key, value in fallback_request.headers.items()}
    assert fallback_payload["model"] == "auto:reliable"
    assert fallback_headers["x-freellm-cache"] == "on"
    assert fallback_headers["x-freellm-compress"] == "lossless"
    assert fallback_headers["x-freellm-task-type"] == "chat"


def test_deterministic_http_error_does_not_burn_fallback_quota(monkeypatch):
    calls = []
    payload_error = urllib.error.HTTPError(
        "http://primary.test/v1/chat/completions",
        413,
        "payload too large",
        {},
        None,
    )

    def fake_urlopen(request, timeout):
        calls.append(request.full_url)
        raise payload_error

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setenv("FREELLMAPI_ENABLED", "true")
    monkeypatch.setenv("FREELLMAPI_BASE_URL", "http://gateway.test/v1")
    monkeypatch.setenv("FREELLMAPI_API_KEY", "test-unified-key")

    with pytest.raises(urllib.error.HTTPError) as raised:
        chat_completion(
            AIConfig(base_url="http://primary.test/v1", model="primary-model"),
            [{"role": "user", "content": "test"}],
        )

    assert raised.value.code == 413
    assert calls == ["http://primary.test/v1/chat/completions"]


def test_oversized_prompt_is_not_resent_to_freellmapi(monkeypatch):
    calls = []

    def fake_urlopen(request, timeout):
        calls.append(request.full_url)
        raise urllib.error.URLError("temporary unavailable")

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setenv("FREELLMAPI_ENABLED", "true")
    monkeypatch.setenv("FREELLMAPI_BASE_URL", "http://gateway.test/v1")
    monkeypatch.setenv("FREELLMAPI_API_KEY", "test-unified-key")
    monkeypatch.setenv("FREELLMAPI_MAX_REQUEST_CHARS", "10000")

    with pytest.raises(urllib.error.URLError):
        chat_completion(
            AIConfig(base_url="http://primary.test/v1", model="primary-model"),
            [{"role": "user", "content": "x" * 12000}],
        )

    assert calls == ["http://primary.test/v1/chat/completions"]

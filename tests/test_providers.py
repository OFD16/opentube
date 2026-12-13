import json

import httpx
import pytest
from fastapi.testclient import TestClient

from apps.api import main
from packages import connect, providers


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENTUBE_VAULT", str(tmp_path / "vault"))
    monkeypatch.setattr(main, "folder", tmp_path)
    return TestClient(main.app, base_url="http://testserver/api/v1/")


@pytest.mark.parametrize(
    "engine,path,auth,answer",
    [
        (
            "openai",
            "chat/completions",
            "Authorization",
            {"choices": [{"message": {"content": "OK"}}]},
        ),
        ("ollama", "api/chat", "Authorization", {"message": {"content": "OK"}}),
        (
            "gemini",
            "models/demo:generateContent",
            "x-goog-api-key",
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [{"text": "hidden", "thought": True}, {"text": "OK"}]
                        }
                    }
                ]
            },
        ),
        (
            "anthropic",
            "messages",
            "x-api-key",
            {
                "content": [
                    {"type": "thinking", "thinking": "hidden"},
                    {"type": "text", "text": "OK"},
                ]
            },
        ),
        (
            "responses",
            "responses",
            "Authorization",
            {
                "output": [
                    {"type": "message", "content": [{"type": "output_text", "text": "OK"}]}
                ]
            },
        ),
        (
            "cohere",
            "chat",
            "Authorization",
            {"message": {"content": [{"type": "text", "text": "OK"}]}},
        ),
    ],
)
def test_protocols(client, monkeypatch, engine, path, auth, answer):
    base = "https://provider.example.org/v2"
    cfg = dict(
        kind="ai", engine=engine, endpoint=base, secret="test-only", model="demo", label="Work"
    )

    def respond(url, **kwargs):
        assert url == base + "/" + path
        assert kwargs["headers"][auth] == (
            "Bearer test-only" if auth == "Authorization" else "test-only"
        )
        body = kwargs["json"]
        assert "instruction" in json.dumps(body) and "photo" in json.dumps(body)
        assert "test-only" not in json.dumps(body)
        if engine == "anthropic":
            assert (
                kwargs["headers"]["anthropic-version"] == "2023-06-01"
                and body["max_tokens"] > 0
            )
        if engine == "responses":
            assert not body["store"]
        return httpx.Response(200, request=httpx.Request("POST", url), json=answer)

    def listing(url, **kwargs):
        assert kwargs["headers"][auth].endswith("test-only")
        assert url == {
            "cohere": "https://provider.example.org/v1/models?endpoint=chat",
            "ollama": base + "/api/tags",
            "gemini": base + "/models?pageSize=1000",
        }.get(engine, base + "/models")
        data = {"data": [{"id": "demo"}]}
        if engine == "gemini":
            data = {
                "models": [
                    {"name": "models/demo", "supportedGenerationMethods": ["generateContent"]},
                    {
                        "name": "models/embedding",
                        "supportedGenerationMethods": ["embedContent"],
                    },
                ]
            }
        if engine in ("cohere", "ollama"):
            data = {"models": [{"name": "demo"}]}
        return httpx.Response(200, request=httpx.Request("GET", url), json=data)

    monkeypatch.setattr(providers.httpx, "post", respond)
    monkeypatch.setattr(providers.httpx, "get", listing)
    assert client.post("providers/49/models", json=dict(cfg, model="")).json() == ["demo"]
    assert not client.get("providers").json()
    result = client.put("settings?slot=49", json=cfg)
    assert result.is_success and result.json()["hasSecret"] and "test-only" not in result.text
    assert connect.answer("hi", {}, 49, instruction="instruction", image="photo") == "OK"
    assert client.post("providers/49/models").json() == ["demo"]
    assert client.get("providers").json()[0]["provider"] == "Work"


def test_custom_key_scope(client, monkeypatch):
    cfg = dict(
        kind="ai",
        engine="openai",
        endpoint="https://provider.example.org/v1",
        secret="fixture",
        auth="api-key",
        model="demo",
    )
    client.put("settings", json=cfg).raise_for_status()
    assert providers.headers(connect.config("ai")) == {"api-key": "fixture"}
    observed = []

    def listing(cfg):
        observed.append(cfg["secret"])
        return []

    monkeypatch.setattr(providers, "models", listing)
    cfg["secret"] = ""
    for update in (
        {},
        {"engine": "responses"},
        {"auth": "bearer"},
        {"endpoint": "https://other.example.org/v1"},
    ):
        client.post("providers/0/models", json={**cfg, **update}).raise_for_status()
    assert observed == ["fixture", "", "", ""]
    assert client.put("settings", json=dict(cfg, auth="none")).json()["hasSecret"] is False
    for endpoint in (
        "http://example.org",
        "https://user:pass@example.org",
        "https://demo.example.org?key=x",
        "https://bad host",
    ):
        assert client.put("settings", json=dict(cfg, endpoint=endpoint)).status_code == 422
    assert client.post("providers/50/models", json=cfg).status_code == 422
    monkeypatch.setenv("OPENTUBE_DOCKER", "1")
    for preset in client.get("provider-catalog").json()["presets"]:
        if preset["endpoint"]:
            connect.Provider(
                engine=preset["engine"], endpoint=preset["endpoint"], model="demo"
            )

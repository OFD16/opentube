import secrets
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from apps.api import accounts, main


@pytest.fixture
def hosted(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("OPENTUBE_ACCOUNTS", "1")
    monkeypatch.setenv("OPENTUBE_SIGNUP", "invite")
    monkeypatch.setenv("OPENTUBE_VAULT", str(tmp_path / "vault"))
    monkeypatch.setenv("OPENTUBE_WORKER", "0")
    monkeypatch.setenv("OPENTUBE_AI_ENDPOINTS", "https://provider.example.org/v1")
    monkeypatch.setattr(main, "folder", tmp_path)
    with TestClient(main.app, base_url="https://testserver/api/v1/") as client:
        yield client


def create(client, email):
    creds = dict(
        email=email, password=secrets.token_urlsafe(20), invite=accounts.issue_invite()
    )
    response = client.post("auth/register", json=creds)
    assert response.is_success
    assert (
        "HttpOnly" in response.headers["set-cookie"]
        and "Secure" in response.headers["set-cookie"]
    )
    return creds


def test_account_boundaries(hosted, tmp_path):
    alice = hosted
    bob = TestClient(main.app, base_url="https://testserver/api/v1/")
    assert alice.get("channels").status_code == 401
    assert alice.get("auth/session").json()["mode"] == "invite"
    creds = create(alice, "alice@example.org")
    assert (
        bob.post("auth/register", json=dict(creds, email="bob@example.org")).status_code == 403
    )
    create(bob, "bob@example.org")
    alice.put("channels/demo/watch", json={"followed": True}).raise_for_status()
    assert bob.get("channels/demo/videos").status_code == 404
    assert bob.delete("channels/demo").status_code == 404
    token = alice.post("automations/preview", json={"name": "Only Alice"}).json()["token"]
    assert bob.post("automations/confirm/" + token).status_code == 409
    alice.post("automations/confirm/" + token).raise_for_status()
    assert bob.get("automations").json()["rules"] == []
    cfg = dict(
        kind="ai",
        endpoint="https://provider.example.org/v1",
        engine="openai",
        secret="fixture",
        model="test",
    )
    assert alice.put("settings", json=cfg).is_success
    assert bob.get("settings/ai").json()["hasSecret"] is False
    assert (
        bob.put("settings", json=dict(cfg, endpoint="http://localhost:1234")).status_code
        == 403
    )

    def counts(client):
        return len(client.get("channels").json())

    with ThreadPoolExecutor(4) as pool:
        assert list(pool.map(counts, [alice, bob] * 4)) == [1, 0] * 4
    for who, expected in [(alice, 1), (bob, 0)]:
        path = tmp_path / f"copy{expected}.db"
        path.write_bytes(who.post("storage/backup").content)
        db = sqlite3.connect(path)
        assert db.execute("SELECT count(*) FROM channels").fetchone()[0] == expected
        db.close()
    cookie = alice.cookies.get(accounts.cookie)
    alice.delete("auth/session").raise_for_status()
    alice.cookies.set(accounts.cookie, cookie)
    assert alice.get("channels").status_code == 401
    alice.cookies.clear()
    assert (
        alice.post(
            "auth/login", json=dict(creds, password=secrets.token_urlsafe())
        ).status_code
        == 401
    )
    assert alice.post("auth/login", json=creds).is_success
    assert counts(alice) == 1
    assert not (tmp_path / "opentube.db").exists()
    assert creds["password"].encode() not in (tmp_path / "accounts.db").read_bytes()
    assert bob.get("channels").json() == []


def test_closed_signup(hosted):
    assert (
        hosted.post(
            "auth/register", json={"email": "bad@example.org", "password": "a" * 18}
        ).status_code
        == 403
    )
    assert (
        hosted.post(
            "auth/register", json={"email": "bad@example.org", "password": "too short"}
        ).status_code
        == 422
    )
    assert (
        hosted.post(
            "auth/login", json={}, headers={"origin": "https://elsewhere.example.org"}
        ).status_code
        == 403
    )
    assert hosted.get("health").status_code == 401


def test_local_default(monkeypatch):
    monkeypatch.delenv("OPENTUBE_ACCOUNTS", raising=False)
    client = TestClient(main.app)
    assert client.get("/api/v1/auth/session").json() == {"mode": "community"}
    assert (
        client.post(
            "/api/v1/auth/register", json={"email": "a@example.org", "password": "n" * 15}
        ).status_code
        == 404
    )


def test_chat_workspace_boundaries(hosted, monkeypatch):
    import json

    from packages import connect

    alice = hosted
    bob = TestClient(main.app, base_url="https://testserver/api/v1/")
    create(alice, "a@example.org")
    create(bob, "b@example.org")
    alice.put("channels/demo/watch", json={"followed": True}).raise_for_status()

    def respond(text, ctx, *args, **kwargs):
        if not ctx["results"]:
            return '{"tool":"search_channels","arguments":{}}'
        return str(len(ctx["results"][0]["result"]))

    monkeypatch.setattr(connect, "answer", respond)
    body = dict(lang="tr", text="test")
    result = alice.post(
        "conversations/upload",
        data={"message": json.dumps(body)},
        files={"file": ("input.txt", b"Hello")},
    ).json()
    assert result["reply"] == "1"
    path = "conversations/" + result["thread"]
    assert bob.get("conversations").json() == []
    assert bob.get(path).status_code == 404
    assert bob.get(path + "/files/1").status_code == 404
    assert bob.post("conversations", json=body).json()["reply"] == "0"
    assert (
        bob.post("conversations", json=dict(body, thread=result["thread"])).status_code == 404
    )
    assert alice.get(path + "/files/1").content == b"Hello"


def test_public_origin_behind_http_proxy(hosted, monkeypatch):
    monkeypatch.setattr(main, "public_host", "testserver")
    path = "http://testserver/api/v1/auth/register"
    for invalid in [
        "http://testserver",
        "https://testserver.evil.example",
        "https://testserver:9999",
        "null",
    ]:
        res = hosted.post(
            path, json={}, headers={"Origin": invalid, "X-Forwarded-Host": "evil.example"}
        )
        assert res.status_code == 403 and res.json() == {"detail": "origin"}
    assert (
        hosted.post(
            path,
            json={},
            headers=[("origin", "https://testserver"), ("origin", "https://evil.example")],
        ).status_code
        == 403
    )
    data = dict(
        email="proxy@example.org",
        password=secrets.token_urlsafe(20),
        invite=accounts.issue_invite(),
    )
    res = hosted.post(path, json=data, headers={"Origin": "https://testserver"})
    assert res.is_success and "Secure" in res.headers["set-cookie"]
    assert hosted.get("auth/session").json()["user"]["email"] == data["email"]


def test_manager_invites(hosted):
    create(hosted, "owner@example.org")
    assert hosted.post("auth/invites").status_code == 403
    accounts.manage_invites("owner@example.org", True)
    assert hosted.get("auth/session").json()["user"]["canInvite"]
    code = hosted.post("auth/invites").json()["code"]
    active = hosted.get("auth/invites").json()
    assert len(active) == 1 and code not in str(active)
    assert hosted.delete("auth/invites/" + active[0]["id"]).is_success
    creds = dict(email="guest@example.org", password=secrets.token_urlsafe(20), invite=code)
    assert hosted.post("auth/register", json=creds).status_code == 403
    creds["invite"] = hosted.post("auth/invites").json()["code"]
    assert hosted.post("auth/register", json=creds).is_success
    assert not hosted.get("auth/session").json()["user"]["canInvite"]
    assert hosted.get("auth/invites").status_code == 403
    assert hosted.post("auth/invites").status_code == 403
    assert (
        hosted.post("auth/register", json={**creds, "email": "other@example.org"}).status_code
        == 403
    )

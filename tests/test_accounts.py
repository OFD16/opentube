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
    assert hosted.get("auth/invites?summary=true").json()["remaining"] == 3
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
    assert hosted.get("auth/session").json()["user"]["canInvite"]
    assert hosted.get("auth/invites").json() == []
    assert hosted.get("auth/invites?summary=true").json()["remaining"] == 3
    assert hosted.post("auth/invites").is_success
    assert (
        hosted.post("auth/register", json={**creds, "email": "other@example.org"}).status_code
        == 403
    )


def test_public_smtp_and_optional_restriction(hosted, monkeypatch):
    from packages import connect

    create(hosted, "mail@example.org")
    monkeypatch.delenv("OPENTUBE_SMTP_HOST", raising=False)
    body = dict(
        kind="smtp",
        host="smtp.resend.com",
        port=587,
        security="STARTTLS",
        username="resend",
        sender="info@example.org",
        recipient="",
        secret="test-only",
    )
    bad = hosted.put("settings", json=body)
    assert bad.status_code == 422 and bad.json() == {"detail": "smtpRecipient"}
    body["recipient"] = "recipient@example.org"
    ips = ["1.1.1.1"]

    def resolve(host, port, type):
        return [(connect.socket.AF_INET, type, 6, "", (v, port)) for v in ips]

    monkeypatch.setattr(connect.socket, "getaddrinfo", resolve)
    result = hosted.put("settings", json=body)
    assert result.is_success and "test-only" not in result.text
    assert hosted.put("settings", json=dict(body, host="mail.example.org")).is_success
    assert hosted.put("settings", json=dict(body, port=465)).json()["detail"] == "smtpPort"
    monkeypatch.setenv("OPENTUBE_SMTP_HOST", "smtp.resend.com, smtp.example.org")
    assert hosted.put("settings", json=dict(body, host="mail.example.org")).status_code == 403
    assert hosted.put("settings", json=body).is_success
    ips.append("127.0.0.1")
    assert hosted.put("settings", json=body).json() == {"detail": "smtpPublic"}
    assert hosted.post("settings/smtp/test").json() == {"detail": "smtpPublic"}
    ips[:] = ["::1"]
    assert hosted.put("settings", json=body).status_code == 403


def test_pinned_smtp_tls(monkeypatch):
    from unittest.mock import Mock

    from packages import connect

    monkeypatch.delenv("OPENTUBE_SMTP_HOST", raising=False)
    raw, ctx = Mock(), Mock()

    def resolve(host, port, type):
        return [(connect.socket.AF_INET, type, 6, "", ("1.1.1.1", port))]

    smtp = connect.HostedSMTPSSL(context=ctx, local_hostname="localhost")
    smtp._host = "mail.example.org"
    monkeypatch.setattr(connect.socket, "getaddrinfo", resolve)
    monkeypatch.setattr(connect.socket, "socket", lambda *args: raw)
    assert smtp._get_socket(smtp._host, 465, 12) == ctx.wrap_socket.return_value
    raw.connect.assert_called_once_with(("1.1.1.1", 465))
    ctx.wrap_socket.assert_called_once_with(raw, server_hostname="mail.example.org")


def test_member_invitation_limits(hosted):
    create(hosted, "member@example.org")

    def issue(_):
        return hosted.post("auth/invites")

    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(issue, range(6)))
    assert sorted(r.status_code for r in results) == [200] * 3 + [409] * 3
    codes = [r.json() for r in results if r.is_success]
    other = TestClient(main.app, base_url="https://testserver/api/v1/")
    create(other, "other@example.org")
    assert other.get("auth/invites").json() == []
    assert other.delete("auth/invites/" + codes[0]["id"]).status_code == 404
    assert other.put("auth/invites/policy", json={"quota": 10}).status_code == 403
    guest = TestClient(main.app, base_url="https://testserver/api/v1/")
    creds = dict(
        email="guest@example.org", password=secrets.token_urlsafe(20), invite=codes[0]["code"]
    )
    assert guest.post("auth/register", json=creds).is_success
    assert guest.get("auth/invites?summary=true").json()["remaining"] == 3
    state = hosted.get("auth/invites?summary=true").json()
    assert state["remaining"] == 0 and state["joined"] == 1 and len(state["active"]) == 2
    assert "guest@example.org" not in str(state)
    assert hosted.post("auth/invites").status_code == 409
    with accounts.registry() as db:
        db.execute(
            "UPDATE invites SET expires=0 WHERE token=?", (accounts.digest(codes[1]["code"]),)
        )
    assert hosted.get("auth/invites?summary=true").json()["remaining"] == 1
    assert hosted.post("auth/invites").is_success
    accounts.manage_invites("other@example.org", True)
    for _ in range(5):
        assert other.post("auth/invites").is_success
    admin = other.get("auth/invites?summary=true").json()
    assert admin["remaining"] is None and admin["recent"][0]["issuer"] == "member@example.org"
    assert other.put("auth/invites/policy", json={"quota": 4}).is_success
    assert hosted.get("auth/invites?summary=true").json()["remaining"] == 1
    assert len(hosted.get("auth/invites").json()) == 2
    assert other.put("auth/invites/policy", json={"quota": 3}).is_success
    assert hosted.post("auth/invites").status_code == 409


@pytest.mark.parametrize("legacy", [True, False])
def test_copy_active_invitation(hosted, legacy):
    create(hosted, "owner@example.org")
    issued = hosted.post("auth/invites").json()
    if legacy:
        with accounts.registry() as db:
            db.execute("DELETE FROM invite_links")
    path = "auth/invites/" + issued["id"] + "/copy"
    other = TestClient(main.app, base_url="https://testserver/api/v1/")
    create(other, "other@example.org")
    accounts.manage_invites("other@example.org", True)
    assert other.post(path).status_code == 404
    copied = hosted.post(path).json()
    assert (copied == issued) is not legacy
    assert hosted.post(path).json() == copied
    assert hosted.get("auth/invites?summary=true").json()["remaining"] == 2
    guest = TestClient(main.app, base_url="https://testserver/api/v1/")
    creds = dict(
        email="guest@example.org", password=secrets.token_urlsafe(20), invite=copied["code"]
    )
    guest.post("auth/register", json=creds).raise_for_status()
    assert hosted.post(path).status_code == 404
    assert (
        guest.post(
            "auth/register", json=dict(creds, invite=issued["code"], email="again@example.org")
        ).status_code
        == 403
    )
    with accounts.registry() as db:
        assert not db.execute("SELECT * FROM invite_links").fetchall()


def test_automatic_ai_connections(hosted, monkeypatch):
    import httpx

    from packages import providers

    create(hosted, "models@example.org")
    monkeypatch.delenv("OPENTUBE_AI_ENDPOINTS")
    ips = ["1.1.1.1"]

    def resolve(host, port, **kwargs):
        return [(2, 1, 6, "", (ip, port)) for ip in ips]

    monkeypatch.setattr(providers.socket, "getaddrinfo", resolve)
    calls = []

    def send(self, request, **kwargs):
        calls.append(request)
        assert request.url.host == "1.1.1.1"
        assert request.headers["host"] == "custom.example.org"
        assert request.extensions["sni_hostname"] == "custom.example.org"
        return httpx.Response(
            200,
            json={"data": [{"id": "demo"}], "choices": [{"message": {"content": "OK"}}]},
            request=request,
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", send)
    cfg = dict(
        kind="ai", endpoint="https://custom.example.org/v1", engine="openai", model="demo"
    )
    hosted.put("settings", json=cfg).raise_for_status()
    path = "providers/0/models"
    assert hosted.post(path, json=cfg).json() == ["demo"]
    hosted.post("settings/ai/test").raise_for_status()
    assert [r.method for r in calls] == ["GET", "POST"]
    for endpoint in ("http://localhost:11434", "https://custom.example.org:8443"):
        assert hosted.put("settings", json=dict(cfg, endpoint=endpoint)).status_code == 403
    ips.append("10.0.0.1")
    assert hosted.put("settings", json=cfg).status_code == 403
    assert hosted.post(path).status_code == 403
    assert hosted.post("settings/ai/test").status_code == 403
    ips.pop()
    monkeypatch.setenv("OPENTUBE_AI_ENDPOINTS", "https://other.example.org/v1")
    assert hosted.post(path).status_code == 403
    assert hosted.put("settings", json=cfg).status_code == 403
    assert len(calls) == 2


def test_password_recovery(hosted, monkeypatch):
    from packages import connect, tenancy

    monkeypatch.setattr(main, "public_host", "opentube.com.tr")
    monkeypatch.delenv("OPENTUBE_RESEND_API_KEY", raising=False)
    create(hosted, "owner@example.org")
    with accounts.registry() as db:
        owner = db.execute("SELECT id FROM accounts").fetchone()[0]
    monkeypatch.setenv("OPENTUBE_RESET_SMTP_OWNER", owner)
    with tenancy.workspace(owner):
        connect.store(
            connect.SMTP(
                host="smtp.resend.com",
                port=587,
                security="STARTTLS",
                username="resend",
                secret=secrets.token_urlsafe(),
                sender="info@opentube.com.tr",
                recipient="reports@example.org",
            )
        )
    creds = create(hosted, "guest@example.org")
    sent = []
    monkeypatch.setattr(
        connect, "deliver", lambda cfg, subject, lines, link: sent.append((cfg, link))
    )
    anon = TestClient(main.app, base_url="https://testserver/api/v1/")

    def forgot(email):
        return anon.post("auth/password/forgot", json={"email": email})

    assert (
        forgot("unknown@example.org").json() == forgot(creds["email"]).json() == {"ok": True}
    )
    assert len(sent) == 1
    cfg, url = sent[0]
    assert cfg["recipient"] == creds["email"] and cfg["sender"] == "info@opentube.com.tr"
    assert url.startswith("https://opentube.com.tr/app/#reset=")
    token = url.split("=")[1]
    data = dict(token=token, password=secrets.token_urlsafe(24))
    with accounts.registry() as db:
        assert db.execute("SELECT token FROM resets").fetchone()[0] == accounts.digest(token)
    assert anon.post("auth/password/reset", json=data).is_success
    assert hosted.get("channels").status_code == 401
    assert anon.post("auth/password/reset", json=data).status_code == 400
    assert anon.post("auth/login", json=creds).status_code == 401
    assert anon.post("auth/login", json=dict(creds, password=data["password"])).is_success
    forgot(creds["email"])
    with accounts.registry() as db:
        db.execute("UPDATE resets SET expires=0")
    data["token"] = sent[-1][1].split("=")[1]
    assert anon.post("auth/password/reset", json=data).status_code == 400
    assert forgot(creds["email"]).is_success
    assert forgot(creds["email"]).status_code == 429


def test_recovery_routing(hosted, monkeypatch):
    from packages import connect, tenancy

    monkeypatch.delenv("OPENTUBE_RESEND_API_KEY", raising=False)
    monkeypatch.delenv("OPENTUBE_RESET_SMTP_OWNER", raising=False)
    monkeypatch.setattr(
        connect,
        "config",
        lambda name: dict(
            host="smtp.example.org",
            sender=tenancy.current.get(),
            recipient="other@example.org",
        ),
    )
    cfg = accounts.recovery_sender("self.example.org", "self", "user@example.org")
    assert cfg["sender"] == "self" and cfg["recipient"] == "user@example.org"
    with pytest.raises(ValueError):
        accounts.recovery_sender("opentube.com.tr", "self", "user@example.org")
    monkeypatch.setenv("OPENTUBE_RESEND_API_KEY", secrets.token_urlsafe())
    assert (
        accounts.recovery_sender("opentube.com.tr", "self", "user@example.org")["host"]
        == "smtp.resend.com"
    )


def test_creator_registration_and_isolation(hosted, monkeypatch):
    from packages import collectors

    def collect(url, limit, lang):
        assert limit == 12 and lang == "tr"
        return (
            "channel",
            "Coffee",
            "@coffee",
            100,
            [("abcdefghij0", "Espresso", None, None, "video", 240)],
        )

    monkeypatch.setattr(collectors, "collect", collect)
    monkeypatch.setattr(
        collectors,
        "search",
        lambda query, lang: [
            dict(id="abcdefghij1", channel_id="other", channel="Other", title=query, views=500)
        ],
    )
    goal = {"keywords": "espresso, kahve", "examples": "@coffee", "lang": "tr"}
    hosted.post(
        "auth/register",
        json=dict(
            email="a@example.org",
            password=secrets.token_urlsafe(24),
            goal=goal,
            invite=accounts.issue_invite(),
        ),
    ).raise_for_status()
    plan = hosted.get("creator").json()
    assert plan["goal"] == goal and not plan["pending"]
    assert [g["name"] for g in plan["result"]["groups"]] == ["Coffee", "Other"]
    assert hosted.get("channels").json() == []
    bob = TestClient(main.app, base_url="https://testserver/api/v1/")
    create(bob, "b@example.org")
    assert bob.get("creator").json() is None
    assert bob.put("creator", json={"examples": "http://example.com"}).status_code == 422
    assert bob.put("creator", json=goal).is_success
    assert bob.put("creator", json=goal).status_code == 429
    assert hosted.delete("creator").is_success and hosted.get("creator").json() is None
    assert bob.get("creator").json()["goal"] == goal


def test_system_mail_selection_and_invitations(hosted, monkeypatch):
    from packages import connect, tenancy

    monkeypatch.delenv("OPENTUBE_RESET_SMTP_OWNER", raising=False)
    monkeypatch.delenv("OPENTUBE_RESEND_API_KEY", raising=False)
    monkeypatch.setattr(main, "public_host", "opentube.com.tr")
    admin = "operator@example.org"
    create(hosted, admin)
    accounts.manage_invites(admin, True)
    member = TestClient(main.app, base_url="https://testserver/api/v1/")
    create(member, "member@example.org")
    path = "auth/system-mail"
    enable = {"enabled": True}
    assert member.get(path).json() == {"available": False}
    assert member.put(path, json=enable).status_code == 403
    assert hosted.put(path, json=enable).status_code == 409
    with accounts.registry() as db:
        owner = db.execute("SELECT id FROM accounts WHERE email=?", (admin,)).fetchone()[0]
    with tenancy.workspace(owner):
        profile = connect.SMTP(
            host="smtp.example.org",
            port=587,
            security="STARTTLS",
            username="resend",
            secret=secrets.token_urlsafe(),
            sender="info@opentube.com.tr",
            recipient="reports@example.org",
        )
        connect.store(profile)
        assert hosted.put(path, json=enable).status_code == 422
        profile.host = "smtp.resend.com"
        connect.store(profile)
    assert hosted.put(path, json=enable).json()["selected"]
    assert hosted.get(path).json()["selected"]
    assert hosted.delete("settings/smtp").status_code == 409
    assert member.get(path).json() == {"available": True}
    sent = []
    monkeypatch.setattr(
        connect,
        "deliver",
        lambda cfg, subject, lines, link: sent.append((cfg["recipient"], cfg["sender"], link)),
    )
    member.post(
        "auth/password/forgot", json={"email": "member@example.org"}
    ).raise_for_status()
    assert sent[0][:2] == ("member@example.org", "info@opentube.com.tr")
    invite = member.post("auth/invites").json()
    delivery = "auth/invites/" + invite["id"] + "/email"
    target = {"email": "guest@example.org"}
    assert hosted.post(delivery, json=target).status_code == 404
    assert member.post(delivery, json=target).is_success
    assert sent[-1] == (
        "guest@example.org",
        "info@opentube.com.tr",
        "https://opentube.com.tr/app/#invite=" + invite["code"],
    )
    assert member.get("auth/invites").json()[0]["emailed"]
    assert member.post(delivery, json=target).status_code == 409
    assert len(sent) == 2
    assert member.get("auth/invites?summary=true").json()["remaining"] == 2
    accounts.manage_invites("member@example.org", True)
    assert member.put(path, json=enable).status_code == 409
    assert hosted.put(path, json={"enabled": False}).json()["available"] is False
    assert hosted.put(path, json=enable).is_success
    accounts.manage_invites(admin, False)
    assert hosted.get(path).json() == {"available": False}
    monkeypatch.setenv("OPENTUBE_RESET_SMTP_OWNER", owner)
    assert member.get(path).json()["locked"]
    assert member.put(path, json=enable).status_code == 409

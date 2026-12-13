import asyncio
import base64
import hashlib
import secrets
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from apps.api import accounts, main, remote_mcp

HOST = "opentube.example.org"
ORIGIN = "https://" + HOST


@pytest.fixture
def remote(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("OPENTUBE_ACCOUNTS", "1")
    monkeypatch.setenv("OPENTUBE_SIGNUP", "invite")
    monkeypatch.setattr(main, "public_host", HOST)
    monkeypatch.setattr(main, "folder", tmp_path)
    app = FastAPI()
    app.state.api = main
    app.middleware("http")(main.prevent_cross_origin)
    app.include_router(accounts.router)
    remote_mcp.install(app, HOST)

    def user(email):
        c = TestClient(app, base_url=ORIGIN)
        c.post(
            "/api/v1/auth/register",
            json=dict(
                email=email, password=secrets.token_urlsafe(20), invite=accounts.issue_invite()
            ),
        ).raise_for_status()
        return c

    return user("first@example.org"), user("second@example.org")


@pytest.mark.parametrize(
    "redirect",
    [
        "https://oauth-redirect.googleusercontent.com/r/user_bound_custom-mcp-example",
        "https://claude.ai/api/mcp/auth_callback",
        "https://chatgpt.com/connector/oauth/example",
        "http://localhost:1455/callback",
    ],
)
def test_connection(remote, redirect):
    owner, other = remote
    c = TestClient(owner.app, base_url=ORIGIN)
    assert owner.get("/mcp").status_code == 401
    assert "resource_metadata" in c.post("/mcp").headers["www-authenticate"]
    for path in ("", "/mcp"):
        assert (
            c.get("/.well-known/oauth-protected-resource" + path).json()["resource"]
            == ORIGIN + "/mcp"
        )
    meta = c.get("/.well-known/oauth-authorization-server").json()
    result = c.post(
        meta["registration_endpoint"],
        json=dict(
            client_name="Test",
            redirect_uris=[redirect],
            grant_types=["authorization_code", "refresh_token"],
            response_types=["code"],
            token_endpoint_auth_method="none"
            if redirect.startswith("http:")
            else "client_secret_post",
        ),
    )
    result.raise_for_status()
    reg = result.json()
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    params = dict(
        client_id=reg["client_id"],
        response_type="code",
        redirect_uri=redirect,
        code_challenge=challenge,
        code_challenge_method="S256",
        state="test",
        resource=ORIGIN + "/mcp",
    )
    response = c.get(meta["authorization_endpoint"], params=params, follow_redirects=False)
    assert "#mcp=" in response.headers.get("location", ""), response.text
    consent = "/api/v1/mcp/consent/" + response.headers["location"].split("#mcp=")[1]
    assert c.get(consent).status_code == 401
    assert owner.get(consent).json()["name"] == "Test"
    decision = dict(allow=True, account="first@example.org")
    headers = {"Origin": ORIGIN}
    assert other.post(consent, json=decision, headers=headers).status_code == 403
    assert owner.post(consent, json=decision).status_code == 403
    url = owner.post(consent, json=decision, headers=headers).json()["redirect"]
    assert url.startswith(redirect + "?")
    query = parse_qs(urlsplit(url).query)
    assert query["state"] == ["test"]
    creds = {"client_id": reg["client_id"]}
    if reg.get("client_secret"):
        creds["client_secret"] = reg["client_secret"]
    form = dict(
        **creds,
        grant_type="authorization_code",
        code=query["code"][0],
        redirect_uri=redirect,
        code_verifier=verifier,
    )
    token = meta["token_endpoint"]
    assert c.post(token, data=dict(form, code_verifier="bad" * 16)).status_code == 400
    data = c.post(token, data=form).json()
    assert "access_token" in data, data
    assert c.post(token, data=form).status_code == 400

    def rpc(method, params):
        return c.post(
            "/mcp",
            json=dict(jsonrpc="2.0", id=1, method=method, params=params),
            headers={
                "Authorization": "Bearer " + data["access_token"],
                "Accept": "application/json, text/event-stream",
            },
        )

    init = rpc(
        "initialize",
        dict(
            protocolVersion="2025-06-18",
            capabilities={},
            clientInfo=dict(name="test", version="1"),
        ),
    )
    assert "result" in init.json(), init.text
    tools = rpc("tools/list", {}).json()["result"]["tools"]
    assert len(tools) == 23
    assert all(t["annotations"]["readOnlyHint"] for t in tools)
    assert not any(t["name"] == "track_channel" for t in tools)
    from packages import tenancy

    with accounts.registry() as db:
        owner_id = db.execute(
            "SELECT id FROM accounts WHERE email='first@example.org'"
        ).fetchone()[0]
    with tenancy.workspace(owner_id):
        main.watch("demo", main.Follow(followed=True))
    call = rpc("tools/call", dict(name="search_channels", arguments={}))
    assert "Atlas Films" in call.text, call.text
    refresh = dict(**creds, grant_type="refresh_token", refresh_token=data["refresh_token"])
    fresh = c.post(token, data=refresh).json()
    assert "access_token" in fresh, fresh
    assert rpc("tools/list", {}).status_code == 401
    assert c.post(token, data=refresh).status_code == 400
    data = fresh

    async def check_sdk():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=owner.app),
            headers={"Authorization": "Bearer " + fresh["access_token"]},
        ) as client:
            async with streamable_http_client(ORIGIN + "/mcp", http_client=client) as (
                read,
                write,
                _,
            ):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    assert len((await session.list_tools()).tools) == 23
                    result = await session.call_tool("search_channels", {})
                    assert not result.isError and "Atlas Films" in str(result.content)

    asyncio.run(asyncio.wait_for(check_sdk(), timeout=10))
    path = "/api/v1/mcp/grants"
    grant = owner.get(path).json()["clients"][0]
    assert not other.get(path).json()["clients"]
    assert other.delete(path + "/" + grant["id"]).status_code == 404
    assert owner.delete(path + "/" + grant["id"]).is_success
    assert rpc("tools/list", {}).status_code == 401
    assert (
        c.post(token, data=dict(refresh, refresh_token=data["refresh_token"])).status_code
        == 400
    )

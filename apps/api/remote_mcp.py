"""Account-scoped Streamable HTTP MCP with interactive OAuth authorization."""

import base64
import binascii
import re
import secrets
import time
from contextlib import contextmanager
from functools import lru_cache
from urllib.parse import parse_qsl, unquote_plus, urlencode, urlsplit

from fastapi import HTTPException, Request
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    RefreshToken,
    RegistrationError,
    TokenError,
    construct_redirect_uri,
)
from mcp.server.auth.routes import create_auth_routes, create_protected_resource_routes
from mcp.server.auth.settings import ClientRegistrationOptions, RevocationOptions
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import RequestBodyLimitMiddleware, TransportSecuritySettings
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import AnyHttpUrl, BaseModel
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from apps.api.accounts import digest, registry
from packages import tenancy

SCOPE = "opentube.read"
WRITE = "opentube.write"
SCOPES = [SCOPE, WRITE]
TTL = 3600
MONTH = 30 * 86400


def now():
    return int(time.time())


@contextmanager
def store():
    with registry() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS mcp_clients(
          id TEXT PRIMARY KEY,metadata TEXT NOT NULL,created INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS mcp_requests(
          id TEXT PRIMARY KEY,client TEXT REFERENCES mcp_clients ON DELETE CASCADE,
          params TEXT,expires INTEGER,owner TEXT REFERENCES accounts ON DELETE CASCADE,code TEXT UNIQUE);
        CREATE TABLE IF NOT EXISTS mcp_grants(
          id TEXT PRIMARY KEY,client TEXT REFERENCES mcp_clients ON DELETE CASCADE,
          owner TEXT REFERENCES accounts ON DELETE CASCADE,callback TEXT,resource TEXT,
          access TEXT UNIQUE,refresh TEXT UNIQUE,expires INTEGER,until INTEGER,created INTEGER,seen INTEGER);
        CREATE TABLE IF NOT EXISTS mcp_edit(
          grant_id TEXT PRIMARY KEY REFERENCES mcp_grants(id) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS mcp_edit_period(
          grant_id TEXT PRIMARY KEY REFERENCES mcp_edit(grant_id) ON DELETE CASCADE,
          approval_id TEXT NOT NULL UNIQUE);
        CREATE INDEX IF NOT EXISTS mcp_grants_owner ON mcp_grants(owner);
        """)
        yield db


def valid_callback(uri):
    url = urlsplit(str(uri))
    if url.username is not None or url.fragment or not url.hostname:
        return False
    return url.scheme == "https" or (
        url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1", "::1"}
    )


class Provider:
    def __init__(self, origin):
        self.origin = origin
        self.resource = origin + "/mcp"

    async def get_client(self, client_id):
        with store() as db:
            row = db.execute(
                "SELECT metadata FROM mcp_clients WHERE id=?", (client_id,)
            ).fetchone()
            return OAuthClientInformationFull.model_validate_json(row[0]) if row else None

    async def register_client(self, client_info):
        callbacks = client_info.redirect_uris
        if (
            not callbacks
            or len(callbacks) > 16
            or not all(valid_callback(x) for x in callbacks)
        ):
            raise RegistrationError("invalid_redirect_uri")
        data = client_info.model_dump_json()
        if len(data) > 16384 or client_info.token_endpoint_auth_method not in (
            "none",
            "client_secret_post",
            "client_secret_basic",
        ):
            raise RegistrationError("invalid_client_metadata")
        with store() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM mcp_grants WHERE until<=?", (now(),))
            db.execute("DELETE FROM mcp_requests WHERE expires<=?", (now(),))
            db.execute(
                "DELETE FROM mcp_clients WHERE created<? AND id NOT IN (SELECT client FROM mcp_grants)",
                (now() - MONTH,),
            )
            if (
                db.execute(
                    "SELECT count(*) FROM mcp_clients WHERE created>?", (now() - 3600,)
                ).fetchone()[0]
                >= 300
            ):
                raise RegistrationError(
                    "invalid_client_metadata", "Registration limit reached"
                )
            db.execute(
                "INSERT INTO mcp_clients VALUES(?,?,?)", (client_info.client_id, data, now())
            )

    async def authorize(self, client, params):
        if params.resource not in (None, self.resource) or not re.fullmatch(
            r"[A-Za-z0-9_-]{43}", params.code_challenge
        ):
            raise AuthorizeError("invalid_request")
        if params.scopes is None:
            params.scopes = (client.scope or SCOPE).split()
        if SCOPE not in params.scopes:
            raise AuthorizeError("invalid_scope")
        key = secrets.token_urlsafe(32)
        with store() as db:
            db.execute("DELETE FROM mcp_requests WHERE expires<=?", (now(),))
            if db.execute("SELECT count(*) FROM mcp_requests").fetchone()[0] >= 1000:
                raise AuthorizeError("temporarily_unavailable")
            db.execute(
                "INSERT INTO mcp_requests VALUES(?,?,?,?,NULL,NULL)",
                (digest(key), client.client_id, params.model_dump_json(), now() + 600),
            )
        return self.origin + "/app/#mcp=" + key

    async def load_authorization_code(self, client, authorization_code):
        with store() as db:
            row = db.execute(
                "SELECT * FROM mcp_requests WHERE code=? AND client=? AND expires>?",
                (digest(authorization_code), client.client_id, now()),
            ).fetchone()
        if row:
            params = AuthorizationParams.model_validate_json(row["params"])
            return AuthorizationCode(
                code=authorization_code,
                client_id=row["client"],
                subject=row["owner"],
                expires_at=row["expires"],
                scopes=params.scopes or [SCOPE],
                resource=self.resource,
                code_challenge=params.code_challenge,
                redirect_uri=params.redirect_uri,
                redirect_uri_provided_explicitly=params.redirect_uri_provided_explicitly,
            )

    async def exchange_authorization_code(self, client, authorization_code):
        with store() as db:
            row = db.execute(
                "DELETE FROM mcp_requests WHERE code=? AND client=? AND expires>? RETURNING owner",
                (digest(authorization_code.code), client.client_id, now()),
            ).fetchone()
            if not row:
                raise TokenError("invalid_grant")
            key = secrets.token_hex(16)
            db.execute(
                "INSERT INTO mcp_grants(id,client,owner,callback,resource,created) VALUES(?,?,?,?,?,?)",
                (
                    key,
                    client.client_id,
                    row[0],
                    str(authorization_code.redirect_uri),
                    self.resource,
                    now(),
                ),
            )
            return self.rotate(db, key, authorization_code.scopes)

    def rotate(self, db, key, scopes):
        if WRITE in scopes:
            db.execute("INSERT OR IGNORE INTO mcp_edit VALUES(?)", (key,))
        else:
            db.execute("DELETE FROM mcp_edit WHERE grant_id=?", (key,))
        access, refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
        db.execute(
            "UPDATE mcp_grants SET access=?,refresh=?,expires=?,until=? WHERE id=?",
            (digest(access), digest(refresh), now() + TTL, now() + MONTH, key),
        )
        return OAuthToken(
            access_token=access, refresh_token=refresh, expires_in=TTL, scope=" ".join(scopes)
        )

    async def load_refresh_token(self, client, refresh_token):
        with store() as db:
            row = db.execute(
                "SELECT *, grant_id IS NOT NULL AS editable FROM mcp_grants LEFT JOIN mcp_edit ON id=grant_id WHERE refresh=? AND client=? AND resource=? AND until>?",
                (digest(refresh_token), client.client_id, self.resource, now()),
            ).fetchone()
        if row:
            return RefreshToken(
                token=refresh_token,
                client_id=row["client"],
                subject=row["owner"],
                scopes=SCOPES if row["editable"] else [SCOPE],
                expires_at=row["until"],
                resource=self.resource,
            )

    async def exchange_refresh_token(self, client, refresh_token, scopes):
        with store() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT id FROM mcp_grants WHERE refresh=? AND client=? AND resource=? AND until>?",
                (digest(refresh_token.token), client.client_id, self.resource, now()),
            ).fetchone()
            if not row:
                raise TokenError("invalid_grant")
            if SCOPE not in scopes or (
                WRITE in scopes
                and not db.execute(
                    "SELECT 1 FROM mcp_edit WHERE grant_id=?", (row[0],)
                ).fetchone()
            ):
                raise TokenError("invalid_scope")
            return self.rotate(db, row[0], scopes)

    async def load_access_token(self, token):
        with store() as db:
            row = db.execute(
                """SELECT g.*, e.grant_id IS NOT NULL AS editable,
                          coalesce(p.approval_id,g.id) AS approval_id
                   FROM mcp_grants g LEFT JOIN mcp_edit e ON g.id=e.grant_id
                   LEFT JOIN mcp_edit_period p ON p.grant_id=e.grant_id
                   WHERE g.access=? AND g.resource=? AND g.expires>?""",
                (digest(token), self.resource, now()),
            ).fetchone()
        if row:
            return AccessToken(
                claims={"approval_id": row["approval_id"]},
                token=token,
                client_id=row["client"],
                subject=row["owner"],
                scopes=SCOPES if row["editable"] else [SCOPE],
                expires_at=row["expires"],
                resource=self.resource,
            )

    async def revoke_token(self, token):
        with store() as db:
            key = digest(token.token)
            db.execute(
                "DELETE FROM mcp_grants WHERE client=? AND (access=? OR refresh=?)",
                (token.client_id, key, key),
            )


class Decision(BaseModel):
    allow: bool
    write: bool = False
    account: str


def pending(db, key):
    row = db.execute(
        """SELECT r.*,c.metadata FROM mcp_requests r JOIN mcp_clients c ON r.client=c.id
        WHERE r.id=? AND r.expires>? AND r.code IS NULL""",
        (digest(key), now()),
    ).fetchone()
    if not row:
        raise HTTPException(404, "expired")
    return row, AuthorizationParams.model_validate_json(row["params"])


def describe(metadata, callback):
    client = OAuthClientInformationFull.model_validate_json(metadata)
    return {
        "name": (client.client_name or "MCP")[:100],
        "origin": str(callback).split("/", 3)[2],
    }


@lru_cache(maxsize=2)
def server_for(write: bool):
    from apps.mcp_server import build

    return build(write, allow_delete=write, allow_delivery=write)._mcp_server


class Remote:
    def __init__(self, provider, host):
        self.provider = provider
        self.security = TransportSecuritySettings(
            allowed_hosts=[host, host + ":443"], allowed_origins=[provider.origin]
        )

    async def __call__(self, scope, receive, send):
        request = Request(scope)
        kind, _, value = request.headers.get("authorization", "").partition(" ")
        token = (
            await self.provider.load_access_token(value)
            if kind.lower() == "bearer" and value
            else None
        )
        if not token:
            metadata = self.provider.origin + "/.well-known/oauth-protected-resource/mcp"
            response = JSONResponse(
                {"error": "unauthorized"},
                401,
                headers={
                    "WWW-Authenticate": f'Bearer resource_metadata="{metadata}", scope="{SCOPE} {WRITE}"',
                    "Cache-Control": "no-store",
                },
            )
            return await response(scope, receive, send)
        if request.method != "POST":
            return await Response(status_code=405, headers={"Allow": "POST"})(
                scope, receive, send
            )
        with store() as db:
            db.execute("UPDATE mcp_grants SET seen=? WHERE access=?", (now(), digest(value)))
        from apps.api.mcp_panel import editor_context

        with tenancy.workspace(token.subject), editor_context(token.claims["approval_id"]):
            manager = StreamableHTTPSessionManager(
                server_for(WRITE in token.scopes),
                stateless=True,
                json_response=True,
                security_settings=self.security,
                max_request_body_size=56 * 1024 * 1024 if WRITE in token.scopes else 262144,
            )
            async with manager.run():
                await manager.handle_request(scope, receive, send)


class TokenForm:
    """Support clients that send client_id only in HTTP Basic credentials."""

    def __init__(self, endpoint, resource):
        self.endpoint = endpoint
        self.resource = resource

    async def __call__(self, scope, receive, send):
        request = Request(scope, receive)
        if request.method != "POST":
            return await self.endpoint(scope, receive, send)
        if (
            request.headers.get("content-type", "").split(";")[0].strip()
            != "application/x-www-form-urlencoded"
        ):
            return await JSONResponse({"error": "invalid_request"}, 400)(scope, receive, send)
        try:
            pairs = parse_qsl(
                (await request.body()).decode(), keep_blank_values=True, max_num_fields=32
            )
            form = dict(pairs)
            if len(form) != len(pairs):
                raise ValueError
            auth = request.headers.get("authorization", "")
            if auth.startswith("Basic ") and "client_id" not in form:
                credentials = base64.b64decode(auth[6:], validate=True).decode()
                form["client_id"] = unquote_plus(credentials.split(":", 1)[0])
        except (ValueError, binascii.Error):
            return await JSONResponse({"error": "invalid_request"}, 400)(scope, receive, send)
        if form.get("resource", self.resource) != self.resource:
            return await JSONResponse({"error": "invalid_target"}, 400)(scope, receive, send)
        body = urlencode(form).encode()
        headers = [(k, v) for k, v in scope["headers"] if k != b"content-length"]
        headers.append((b"content-length", str(len(body)).encode()))

        async def replay():
            return {"type": "http.request", "body": body, "more_body": False}

        return await self.endpoint(dict(scope, headers=headers), replay, send)


def install(app, host):
    provider = Provider("https://" + host)
    issuer = AnyHttpUrl(provider.origin)
    routes = create_auth_routes(
        provider,
        issuer,
        client_registration_options=ClientRegistrationOptions(
            enabled=True, valid_scopes=SCOPES, default_scopes=SCOPES
        ),
        revocation_options=RevocationOptions(enabled=True),
    )
    for route in routes:
        if route.path in ("/token", "/revoke"):
            route.app = RequestBodyLimitMiddleware(
                TokenForm(route.app, provider.resource), max_body_size=32768
            )
    app.router.routes.extend(routes)
    resources = create_protected_resource_routes(
        AnyHttpUrl(provider.resource), [issuer], SCOPES, "OpenTube"
    )
    app.router.routes.extend(resources)
    app.router.routes.append(
        Route(
            "/.well-known/oauth-protected-resource",
            resources[0].endpoint,
            methods=["GET", "OPTIONS"],
        )
    )
    app.router.routes.append(Route("/mcp", Remote(provider, host)))

    @app.get("/api/v1/mcp/consent/{key}")
    def info(key: str):
        with store() as db:
            row, params = pending(db, key)
            return dict(
                describe(row["metadata"], params.redirect_uri),
                canWrite=WRITE in (params.scopes or []),
            )

    @app.post("/api/v1/mcp/consent/{key}")
    def consent(key: str, decision: Decision, request: Request):
        if request.headers.get("origin") != provider.origin:
            raise HTTPException(403, "origin")
        with store() as db:
            db.execute("BEGIN IMMEDIATE")
            row, params = pending(db, key)
            owner = tenancy.current.get()
            if not db.execute(
                "SELECT 1 FROM accounts WHERE id=? AND email=?", (owner, decision.account)
            ).fetchone():
                raise HTTPException(403, "account")
            if decision.allow:
                if decision.write and WRITE not in (params.scopes or []):
                    raise HTTPException(403, "invalid_scope")
                params.scopes = SCOPES if decision.write else [SCOPE]
                code = secrets.token_urlsafe(32)
                db.execute(
                    "UPDATE mcp_requests SET code=?,owner=?,expires=?,params=? WHERE id=?",
                    (digest(code), owner, now() + 90, params.model_dump_json(), row["id"]),
                )
                output = {"code": code}
            else:
                db.execute("DELETE FROM mcp_requests WHERE id=?", (row["id"],))
                output = {"error": "access_denied"}
            return {
                "redirect": construct_redirect_uri(
                    str(params.redirect_uri), state=params.state, **output
                )
            }

    @app.get("/api/v1/mcp/grants")
    def connections():
        return grants(provider.resource)

    @app.put("/api/v1/mcp/grants/{key}/write")
    def allow_editing(key: str, request: Request, decision: Decision):
        # A new owner consent, never an OAuth client or MCP tool operation.
        if (
            request.headers.get("origin") != provider.origin
            or not decision.allow
            or not decision.write
        ):
            raise HTTPException(403, "consent")
        with store() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                """SELECT g.id FROM mcp_grants g JOIN accounts a ON a.id=g.owner
                   WHERE g.id=? AND g.owner=? AND a.email=? AND g.resource=? AND g.until>?""",
                (key, tenancy.current.get(), decision.account, provider.resource, now()),
            ).fetchone()
            if not row:
                raise HTTPException(404, "missing")
            if db.execute("INSERT OR IGNORE INTO mcp_edit VALUES(?)", (key,)).rowcount:
                # Old proposals must stay invalid if the owner restores edit access.
                db.execute(
                    "INSERT INTO mcp_edit_period VALUES(?,?)", (key, secrets.token_hex(16))
                )
        return {"ok": True}

    app.add_api_route("/api/v1/mcp/grants/{key}/write", downgrade, methods=["DELETE"])
    app.add_api_route("/api/v1/mcp/grants/{key}", revoke, methods=["DELETE"])


def grants(resource):
    with store() as db:
        rows = db.execute(
            """SELECT g.id,g.created,g.seen,g.callback,c.metadata,grant_id IS NOT NULL AS editable FROM mcp_grants g LEFT JOIN mcp_edit ON grant_id=g.id
          JOIN mcp_clients c ON g.client=c.id WHERE g.owner=? AND g.resource=? AND g.until>? ORDER BY g.created DESC""",
            (tenancy.current.get(), resource, now()),
        )
        return {
            "url": resource,
            "clients": [
                dict(
                    id=r["id"],
                    write=bool(r["editable"]),
                    created=r["created"],
                    seen=r["seen"],
                    **describe(r["metadata"], r["callback"]),
                )
                for r in rows
            ],
        }


def downgrade(key: str):
    with store() as db:
        if not db.execute(
            "DELETE FROM mcp_edit WHERE grant_id=? AND grant_id IN (SELECT id FROM mcp_grants WHERE owner=?)",
            (key, tenancy.current.get()),
        ).rowcount:
            raise HTTPException(404, "missing")
        return {"ok": True}


def revoke(key: str):
    with store() as db:
        if not db.execute(
            "DELETE FROM mcp_grants WHERE owner=? AND id=?", (tenancy.current.get(), key)
        ).rowcount:
            raise HTTPException(404, "missing")
        return {"ok": True}

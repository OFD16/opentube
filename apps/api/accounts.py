"""Optional account control plane. Local Community installs do not require an account."""

import hashlib
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field, SecretStr

from packages import tenancy

router = APIRouter(prefix="/api/v1/auth")
cookie = "opentube_session"
hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)
ttl = 12 * 3600


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


@contextmanager
def registry():
    root = Path(os.getenv("DATA_DIR", "data"))
    root.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(root / "accounts.db", timeout=10)
    db.row_factory = sqlite3.Row
    try:
        db.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS accounts(id TEXT PRIMARY KEY,email TEXT UNIQUE NOT NULL,hash TEXT NOT NULL,created INTEGER);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,owner TEXT REFERENCES accounts ON DELETE CASCADE,expires INTEGER);
        CREATE INDEX IF NOT EXISTS session_expiry ON sessions(expires);
        CREATE TABLE IF NOT EXISTS invites(token TEXT PRIMARY KEY,expires INTEGER);
        CREATE TABLE IF NOT EXISTS invite_managers(owner TEXT PRIMARY KEY REFERENCES accounts ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS attempts(bucket TEXT PRIMARY KEY,count INTEGER,expires INTEGER);
        """)
        with db:
            yield db
    finally:
        db.close()


def issue_invite():
    code = secrets.token_urlsafe(32)
    with registry() as db:
        db.execute("INSERT INTO invites VALUES(?,?)", (digest(code), int(time.time()) + 86400))
    return code


def signup_mode():
    return "open" if os.getenv("OPENTUBE_SIGNUP") == "open" else "invite"


def ids():
    if not tenancy.hosted():
        return [None]
    with registry() as db:
        return [row[0] for row in db.execute("SELECT id FROM accounts")]


def identity(request):
    token = request.cookies.get(cookie)
    if not token:
        return None
    with registry() as db:
        row = db.execute(
            """SELECT a.id,a.email FROM sessions s JOIN accounts a ON a.id=s.owner
        WHERE s.token=? AND s.expires>?""",
            (digest(token), int(time.time())),
        ).fetchone()
        return dict(row) if row else None


class Credentials(BaseModel):
    email: EmailStr
    password: SecretStr = Field(min_length=12, max_length=256)
    invite: str = Field(default="", max_length=128)


def limit(request, email):
    now = int(time.time())
    with registry() as db:
        db.execute("DELETE FROM attempts WHERE expires<=?", (now,))
        db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
        db.execute("DELETE FROM invites WHERE expires<=?", (now,))
        for field, cap in [
            (email, 10),
            (request.client.host if request.client else "local", 60),
        ]:
            hits = db.execute(
                "INSERT INTO attempts VALUES(?,1,?) ON CONFLICT(bucket) DO UPDATE SET count=count+1 RETURNING count",
                (digest(field), now + 300),
            ).fetchone()[0]
            if hits > cap:
                raise HTTPException(429, "rateLimit")


def can_invite(owner):
    with registry() as db:
        return bool(
            db.execute("SELECT 1 FROM invite_managers WHERE owner=?", (owner,)).fetchone()
        )


def manage_invites(email, grant):
    with registry() as db:
        row = db.execute(
            "SELECT id FROM accounts WHERE email=?", (email.strip().casefold(),)
        ).fetchone()
        if not row:
            raise ValueError("Account not found")
        db.execute(
            "INSERT OR IGNORE INTO invite_managers VALUES(?)"
            if grant
            else "DELETE FROM invite_managers WHERE owner=?",
            (row[0],),
        )


def require_manager(request):
    require_host()
    user = identity(request)
    if not user or not can_invite(user["id"]) or signup_mode() != "invite":
        raise HTTPException(403, "forbidden")


@router.get("/invites")
def active_invites(request: Request):
    require_manager(request)
    with registry() as db:
        return [
            {"id": r["token"][:16], "expires": r["expires"]}
            for r in db.execute(
                "SELECT token,expires FROM invites WHERE expires>? ORDER BY expires DESC",
                (int(time.time()),),
            )
        ]


@router.post("/invites")
def new_invite(request: Request):
    require_manager(request)
    code = issue_invite()
    return {"code": code, "id": digest(code)[:16]}


@router.delete("/invites/{ref}")
def revoke_invite(ref: str, request: Request):
    require_manager(request)
    with registry() as db:
        if (
            len(ref) != 16
            or not db.execute(
                "DELETE FROM invites WHERE substr(token,1,16)=?", (ref,)
            ).rowcount
        ):
            raise HTTPException(404, "missing")
    return {"ok": True}


@router.get("/session")
def session(request: Request):
    if not tenancy.hosted():
        return {"mode": "community"}
    user = identity(request)
    if user:
        user["canInvite"] = signup_mode() == "invite" and can_invite(user["id"])
    return {"mode": signup_mode(), "user": user}


def require_host():
    if not tenancy.hosted():
        raise HTTPException(404, "disabled")


@router.post("/{action}")
def account(action: str, body: Credentials, request: Request, response: Response):
    require_host()
    if action not in ("login", "register"):
        raise HTTPException(404, "missing")
    email = str(body.email).casefold()
    limit(request, email)
    now = int(time.time())
    password = body.password.get_secret_value()
    with registry() as db:
        if action == "register":
            encoded = hasher.hash(password)
            if (
                signup_mode() == "invite"
                and not db.execute(
                    "DELETE FROM invites WHERE token=? AND expires>?",
                    (digest(body.invite), now),
                ).rowcount
            ):
                raise HTTPException(403, "invalidInvite")
            key = uuid4().hex
            if not db.execute(
                "INSERT OR IGNORE INTO accounts VALUES(?,?,?,?)", (key, email, encoded, now)
            ).rowcount:
                raise HTTPException(409, "registrationFailed")
        else:
            row = db.execute("SELECT id,hash FROM accounts WHERE email=?", (email,)).fetchone()
            if not row:
                hasher.hash(password)
                raise HTTPException(401, "badLogin")
            try:
                hasher.verify(row["hash"], password)
            except VerifyMismatchError:
                raise HTTPException(401, "badLogin") from None
            key = row["id"]
        token = secrets.token_urlsafe(32)
        db.execute(
            "DELETE FROM sessions WHERE token=?", (digest(request.cookies.get(cookie, "")),)
        )
        db.execute("INSERT INTO sessions VALUES(?,?,?)", (digest(token), key, now + ttl))
        db.execute("DELETE FROM attempts WHERE bucket=?", (digest(email),))
    response.set_cookie(
        cookie,
        token,
        max_age=ttl,
        httponly=True,
        samesite="strict",
        secure=os.getenv("OPENTUBE_SECURE_COOKIE", "1") != "0",
        path="/api",
    )
    return {"id": key, "email": email}


@router.delete("/session")
def logout(request: Request, response: Response, all_devices: bool = False):
    require_host()
    token = digest(request.cookies.get(cookie, ""))
    with registry() as db:
        if all_devices:
            db.execute(
                "DELETE FROM sessions WHERE owner=(SELECT owner FROM sessions WHERE token=?)",
                (token,),
            )
        else:
            db.execute("DELETE FROM sessions WHERE token=?", (token,))
    response.delete_cookie(cookie, path="/api")
    return {"ok": True}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["invite", "grant-invites", "revoke-invites"])
    parser.add_argument("email", nargs="?")
    args = parser.parse_args()
    if not tenancy.hosted():
        raise SystemExit("Account mode is disabled")
    if args.action == "invite":
        print(issue_invite())
    else:
        if not args.email:
            parser.error("Specify the email of an existing account")
        try:
            manage_invites(args.email, args.action == "grant-invites")
        except ValueError as exc:
            parser.error(str(exc))
        print("Invite permissions updated")

"""Optional account control plane. Local Community installs do not require an account."""

import hashlib
import logging
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.fernet import InvalidToken
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field, SecretStr

from apps.api import creator
from packages import connect, tenancy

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
        CREATE TABLE IF NOT EXISTS resets(token TEXT PRIMARY KEY,owner TEXT REFERENCES accounts ON DELETE CASCADE,expires INTEGER);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,owner TEXT REFERENCES accounts ON DELETE CASCADE,expires INTEGER);
        CREATE INDEX IF NOT EXISTS session_expiry ON sessions(expires);
        CREATE TABLE IF NOT EXISTS invites(token TEXT PRIMARY KEY,expires INTEGER);
        CREATE TABLE IF NOT EXISTS invite_managers(owner TEXT PRIMARY KEY REFERENCES accounts ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS system_mail(
            id INTEGER PRIMARY KEY CHECK(id=1),
            owner TEXT NOT NULL REFERENCES invite_managers(owner) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS invite_delivery(
            token TEXT PRIMARY KEY REFERENCES invites(token) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS invite_owners(
            token TEXT PRIMARY KEY REFERENCES invites(token) ON DELETE CASCADE,
            owner TEXT NOT NULL REFERENCES accounts(id));
        CREATE TABLE IF NOT EXISTS invite_links(
            token TEXT PRIMARY KEY REFERENCES invites(token) ON DELETE CASCADE,
            lookup TEXT NOT NULL UNIQUE, sealed BLOB NOT NULL);
        CREATE INDEX IF NOT EXISTS invite_owner_idx ON invite_owners(owner);
        CREATE TABLE IF NOT EXISTS invite_joins(
            guest TEXT PRIMARY KEY REFERENCES accounts(id),
            owner TEXT NOT NULL REFERENCES accounts(id), joined INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS invite_joins_idx ON invite_joins(owner,joined);
        CREATE TABLE IF NOT EXISTS invite_policy(id INTEGER PRIMARY KEY CHECK(id=1),quota INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS attempts(bucket TEXT PRIMARY KEY,count INTEGER,expires INTEGER);
        """)
        with db:
            yield db
    finally:
        db.close()


def store_link(db, token, code):
    sealed = connect.cipher().encrypt(code.encode())
    db.execute(
        "INSERT OR REPLACE INTO invite_links VALUES(?,?,?)", (token, digest(code), sealed)
    )


def issue_invite(owner=None):
    code = secrets.token_urlsafe(32)
    with registry() as db:
        # Serialize reservations across HTTP workers and concurrent signups.
        db.execute("BEGIN IMMEDIATE")
        now = int(time.time())
        if owner and not manager(db, owner) and remaining(db, owner, now) == 0:
            raise HTTPException(409, "inviteLimit")
        db.execute("INSERT INTO invites VALUES(?,?)", (digest(code), now + 86400))
        if owner:
            db.execute("INSERT INTO invite_owners VALUES(?,?)", (digest(code), owner))
            store_link(db, digest(code), code)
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
    goal: creator.Goal | None = None
    email: EmailStr
    password: SecretStr = Field(min_length=12, max_length=256)
    invite: str = Field(default="", max_length=128)


def limit(request, email, purpose=""):
    now = int(time.time())
    with registry() as db:
        db.execute("DELETE FROM attempts WHERE expires<=?", (now,))
        db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
        db.execute("DELETE FROM invites WHERE expires<=?", (now,))
        for field, cap in [
            (email, 3 if purpose == "forgot" else 10),
            (request.client.host if request.client else "local", 60),
        ]:
            hits = db.execute(
                "INSERT INTO attempts VALUES(?,1,?) ON CONFLICT(bucket) DO UPDATE SET count=count+1 RETURNING count",
                (
                    digest(purpose + "|" + field) if purpose else digest(field),
                    now + 900 if purpose else now + 300,
                ),
            ).fetchone()[0]
            if hits > cap:
                raise HTTPException(429, "rateLimit")


def manager(db, owner):
    return bool(db.execute("SELECT 1 FROM invite_managers WHERE owner=?", (owner,)).fetchone())


def quota(db):
    row = db.execute("SELECT quota FROM invite_policy WHERE id=1").fetchone()
    return row[0] if row else 3


def remaining(db, owner, now):
    used = db.execute(
        """SELECT
        (SELECT count(*) FROM invite_joins WHERE owner=?) +
        (SELECT count(*) FROM invites JOIN invite_owners USING(token) WHERE owner=? AND expires>?)""",
        (owner, owner, now),
    ).fetchone()[0]
    return max(0, quota(db) - used)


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


def invite_owner():
    require_host()
    owner = tenancy.current.get()
    if not owner or signup_mode() != "invite":
        raise HTTPException(403, "forbidden")
    return owner


@router.get("/invites")
def active_invites(summary: bool = False):
    owner = invite_owner()
    with registry() as db:
        db.execute("BEGIN")
        now = int(time.time())
        admin = manager(db, owner)
        active = [
            {
                "id": r["token"][:16],
                "expires": r["expires"],
                "issuer": r["email"] if admin else None,
                "mine": r["owner"] == owner,
                "emailed": bool(r["emailed"]),
            }
            for r in db.execute(
                """
                SELECT i.token,i.expires,a.email,o.owner,d.token AS emailed FROM invites i
                LEFT JOIN invite_delivery d ON d.token=i.token
                LEFT JOIN invite_owners o ON o.token=i.token
                LEFT JOIN accounts a ON a.id=o.owner
                WHERE i.expires>? AND (? OR o.owner=?) ORDER BY i.expires DESC
            """,
                (now, admin, owner),
            )
        ]
        if not summary:
            return active
        joined = db.execute(
            "SELECT count(*) FROM invite_joins WHERE ? OR owner=?", (admin, owner)
        ).fetchone()[0]
        recent = [
            {
                "joined": row["joined"],
                "issuer": row["issuer"] if admin else None,
                "guest": row["email"] if admin else row["email"][0] + "***",
            }
            for row in db.execute(
                """SELECT j.joined,a.email,src.email AS issuer FROM invite_joins j
                JOIN accounts a ON j.guest=a.id JOIN accounts src ON j.owner=src.id
                WHERE ? OR j.owner=? ORDER BY j.joined DESC LIMIT 50""",
                (admin, owner),
            )
        ]
        return {
            "active": active,
            "manager": admin,
            "quota": quota(db),
            "remaining": None if admin else remaining(db, owner, now),
            "joined": joined,
            "recent": recent,
        }


class InvitePolicy(BaseModel):
    quota: int = Field(ge=0, le=10000, strict=True)


@router.put("/invites/policy")
def set_quota(body: InvitePolicy):
    owner = invite_owner()
    with registry() as db:
        db.execute("BEGIN IMMEDIATE")
        if not manager(db, owner):
            raise HTTPException(403, "forbidden")
        db.execute("INSERT OR REPLACE INTO invite_policy VALUES(1,?)", (body.quota,))
    return {"ok": True}


@router.post("/invites")
def new_invite():
    code = issue_invite(invite_owner())
    return {"code": code, "id": digest(code)[:16]}


@router.post("/invites/{ref}/copy")
def copy_invite(ref: str):
    owner = invite_owner()
    with registry() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            """SELECT i.token,l.sealed,l.lookup FROM invites i JOIN invite_owners o USING(token)
            LEFT JOIN invite_links l USING(token)
            WHERE substr(i.token,1,16)=? AND o.owner=? AND i.expires>?""",
            (ref, owner, int(time.time())),
        ).fetchone()
        if not row:
            raise HTTPException(404, "missing")
        code = None
        if row["sealed"]:
            try:
                value = connect.cipher().decrypt(row["sealed"]).decode()
                if secrets.compare_digest(digest(value), row["lookup"]):
                    code = value
            except InvalidToken:
                pass
        if not code:
            # Legacy invitations only kept a digest. Both URLs redeem the same reservation.
            code = secrets.token_urlsafe(32)
            store_link(db, row["token"], code)
        return {"code": code, "id": ref}


@router.delete("/invites/{ref}")
def revoke_invite(ref: str):
    owner = invite_owner()
    with registry() as db:
        db.execute("BEGIN IMMEDIATE")
        if (
            len(ref) != 16
            or not db.execute(
                """DELETE FROM invites WHERE substr(token,1,16)=?
             AND (? OR token IN (SELECT token FROM invite_owners WHERE owner=?))""",
                (ref, manager(db, owner), owner),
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
        user["canInvite"] = signup_mode() == "invite"
    return {"mode": signup_mode(), "user": user}


def require_host():
    if not tenancy.hosted():
        raise HTTPException(404, "disabled")


class Forgot(BaseModel):
    email: EmailStr
    en: bool = False


class Reset(BaseModel):
    token: str = Field(pattern=r"^[a-zA-Z0-9_-]{43}$")
    password: SecretStr = Field(min_length=12, max_length=256)


def mail_base(host):
    return (
        "https://" + host
        if host
        else "http://localhost:" + str(int(os.getenv("OPENTUBE_ACCOUNTS_PORT", "3002")))
    )


def pinned_sender():
    return bool(
        os.getenv("OPENTUBE_RESEND_API_KEY")
        or os.getenv("OPENTUBE_RESET_SMTP_OWNER", "").strip()
    )


def selected_sender(db):
    row = db.execute("SELECT owner FROM system_mail WHERE id=1").fetchone()
    return row[0] if row else None


def official_host(host):
    return host in {"opentube.com.tr", "www.opentube.com.tr"}


@contextmanager
def smtp_change():
    if not tenancy.hosted():
        yield
        return
    with registry() as db:
        db.execute("BEGIN IMMEDIATE")
        if selected_sender(db) == tenancy.current.get() and not pinned_sender():
            raise HTTPException(409, "mailActive")
        yield


class MailChoice(BaseModel):
    enabled: bool


@router.get("/system-mail")
def mail_status():
    require_host()
    owner = tenancy.current.get()
    with registry() as db:
        shared = selected_sender(db)
        pinned = pinned_sender()
        status = {"available": bool(pinned or shared)}
        if manager(db, owner):
            status.update(
                selected=shared == owner and not pinned,
                locked=pinned or bool(shared and shared != owner),
            )
        return status


@router.put("/system-mail")
def choose_sender(body: MailChoice, request: Request):
    require_host()
    owner = tenancy.current.get()
    with registry() as db:
        db.execute("BEGIN IMMEDIATE")
        if not manager(db, owner):
            raise HTTPException(403, "forbidden")
        if pinned_sender() or selected_sender(db) not in (None, owner):
            raise HTTPException(409, "mailLocked")
        if body.enabled:
            profile = connect.config("smtp")
            if (
                official_host(request.app.state.api.public_host)
                and profile["host"].lower() != "smtp.resend.com"
            ):
                raise HTTPException(422, "mailResend")
            if profile.get("username") and not profile.get("secret"):
                raise HTTPException(422, "smtpAuth")
            db.execute("INSERT OR REPLACE INTO system_mail VALUES(1,?)", (owner,))
        else:
            db.execute("DELETE FROM system_mail WHERE owner=?", (owner,))
    return mail_status()


class InviteMail(BaseModel):
    email: EmailStr
    en: bool = False


@router.post("/invites/{ref}/email")
def email_invite(ref: str, body: InviteMail, request: Request):
    owner = invite_owner()
    host = request.app.state.api.public_host
    limit(request, owner, "invite-email")
    invitation = copy_invite(ref)
    with registry() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            """SELECT i.token FROM invites i JOIN invite_owners o USING(token)
          JOIN invite_links l USING(token) WHERE o.owner=? AND l.lookup=? AND i.expires>?""",
            (owner, digest(invitation["code"]), int(time.time())),
        ).fetchone()
        if not row:
            raise HTTPException(404, "missing")
        if not db.execute(
            "INSERT OR IGNORE INTO invite_delivery VALUES(?)", (row[0],)
        ).rowcount:
            raise HTTPException(409, "inviteSent")
    try:
        send_system(
            host,
            str(body.email),
            "Your OpenTube invitation" if body.en else "OpenTube davetin",
            [
                "Use this personal link once before the invitation expires."
                if body.en
                else "Davetin süresi dolmadan bu tek kullanımlık bağlantıyla hesabını açabilirsin."
            ],
            mail_base(host) + "/app/#invite=" + invitation["code"],
        )
    except Exception:
        with registry() as db:
            db.execute("DELETE FROM invite_delivery WHERE token=?", (row[0],))
        raise HTTPException(502, "mailUnavailable") from None
    return {"ok": True}


def recovery_sender(host, owner, email):
    official = official_host(host)
    key = os.getenv("OPENTUBE_RESEND_API_KEY")
    if key:
        sender = os.getenv("OPENTUBE_RESET_FROM") or (
            "info@opentube.com.tr" if official else ""
        )
        return connect.SMTP(
            host="smtp.resend.com",
            port=587,
            security="STARTTLS",
            username="resend",
            secret=key,
            sender=sender,
            recipient=email,
        ).model_dump()
    shared = os.getenv("OPENTUBE_RESET_SMTP_OWNER", "").strip()
    if not shared:
        with registry() as db:
            shared = selected_sender(db)
    if (official or not owner) and not shared:
        raise ValueError("missing shared sender")
    with tenancy.workspace(shared or owner):
        profile = connect.config("smtp")
    if official and profile["host"].lower() != "smtp.resend.com":
        raise ValueError("expected Resend")
    return {**profile, "recipient": email}


def send_system(host, email, subject, lines, link, *, fallback_owner=None):
    cfg = recovery_sender(host, fallback_owner, email)
    connect.deliver(cfg, subject, lines, link=link)


def send_recovery(host, email, en):
    try:
        with registry() as db:
            account = db.execute(
                "SELECT id,hash FROM accounts WHERE email=?", (email,)
            ).fetchone()
        if not account:
            return
        owner = account["id"]
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        with registry() as db:
            db.execute("DELETE FROM resets WHERE expires<=?", (now,))
            if not db.execute(
                "INSERT INTO resets SELECT ?,id,? FROM accounts WHERE id=? AND hash=?",
                (digest(token), now + 1800, owner, account["hash"]),
            ).rowcount:
                return
        try:
            send_system(
                host,
                email,
                "Reset your OpenTube password" if en else "OpenTube şifreni sıfırla",
                [
                    "This link works once for 30 minutes. Ignore this email if you didn't request it."
                    if en
                    else "Bu bağlantı 30 dakika geçerli ve tek kullanımlık. Talep sana ait değilse bu e-postayı yok say."
                ],
                link=mail_base(host) + "/app/#reset=" + token,
                fallback_owner=owner,
            )
        except Exception:
            with registry() as db:
                db.execute("DELETE FROM resets WHERE token=?", (digest(token),))
            raise
    except Exception as exc:
        logging.getLogger(__name__).warning(
            "Password reset delivery failed (%s)", type(exc).__name__
        )


@router.post("/password/forgot")
def forgot(body: Forgot, request: Request, background: BackgroundTasks):
    require_host()
    email = str(body.email).casefold()
    limit(request, email, "forgot")
    background.add_task(send_recovery, request.app.state.api.public_host, email, body.en)
    return {"ok": True}


@router.post("/password/reset")
def reset(body: Reset, request: Request):
    require_host()
    token = digest(body.token)
    limit(request, token, "reset")
    with registry() as db:
        if not db.execute(
            "SELECT 1 FROM resets WHERE token=? AND expires>?", (token, int(time.time()))
        ).fetchone():
            raise HTTPException(400, "expired")
        encoded = hasher.hash(body.password.get_secret_value())
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT owner FROM resets WHERE token=? AND expires>?", (token, int(time.time()))
        ).fetchone()
        if not row:
            raise HTTPException(400, "expired")
        owner = row["owner"]
        db.execute("UPDATE accounts SET hash=? WHERE id=?", (encoded, owner))
        for table in ("sessions", "resets", "mcp_requests", "mcp_grants"):
            if db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
            ).fetchone():
                db.execute(f"DELETE FROM {table} WHERE owner=?", (owner,))
    return {"ok": True}


@router.post("/{action}")
def account(
    action: str,
    body: Credentials,
    request: Request,
    response: Response,
    background: BackgroundTasks,
):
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
            db.execute("BEGIN IMMEDIATE")
            now = int(time.time())
            inviter = None
            if signup_mode() == "invite":
                token_hash = digest(body.invite)
                invitation = db.execute(
                    """SELECT token,owner FROM invites LEFT JOIN invite_owners USING(token)
                    WHERE (token=? OR token=(SELECT token FROM invite_links WHERE lookup=?)) AND expires>?""",
                    (token_hash, token_hash, now),
                ).fetchone()
                if not invitation:
                    raise HTTPException(403, "invalidInvite")
                inviter = invitation["owner"]
                db.execute("DELETE FROM invites WHERE token=?", (invitation["token"],))
            key = uuid4().hex
            if not db.execute(
                "INSERT OR IGNORE INTO accounts VALUES(?,?,?,?)", (key, email, encoded, now)
            ).rowcount:
                raise HTTPException(409, "registrationFailed")
            if inviter:
                db.execute("INSERT INTO invite_joins VALUES(?,?,?)", (key, inviter, now))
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
        if (
            action == "login"
            and not db.execute(
                "SELECT 1 FROM accounts WHERE id=? AND hash=?", (key, row["hash"])
            ).fetchone()
        ):
            raise HTTPException(401, "badLogin")
        db.execute("INSERT INTO sessions VALUES(?,?,?)", (digest(token), key, now + ttl))
        db.execute("DELETE FROM attempts WHERE bucket=?", (digest(email),))
    if action == "register" and body.goal:
        try:
            with tenancy.workspace(key):
                creator.save_plan(body.goal, request, background)
        except Exception as exc:
            logging.getLogger(__name__).warning(
                "Optional creator setup failed (%s)", type(exc).__name__
            )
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
    parser.add_argument(
        "action", choices=["smtp-owner", "invite", "grant-invites", "revoke-invites"]
    )
    parser.add_argument("email", nargs="?")
    args = parser.parse_args()
    if not tenancy.hosted():
        raise SystemExit("Account mode is disabled")
    if args.action == "invite":
        print(issue_invite())
    else:
        if not args.email:
            parser.error("Specify the email of an existing account")
        if args.action == "smtp-owner":
            with registry() as db:
                account = db.execute(
                    "SELECT id FROM accounts WHERE email=?", (args.email.strip().casefold(),)
                ).fetchone()
                if not account:
                    parser.error("Unknown account")
                with tenancy.workspace(account["id"]):
                    if not connect.config("smtp", False).get("enabled"):
                        parser.error("Enable SMTP in Settings first")
                print("OPENTUBE_RESET_SMTP_OWNER=" + account["id"])
            raise SystemExit
        try:
            manage_invites(args.email, args.action == "grant-invites")
        except ValueError as exc:
            parser.error(str(exc))
        print("Invite permissions updated")

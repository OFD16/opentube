import os
import sqlite3
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import FileResponse, JSONResponse, RedirectResponse

from apps.api import accounts, conversations, creator, studio
from packages import collectors, tenancy
from packages.analytics import measure

api = sys.modules[__name__]
app = FastAPI(title="OpenTube", lifespan=studio.lifetime)
app.state.api = api
app.include_router(accounts.router)
app.include_router(creator.router)
app.include_router(studio.router)
app.include_router(conversations.router)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    if request.url.path == "/api/v1/auth/register" and any(
        "goal" in e["loc"] for e in exc.errors()
    ):
        return JSONResponse({"detail": "invalidGoal"}, status_code=422)
    if (
        request.url.path == "/api/v1/settings"
        and isinstance(exc.body, dict)
        and exc.body.get("kind") == "smtp"
    ):
        fields = {error["loc"][-1] for error in exc.errors() if error["loc"]}
        for field, code in [
            ("recipient", "smtpRecipient"),
            ("sender", "smtpSender"),
            ("host", "smtpDns"),
            ("port", "smtpPort"),
        ]:
            if field in fields:
                return JSONResponse({"detail": code}, status_code=422)
    return JSONResponse({"detail": "invalid"}, status_code=422)


@app.middleware("http")
async def prevent_cross_origin(request, call_next):

    if request.method not in ("GET", "HEAD") and "origin" in request.headers:
        # TLS may terminate at the proxy. Pin the public origin to the configured
        # HTTPS hostname without relying on client-supplied forwarding headers.
        expected = (
            f"https://{public_host}"
            if public_host and request.url.hostname == public_host
            else str(request.base_url).rstrip("/")
        )
        if request.headers.getlist("origin") != [expected]:
            return JSONResponse({"detail": "origin"}, 403)
    path = request.url.path
    if (
        tenancy.hosted()
        and path.startswith("/api/")
        and path
        not in {
            "/api/v1/auth/session",
            "/api/v1/auth/login",
            "/api/v1/auth/register",
            "/api/v1/auth/password/forgot",
            "/api/v1/auth/password/reset",
        }
    ):
        user = await run_in_threadpool(accounts.identity, request)
        if not user:
            return JSONResponse({"detail": "loginRequired"}, 401)
        with tenancy.workspace(user["id"]):
            response = await call_next(request)
    else:
        response = await call_next(request)
    if path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    if path.endswith(("/", ".html")):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' https://i.ytimg.com https://yt3.googleusercontent.com https://yt3.ggpht.com data: blob:; frame-src https://www.youtube-nocookie.com; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
    return response


hosts = ["localhost", "127.0.0.1", "testserver"]
public_host = os.getenv("OPENTUBE_PUBLIC_HOST", "").strip().lower()
if public_host:
    if (
        not tenancy.hosted()
        or os.getenv("OPENTUBE_SECURE_COOKIE", "1") != "1"
        or "*" in public_host
    ):
        raise RuntimeError("A public hostname requires account mode and secure cookies")
    hosts.append(public_host)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)
folder = Path(os.getenv("DATA_DIR", "data"))
lock = Lock()
sync_lock = Lock()


@contextmanager
def database(preview=False):
    target = tenancy.scoped(folder)
    target.mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect(":memory:" if preview else target / "opentube.db", timeout=10)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        with lock:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > 6:
                raise RuntimeError("Unsupported schema")
            for number in range(version + 1, 7):
                sql = Path(__file__).with_name(f"{number:03d}.sql").read_text(encoding="utf-8")
                db.executescript("BEGIN IMMEDIATE;" + sql + "COMMIT;")
        with db:
            yield db
    finally:
        db.close()


def save(db, data):
    cid, name, handle, subs, videos = data
    now = max(
        int(time.time() * 1000),
        db.execute(
            "SELECT coalesce(max(captured),0)+1 FROM history WHERE channel_id=?", (cid,)
        ).fetchone()[0],
    )
    db.execute(
        """INSERT INTO channels(id,name,handle,subscribers,captured) VALUES(?,?,?,?,?)
        ON CONFLICT(id) DO UPDATE SET name=excluded.name,handle=excluded.handle,
        subscribers=excluded.subscribers,captured=excluded.captured""",
        (cid, name, handle, subs, now),
    )
    for vid, title, date, duration, fmt, views in videos:
        db.execute(
            """INSERT INTO videos VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
            title=excluded.title,published=coalesce(videos.published,excluded.published),
            duration=coalesce(excluded.duration,videos.duration)""",
            (vid, cid, title, date, duration, fmt),
        )
        db.execute("INSERT OR REPLACE INTO snapshots VALUES(?,?,?)", (vid, now, views))
    db.execute("INSERT INTO history VALUES(?,?,?,?)", (cid, now, subs, len(videos)))
    return cid


def channel(db, cid):
    item = db.execute("SELECT * FROM channels WHERE id=?", (cid,)).fetchone()
    if not item:
        raise HTTPException(404, "missing")
    return dict(item)


def report(db, cid):
    item = channel(db, cid)
    rows = [
        dict(v)
        for v in db.execute(
            "SELECT * FROM videos WHERE channel_id=? ORDER BY published DESC,id", (cid,)
        )
    ]
    for row in rows:
        points = [
            tuple(s)
            for s in db.execute(
                "SELECT captured,views FROM snapshots WHERE video_id=? ORDER BY captured",
                (row["id"],),
            )
        ]
        valid = [(t, v) for t, v in points if v is not None]
        row["speed"] = None
        if len(valid) > 1 and points[-1][1] is not None:
            row["speed"] = (
                (valid[-1][1] - valid[-2][1]) * 3600000 / (valid[-1][0] - valid[-2][0])
            )
        row.update(points=points, captured=points[-1][0], views=points[-1][1])
    item["videos"] = measure(rows)
    item["scanned"] = db.execute(
        "SELECT scanned FROM history WHERE channel_id=? ORDER BY captured DESC LIMIT 1",
        (cid,),
    ).fetchone()[0]
    return item


@app.get("/health/live")
def live():
    return {"ok": True}


@app.get("/health/ready")
def ready():
    if tenancy.hosted():
        with accounts.registry() as db:
            db.execute("SELECT 1 FROM accounts LIMIT 1")
        return live()
    with database() as db:
        db.execute("SELECT id FROM channels LIMIT 1")
    return live()


prefix = "/api/v1/channels"


@app.get(prefix)
def channels():
    with database() as db:
        return [dict(r) for r in db.execute("SELECT * FROM channels ORDER BY captured DESC")]


@app.get("/api/v1/overview")
def overview():
    with database() as db:
        rows = db.execute("""
            SELECT c.id,c.name,c.handle,c.subscribers,c.captured,
                   count(v.id) AS videos,count(s.views) AS measured,sum(s.views) AS views
            FROM channels c
            LEFT JOIN videos v ON v.channel_id=c.id
            LEFT JOIN snapshots s ON s.video_id=v.id AND s.captured=(
                SELECT max(captured) FROM snapshots WHERE video_id=v.id
            )
            WHERE c.id != 'demo'
            GROUP BY c.id ORDER BY views DESC, c.name, c.id
        """)
        return [dict(r) for r in rows]


@app.get("/api/v1/sample")
def preview():
    with database(True) as db:
        return report(db, save(db, collectors.sample()))


Query = studio.Scan


@app.post(prefix + "/resolve")
def resolve(body: Query):
    try:
        url = collectors.normalize(body.query)
    except ValueError:
        raise HTTPException(422, "invalid") from None
    if not sync_lock.acquire(False):
        raise HTTPException(409, "busy")
    try:
        try:
            data = collectors.collect(url, body.shorts, body.limit, body.lang)
        except Exception:
            raise HTTPException(502, "unavailable") from None
        with database() as db:
            return report(db, save(db, data))
    finally:
        sync_lock.release()


@app.post(prefix + "/{cid}/sync")
def sync(cid: str, lang: Literal["tr", "en"] = "tr"):
    with database() as db:
        channel(db, cid)
    if cid == "demo" or cid.startswith("csv-"):
        raise HTTPException(422, "invalid")
    with database() as db:
        formats = [
            r[0]
            for r in db.execute(
                "SELECT DISTINCT format FROM videos WHERE channel_id=?", (cid,)
            )
        ]
    for fmt in formats:
        result = resolve(
            Query(query="https://youtube.com/channel/" + cid, shorts=fmt == "short", lang=lang)
        )
    return result


@app.get(prefix + "/{cid}/avatar")
def avatar(cid: str):
    with database() as db:
        channel(db, cid)
    url = collectors.channel_logo(cid)
    if not url:
        raise HTTPException(404, "missing")
    return RedirectResponse(url)


@app.get(prefix + "/{cid}/videos")
def videos(cid: str):
    with database() as db:
        return report(db, cid)


@app.get(prefix + "/{cid}/history")
def history(cid: str):
    with database() as db:
        channel(db, cid)
        return [
            dict(r)
            for r in db.execute(
                "SELECT * FROM history WHERE channel_id=? ORDER BY captured", (cid,)
            )
        ]


class Follow(BaseModel):
    followed: bool


@app.put(prefix + "/{cid}/watch")
def watch(cid: str, body: Follow):
    with database() as db:
        if (
            cid == "demo"
            and body.followed
            and not db.execute("SELECT id FROM channels WHERE id='demo'").fetchone()
        ):
            save(db, collectors.sample())
        channel(db, cid)
        db.execute("UPDATE channels SET followed=? WHERE id=?", (body.followed, cid))
        return report(db, cid)


@app.delete(prefix + "/{cid}")
def delete(cid: str):
    with database() as db:
        channel(db, cid)
        db.execute("DELETE FROM channels WHERE id=?", (cid,))
    return live()


@app.get("/app/", include_in_schema=False)
def platform_page():
    return FileResponse("apps/web/dist/index.html", headers={"Cache-Control": "no-cache"})


if os.getenv("OPENTUBE_LANDING") == "1":

    @app.get("/", include_in_schema=False)
    def marketing_page():
        return FileResponse(
            "apps/web/dist/tanitim/index.html", headers={"Cache-Control": "no-cache"}
        )


if public_host:
    from apps.api.remote_mcp import install

    install(app, public_host)

app.mount("/", StaticFiles(directory="apps/web/dist", html=True, check_dir=False))

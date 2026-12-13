import json
import logging
import os
import secrets
import threading
import time
from contextlib import asynccontextmanager, nullcontext
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field, SecretStr
from youtube_transcript_api import RequestBlocked

from apps.api import accounts
from packages import collectors, connect, insights, mcp_activity, media, reports, tenancy
from packages import workflow as wf

router = APIRouter(prefix="/api/v1")


def now():
    return int(time.time())


def process(api, job):
    code = ""
    cid = None
    try:
        body = api.Query.model_validate_json(job["query"])
        url = collectors.normalize(body.query)
        data = collectors.collect(url, body.shorts, body.limit, body.lang)
    except ValueError:
        code = "invalid"
    except Exception:
        code = "unavailable"
    with api.database() as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute(
            "SELECT 1 FROM jobs WHERE id=? AND status='running'", (job["id"],)
        ).fetchone():
            return
        if not code:
            cid = api.save(db, data)
        db.execute(
            "UPDATE jobs SET status=?,channel=?,error=? WHERE id=?",
            ("failed" if code else "succeeded", cid, code, job["id"]),
        )


@asynccontextmanager
async def lifetime(app):
    api = app.state.api
    stop = threading.Event()

    def loop(jobs):
        while not stop.wait(1 if jobs else 5):
            for key in accounts.ids():
                if stop.is_set():
                    return
                try:
                    with tenancy.workspace(key):
                        if jobs:
                            with api.database() as db:
                                job = db.execute(
                                    "UPDATE jobs SET status='running' WHERE id=(SELECT id FROM jobs WHERE status='queued' ORDER BY created LIMIT 1) RETURNING *"
                                ).fetchone()
                            if job:
                                process(api, job)
                        else:
                            wf.tick(api)
                except Exception:
                    logging.error("Background operation failed")

    for key in accounts.ids():
        with tenancy.workspace(key), api.database() as db:
            db.execute("UPDATE jobs SET status='queued' WHERE status='running'")
    if os.getenv("OPENTUBE_WORKER", "1") == "1":
        for jobs in [True, False]:
            threading.Thread(target=loop, args=(jobs,), daemon=True).start()
    try:
        yield
    finally:
        stop.set()


class Scan(BaseModel):
    query: str = Field(max_length=300)
    shorts: bool = False
    limit: int = Field(default=60, ge=1, le=1000)
    lang: Literal["tr", "en"] = "tr"


@router.post("/jobs", status_code=202)
def enqueue(request: Request, body: Scan):
    try:
        body.query = collectors.normalize(body.query)
    except ValueError:
        raise HTTPException(422, "invalid") from None
    with request.app.state.api.database() as db:
        db.execute("BEGIN IMMEDIATE")
        same = db.execute(
            "SELECT id FROM jobs WHERE query=? AND status IN ('queued','running')",
            (body.model_dump_json(),),
        ).fetchone()
        if same:
            return {"job_id": same[0]}
        key = secrets.token_hex(12)
        db.execute(
            "INSERT INTO jobs VALUES(?,?,'queued',NULL,NULL,?)",
            (key, body.model_dump_json(), now()),
        )
        return {"job_id": key}


@router.get("/jobs/{key}")
def job(request: Request, key: str):
    with request.app.state.api.database() as db:
        row = db.execute("SELECT * FROM jobs WHERE id=?", (key,)).fetchone()
        if not row:
            raise HTTPException(404, "missing")
        return dict(row)


@router.delete("/jobs/{key}")
def cancel(request: Request, key: str):
    with request.app.state.api.database() as db:
        return {
            "cancelled": bool(
                db.execute(
                    "UPDATE jobs SET status='cancelled' WHERE id=? AND status IN ('queued','running')",
                    (key,),
                ).rowcount
            )
        }


def catalog(api, db):
    rows = []
    saved = dict(db.execute("SELECT video,label FROM saved"))
    for item in db.execute("SELECT id FROM channels ORDER BY captured DESC"):
        channel = api.report(db, item[0])
        for v in channel["videos"]:
            rows.append(
                dict(
                    v,
                    channel=channel["name"],
                    subscribers=channel["subscribers"],
                    label=saved.get(v["id"]),
                )
            )
    return rows


@router.get("/discover")
def discover(request: Request):
    api = request.app.state.api
    with api.database() as db:
        return catalog(api, db)


@router.put("/collections/{vid}")
def bookmark(request: Request, vid: str, label: str = ""):
    with request.app.state.api.database() as db:
        if not db.execute("SELECT 1 FROM videos WHERE id=?", (vid,)).fetchone():
            raise HTTPException(404, "missing")
        if label.strip():
            db.execute("INSERT OR REPLACE INTO saved VALUES(?,?)", (vid, label.strip()[:60]))
        else:
            db.execute("DELETE FROM saved WHERE video=?", (vid,))
    return {"ok": True}


def document(title, lines):
    return Response(
        reports.pdf(title, lines),
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="OpenTube.pdf"'},
    )


@router.get("/reports/{cid}")
def report(request: Request, cid: str, days: int = 0, format: str = ""):
    api = request.app.state.api
    with api.database() as db:
        if (
            cid == "demo"
            and not db.execute("SELECT 1 FROM channels WHERE id='demo'").fetchone()
        ):
            data = api.preview()
        else:
            data = api.report(db, cid)
    videos = [
        v
        for v in data["videos"]
        if (not format or v["format"] == format)
        and (not days or v["published"] and v["published"] >= now() - days * 86400)
    ]
    return document(
        data["name"] + (" [Demo]" if cid == "demo" else ""),
        [
            time.strftime("%Y-%m-%d UTC", time.gmtime(data["captured"] / 1000)),
            f"{len(videos)} video Â· Views / Ä°zlenme Â· Outlier",
        ]
        + [reports.line(v) for v in videos],
    )


@router.get("/runs/{key}/pdf")
def run_pdf(request: Request, key: int):
    with request.app.state.api.database() as db:
        row = db.execute(
            "SELECT a.spec,r.result FROM runs r JOIN rules a ON r.rule_id=a.id WHERE r.id=?",
            (key,),
        ).fetchone()
        if not row or not row[1]:
            raise HTTPException(404, "missing")
        return document(json.loads(row[0])["name"], json.loads(row[1]))


@router.get("/automations")
def dashboard(request: Request):
    with request.app.state.api.database() as db:
        return {
            "rules": wf.rules(db),
            "runs": [
                dict(r) for r in db.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 100")
            ],
            "alerts": [
                dict(r) for r in db.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT 200")
            ],
        }


@router.post("/automations/preview")
def preview(request: Request, body: wf.Rule):
    with request.app.state.api.database() as db:
        return wf.preview(db, body, now())


@router.post("/automations/confirm/{token}")
def confirm(request: Request, token: str):
    with request.app.state.api.database() as db:
        return wf.confirm(db, token, now())


def change(db, key, action):
    row = db.execute("SELECT * FROM rules WHERE id=?", (key,)).fetchone()
    if not row:
        raise HTTPException(404, "missing")
    if action == "delete":
        db.execute("DELETE FROM rules WHERE id=?", (key,))
    elif action == "run":
        if not row["enabled"]:
            raise HTTPException(409, "paused")
        db.execute(
            "INSERT OR IGNORE INTO runs(rule_id,scheduled,state) VALUES(?,?,'queued')",
            (key, now()),
        )
    elif action == "pause":
        db.execute("UPDATE rules SET enabled=0 WHERE id=?", (key,))
        db.execute(
            "UPDATE runs SET state='cancelled' WHERE rule_id=? AND state IN ('queued','retry','running')",
            (key,),
        )
    elif action == "resume":
        try:
            due = wf.upcoming(wf.Rule.model_validate_json(row["spec"]), now(), 1)[0]
        except ValueError:
            raise HTTPException(422, "schedule") from None
        db.execute("UPDATE rules SET enabled=1,due=? WHERE id=?", (due, key))
    return {"ok": True}


@router.post("/automations/{key}/{action}")
def modify(request: Request, key: int, action: Literal["pause", "resume", "run", "delete"]):
    with request.app.state.api.database() as db:
        return change(db, key, action)


@router.post("/runs/{key}/retry")
def retry(request: Request, key: int):
    api = request.app.state.api
    with api.database() as db:
        row = db.execute(
            "UPDATE runs SET delivery='sending',lease=? WHERE id=? AND delivery IN ('failed','unknown') RETURNING rule_id,result",
            (now() + 1800, key),
        ).fetchone()
        if not row:
            raise HTTPException(409, "missing")
        spec = db.execute("SELECT spec FROM rules WHERE id=?", (row[0],)).fetchone()[0]
    wf.deliver(api, key, wf.Rule.model_validate_json(spec), json.loads(row[1]))
    return {"ok": True}


@router.put("/notifications/read")
def read(request: Request):
    with request.app.state.api.database() as db:
        db.execute("UPDATE alerts SET seen=1")
    return {"ok": True}


Kind = Literal["smtp", "ai"]


@router.get("/settings/{kind}")
def settings(kind: Kind, slot: int = 0):
    data = connect.config(profile_key(kind, slot), False)
    data["hasSecret"] = bool(data.pop("secret", ""))
    return data


@router.put("/settings")
def store(body: connect.SMTP | connect.Provider, slot: int = 0):
    profile_key(body.kind, slot)
    if tenancy.hosted():
        if body.kind == "smtp":
            connect.smtp_addresses(body.host, body.port, body.security)
        else:
            connect.providers.endpoint_addresses(body.endpoint)
    with accounts.smtp_change() if body.kind == "smtp" else nullcontext():
        connect.store(body, slot)
    return settings(body.kind, slot)


@router.delete("/settings/{kind}")
def remove(kind: Kind, slot: int = 0):
    with accounts.smtp_change() if kind == "smtp" else nullcontext():
        (connect.vault() / profile_key(kind, slot)).unlink(missing_ok=True)
    return {"ok": True}


@router.post("/settings/{kind}/test")
def test(kind: Kind, send: bool = False, slot: int = 0):
    profile_key(kind, slot)
    try:
        if kind == "smtp":
            connect.mail("OpenTube", ["OpenTube SMTP test"] if send else None)
        else:
            connect.answer("Reply OK", [], slot)
    except HTTPException as exc:
        if kind == "smtp" or exc.detail in ("restricted", "aiPublic", "aiDns"):
            raise
        raise HTTPException(502, "connection") from exc
    except connect.smtplib.SMTPAuthenticationError:
        raise HTTPException(502, "smtpAuth") from None
    except connect.smtplib.SMTPRecipientsRefused:
        raise HTTPException(502, "smtpRecipient") from None
    except (connect.smtplib.SMTPSenderRefused, connect.smtplib.SMTPDataError):
        raise HTTPException(502, "smtpSender") from None
    except Exception:
        raise HTTPException(502, "connection") from None
    return {"ok": True}


class ModelDraft(BaseModel, extra="forbid"):
    hour: int = Field(ge=0, le=23)
    minute: int = Field(ge=0, le=59)
    hours: int = Field(ge=1, le=87600)
    threshold: float = Field(gt=0, le=100000)
    email: bool
    zone: str = Field(max_length=80)


class Prompt(BaseModel):
    slot: int = Field(default=0, ge=0, le=connect.providers.SLOTS - 1)
    text: str = Field(min_length=1, max_length=3000)
    cid: str = ""
    draft: bool = False
    model_draft: bool = False


@router.get("/chat/{cid}")
def history(request: Request, cid: str):
    with request.app.state.api.database() as db:
        return [
            dict(r)
            for r in db.execute(
                "SELECT * FROM chat WHERE channel_id=? ORDER BY id DESC LIMIT 30", (cid,)
            )
        ]


@router.post("/chat/messages")
def chat(request: Request, body: Prompt):
    api = request.app.state.api
    if body.model_draft:
        try:
            output = connect.answer(
                body.text,
                {},
                body.slot,
                instruction=(
                    "Translate the user's request into exactly one JSON object, no markdown. "
                    "Only draft a recurring daily outlier alert for followed channels. "
                    "Required keys: hour (integer 0-23), minute (integer 0-59), hours (integer lookback), "
                    "threshold (inclusive positive multiplier), email (boolean, true only if requested), "
                    "zone (IANA, default Europe/Istanbul). Do not invent a time, window, or threshold. "
                    "Return {} for missing details, unsupported actions or an explicit recipient address."
                ),
            )
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(502, "connection") from None
        try:
            draft = ModelDraft.model_validate_json(output, strict=True)
            rule = wf.Rule(
                name=f"Daily · {draft.threshold:g}×",
                hours=draft.hours,
                threshold=draft.threshold,
                expression=f"{draft.minute} {draft.hour} * * *",
                zone=draft.zone,
                email=draft.email,
            )
        except ValueError:
            raise HTTPException(422, "prompt") from None
        with api.database() as db:
            return wf.preview(db, rule, now())
    if body.draft:
        with api.database() as db:
            try:
                return wf.preview(db, wf.parse(body.text), now())
            except ValueError:
                raise HTTPException(422, "prompt") from None
    with api.database() as db:
        data = api.report(db, body.cid)
    context = [
        {k: v[k] for k in ("title", "id", "views", "score", "published")}
        for v in data["videos"][:30]
    ]
    try:
        reply = connect.answer(body.text, context, body.slot)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(502, "connection") from None
    with api.database() as db:
        db.execute(
            "INSERT INTO chat(channel_id,prompt,reply,created) VALUES(?,?,?,?)",
            (body.cid, body.text, reply, now()),
        )
    return {"reply": reply}


@router.get("/media/capabilities")
def media_capabilities():
    return media.capabilities()


@router.post("/media")
def analyze(file: UploadFile, transcribe: bool = False):
    if not file.size or file.size > 40 * 1024 * 1024:
        raise HTTPException(413, "size")
    try:
        return media.analyze(file.filename, file.file.read(), transcribe)
    except Exception:
        raise HTTPException(422, "media") from None


@router.get("/videos/{vid}/{kind}")
def extras(
    vid: str,
    kind: Literal["transcript", "comments", "thumbnail", "details"],
    source: str = "",
    target: str = "",
):
    try:
        result = media.extras(vid, kind, source, target)
        if kind == "comments":
            result.update(insights.classify(result["items"]))
        return result
    except RequestBlocked:
        raise HTTPException(503, "captionBlocked") from None
    except media.CaptionUnavailable:
        raise HTTPException(422, "noCaption") from None
    except Exception:
        raise HTTPException(502, "unavailable") from None


@router.post("/discover/search")
def live(body: Scan, enrich: bool = False):
    if not body.query.strip():
        raise HTTPException(422, "invalid")
    try:
        return collectors.search(body.query, enrich, body.lang)
    except Exception:
        raise HTTPException(502, "unavailable") from None


@router.get("/mcp/sessions")
def sessions(request: Request):
    if request.app.state.api.public_host:
        return {"supported": False, "sessions": [], "remote": True}
    return mcp_activity.overview(request.app.state.api.folder)


@router.delete("/mcp/sessions/history")
def clear_sessions(request: Request):
    return mcp_activity.clear(request.app.state.api.folder)


@router.get("/approvals")
def approvals(request: Request):
    with request.app.state.api.database() as db:
        return [
            dict(r) for r in db.execute("SELECT * FROM approvals WHERE expires>?", (now(),))
        ]


class ApprovalInput(BaseModel):
    secret: SecretStr = SecretStr("")


@router.post("/approvals/{key}")
def approve(
    request: Request, key: str, accept: bool = False, credentials: ApprovalInput | None = None
):
    with request.app.state.api.database() as db:
        item = db.execute(
            "DELETE FROM approvals WHERE token=? AND expires>? RETURNING *", (key, now())
        ).fetchone()
        if not item:
            raise HTTPException(404, "expired")
        db.execute(
            "UPDATE chat_actions SET state=? WHERE token=?",
            ("approved" if accept else "declined", key),
        )
        if not accept:
            return {"ok": True}
        data = json.loads(item["payload"])
        from apps.api import mcp_panel

        if source := data.pop("_grant", None):
            mcp_panel.verify_editor(source)
        if item["action"] == "panel":
            db.commit()
            return mcp_panel.apply(request, data, credentials)
        if item["action"] == "send_report":
            channel = request.app.state.api.report(db, data["channel_id"])
            expected = insights.message_payload(channel, connect.config("smtp")["recipient"])
            if data != expected:
                raise HTTPException(409, "expired")
            attachment = reports.pdf(data["title"], data["lines"])
            # Consume before network I/O. Ambiguous delivery cannot be replayed.
            db.commit()
            try:
                connect.mail(data["title"], data["lines"], attachment, data["recipient"])
            except Exception:
                raise HTTPException(502, "connection") from None
            return {"ok": True}
        if item["action"] == "create":
            if (
                data.get("email")
                and data.get("recipient") != connect.config("smtp")["recipient"]
            ):
                raise HTTPException(409, "expired")
            preview = wf.preview(db, wf.Rule.model_validate(data), now())
            return wf.confirm(db, preview["token"], now())
        if item["action"] == "track":
            api = request.app.state.api
            api.channel(db, data["channel_id"])
            db.execute(
                "UPDATE channels SET followed=? WHERE id=?",
                (data["follow"], data["channel_id"]),
            )
            return {"ok": True}
        if item["action"] == "cancel_job":
            return {
                "cancelled": bool(
                    db.execute(
                        "UPDATE jobs SET status='cancelled' WHERE id=? AND status IN ('queued','running')",
                        (data["job_id"],),
                    ).rowcount
                )
            }
        if "spec" in data:
            spec = db.execute("SELECT spec FROM rules WHERE id=?", (data["id"],)).fetchone()
            if not spec or json.loads(spec[0]) != data["spec"]:
                raise HTTPException(409, "expired")
        return change(db, data["id"], item["action"])


def profile_key(kind, slot):
    if not 0 <= slot < connect.providers.SLOTS:
        raise HTTPException(422, "invalid")
    return f"ai{slot}" if kind == "ai" and slot else kind


@router.get("/providers")
def providers(include_disabled: bool = False):
    rows = []
    for i in range(connect.providers.SLOTS):
        data = connect.config(profile_key("ai", i), False)
        if data.get("enabled") or (include_disabled and data):
            rows.append(
                {
                    "slot": i,
                    "enabled": data["enabled"],
                    "model": data["model"],
                    "provider": connect.providers.display_name(data),
                    "engine": data["engine"],
                    "endpoint": data["endpoint"],
                }
            )
    return rows


@router.get("/provider-catalog")
def provider_catalog():
    return {
        "presets": connect.providers.presets(),
        "slots": connect.providers.SLOTS,
        "protocols": connect.providers.PATHS,
        "hosted": tenancy.hosted(),
    }


@router.post("/providers/{slot}/models")
def models(slot: int, body: connect.Connection | None = None):
    key = profile_key("ai", slot)
    if body:
        _, cfg = connect.credentials(body, slot)
    else:
        cfg = connect.config(key)
    try:
        return connect.providers.models(cfg)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(502, "modelListFailed") from None


@router.delete("/chat/{cid}")
def clear_history(request: Request, cid: str):
    with request.app.state.api.database() as db:
        db.execute("DELETE FROM chat WHERE channel_id=?", (cid,))
    return {"ok": True}


@router.post("/import")
def import_csv(request: Request, file: UploadFile):
    if not file.size or file.size > 2_000_000:
        raise HTTPException(413, "size")
    api = request.app.state.api
    try:
        data = collectors.csv_data(file.file.read())
    except Exception:
        raise HTTPException(422, "csvError") from None
    with api.database() as db:
        return api.report(db, api.save(db, data))


@router.get("/notifications")
def notifications(request: Request):
    with request.app.state.api.database() as db:
        return {
            "unread": db.execute("SELECT count(*) FROM alerts WHERE seen=0").fetchone()[0],
            "active": db.execute(
                "SELECT count(*) FROM rules WHERE enabled AND due IS NOT NULL"
            ).fetchone()[0],
            "next": db.execute("SELECT min(due) FROM rules WHERE enabled").fetchone()[0],
            "worker": os.getenv("OPENTUBE_WORKER", "1") == "1",
        }


@router.post("/storage/backup")
def download_backup(request: Request):
    import sqlite3
    from contextlib import closing
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from starlette.background import BackgroundTask
    from starlette.responses import FileResponse

    from apps.api.storage import copy_database

    api = request.app.state.api
    temp = TemporaryDirectory(prefix="opentube-backup-")
    try:
        path = Path(temp.name) / "opentube.db"
        copy_database(tenancy.scoped(api.folder) / "opentube.db", path)
        with closing(sqlite3.connect(path)) as db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("UPDATE chat_actions SET state='expired' WHERE state='pending'")
            db.execute("DELETE FROM drafts")
            db.execute("DELETE FROM approvals")
            db.execute(
                "UPDATE jobs SET status='cancelled' WHERE status IN ('queued','running')"
            )
            db.execute(
                "UPDATE runs SET state='cancelled' WHERE state IN ('queued','retry','running')"
            )
            db.execute("UPDATE rules SET enabled=0")
            db.commit()
        return FileResponse(
            path,
            filename=time.strftime("opentube-%Y%m%d-%H%M%S.db", time.gmtime()),
            media_type="application/octet-stream",
            headers={"Cache-Control": "no-store"},
            background=BackgroundTask(temp.cleanup),
        )
    except Exception:
        temp.cleanup()
        raise


class GroupName(BaseModel):
    name: str = Field(min_length=1, max_length=60, pattern=r"^[^\n\r]+$")


class Membership(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=500)
    add: bool


@router.get("/watchlists")
def groups(request: Request):
    with request.app.state.api.database() as db:
        return list_groups(db)


def list_groups(db):
    return [
        dict(
            id=g["id"],
            name=g["name"],
            ids=[
                r[0]
                for r in db.execute(
                    "SELECT channel_id FROM group_channels WHERE group_id=?", (g["id"],)
                )
            ],
        )
        for g in db.execute("SELECT * FROM groups_list ORDER BY name")
    ]


@router.post("/watchlists")
def new_group(request: Request, body: GroupName):
    with request.app.state.api.database() as db:
        if not body.name.strip():
            raise HTTPException(422, "invalid")
        created = db.execute(
            "INSERT OR IGNORE INTO groups_list(name) VALUES(?)", (body.name.strip(),)
        )
        if not created.rowcount:
            raise HTTPException(409, "duplicate")
        return {"id": created.lastrowid}


@router.put("/watchlists/{key}")
def membership(request: Request, key: int, body: Membership):
    with request.app.state.api.database() as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM groups_list WHERE id=?", (key,)).fetchone():
            raise HTTPException(404, "missing")
        for cid in body.ids:
            if body.add:
                if not db.execute(
                    "UPDATE channels SET followed=1 WHERE id=?", (cid,)
                ).rowcount:
                    raise HTTPException(404, "missing")
                db.execute("INSERT OR IGNORE INTO group_channels VALUES(?,?)", (key, cid))
            else:
                db.execute(
                    "DELETE FROM group_channels WHERE group_id=? AND channel_id=?", (key, cid)
                )
    return {"ok": True}


@router.delete("/watchlists/{key}")
def delete_group(request: Request, key: int):
    with request.app.state.api.database() as db:
        db.execute("BEGIN IMMEDIATE")
        if any(r["spec"].get("group_id") == key for r in wf.rules(db)):
            raise HTTPException(409, "inUse")
        db.execute("DELETE FROM groups_list WHERE id=?", (key,))
    return {"ok": True}


@router.post("/insights")
def analyze_content(body: insights.Content):
    try:
        return insights.summarize(body)
    except HTTPException:
        raise
    except ValueError:
        raise HTTPException(422, "invalidAnalysis") from None
    except Exception:
        raise HTTPException(502, "connection") from None


@router.post("/comments/analyze")
def comment_sample(body: insights.Content):
    items = [{"text": entry.text} for entry in body.items]
    return {**media.language(items), **insights.classify(items)}

import json
import re
import secrets
import time
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from croniter import croniter
from fastapi import HTTPException
from pydantic import BaseModel, Field

from packages import collectors, connect, reports


class Rule(BaseModel):
    group_id: int | None = Field(default=None, ge=1)
    edit_id: int | None = Field(default=None, ge=1)
    name: str = Field(min_length=1, max_length=90, pattern=r"^[^\r\n]+$")
    mode: Literal["alert", "weekly", "niche"] = "alert"
    schedule: Literal["cron", "interval", "once"] = "cron"
    expression: str = Field(default="0 9 * * *", max_length=80)
    zone: str = Field(default="Europe/Istanbul", max_length=80)
    hours: int = Field(default=24, ge=1, le=87600)
    threshold: float = Field(default=5, ge=0, le=100000)
    email: bool = False
    discover: bool = False
    keyword: str = Field(default="", max_length=90)
    max_subs: int = Field(default=50000, ge=1)
    min_views: int = Field(default=10000, ge=0)
    include_empty: bool = False
    refresh: bool = True
    recipient: str = ""


def upcoming(rule, now, count=3):
    zone = ZoneInfo(rule.zone)
    if rule.schedule == "interval":
        minutes = int(rule.expression)
        if not 1 <= minutes <= 525600:
            raise ValueError()
        return [now + minutes * 60 * i for i in range(1, count + 1)]
    if rule.schedule == "once":
        dt = datetime.fromisoformat(rule.expression).replace(tzinfo=zone, fold=0)
        if dt.timestamp() <= now or datetime.fromtimestamp(dt.timestamp(), zone) != dt:
            raise ValueError()
        return [int(dt.timestamp())]
    if len(rule.expression.split()) != 5:
        raise ValueError()
    local = datetime.fromtimestamp(now, zone).replace(tzinfo=None)
    iterator = croniter(rule.expression, local, max_years_between_matches=8)
    times = []
    for _ in range(300):
        instant = iterator.get_next(datetime).replace(tzinfo=zone, fold=0)
        ts = int(instant.timestamp())
        if ts > now and datetime.fromtimestamp(ts, zone) == instant:
            times.append(ts)
        if len(times) == count:
            return times
    raise ValueError()


def check_group(db, rule):
    if (
        rule.group_id
        and not db.execute("SELECT 1 FROM groups_list WHERE id=?", (rule.group_id,)).fetchone()
    ):
        raise HTTPException(404, "missing")


def preview(db, rule, now):
    check_group(db, rule)
    if rule.discover and (rule.mode != "niche" or not rule.keyword.strip()):
        raise HTTPException(422, "keyword")
    rule.recipient = connect.config("smtp")["recipient"] if rule.email else ""
    try:
        times = upcoming(rule, now)
    except (ValueError, KeyError, OverflowError):
        raise HTTPException(422, "schedule") from None
    token = secrets.token_urlsafe()
    db.execute("DELETE FROM drafts WHERE expires<=?", (now,))
    db.execute("INSERT INTO drafts VALUES(?,?,?)", (token, rule.model_dump_json(), now + 600))
    return {
        "token": token,
        "rule": rule,
        "next": [datetime.fromtimestamp(t, ZoneInfo(rule.zone)).isoformat() for t in times],
    }


def confirm(db, token, now):
    draft = db.execute(
        "DELETE FROM drafts WHERE token=? AND expires>? RETURNING spec", (token, now)
    ).fetchone()
    if not draft:
        raise HTTPException(409, "expired")
    rule = Rule.model_validate_json(draft[0])
    check_group(db, rule)
    if rule.email and connect.config("smtp")["recipient"] != rule.recipient:
        raise HTTPException(409, "smtp")
    try:
        due = upcoming(rule, now)[0]
    except ValueError:
        raise HTTPException(409, "expired") from None
    if rule.edit_id is not None:
        key = rule.edit_id
        rule.edit_id = None
        if not db.execute(
            "UPDATE rules SET spec=?,due=?,enabled=1 WHERE id=?",
            (rule.model_dump_json(), due, key),
        ).rowcount:
            raise HTTPException(404, "missing")
        db.execute(
            "UPDATE runs SET state='cancelled' WHERE rule_id=? AND state IN ('running','retry','queued')",
            (key,),
        )
        return {"id": key}
    return {
        "id": db.execute("INSERT INTO rules(spec,due) VALUES(?,?)", (draft[0], due)).lastrowid
    }


def parse(text):
    text = text.lower().replace("ı", "i")
    clock = re.search(r"(\d{1,2})[.:](\d\d)", text)
    limit = re.search(r"(\d+(?:[.,]\d+)?)\s*[×x]", text)
    hours = re.search(r"(\d+)\s*(?:saat|hour)", text)
    if not (
        clock
        and limit
        and hours
        and ("her gün" in text or "daily" in text)
        and ("takip" in text or "watchlist" in text)
    ):
        raise HTTPException(422, "prompt")
    return Rule(
        name="Daily · " + limit[1] + "×",
        expression=f"{int(clock[2])} {int(clock[1])} * * *",
        threshold=float(limit[1].replace(",", ".")),
        hours=int(hours[1]),
        email="mail" in text or "posta" in text,
    )


def rules(db):
    return [
        dict(dict(r), spec=json.loads(r["spec"]))
        for r in db.execute("SELECT * FROM rules ORDER BY id DESC")
    ]


def claim(db, now):
    db.execute("BEGIN IMMEDIATE")
    for row in db.execute("SELECT * FROM rules WHERE enabled=1 AND due<=?", (now,)).fetchall():
        rule = Rule.model_validate_json(row["spec"])
        db.execute(
            "INSERT OR IGNORE INTO runs(rule_id,scheduled,state) VALUES(?,?,'queued')",
            (row["id"], row["due"]),
        )
        due = None if rule.schedule == "once" else upcoming(rule, now, 1)[0]
        db.execute("UPDATE rules SET due=? WHERE id=?", (due, row["id"]))
    db.execute(
        "UPDATE runs SET delivery='unknown' WHERE delivery='sending' AND lease<?", (now,)
    )
    return db.execute(
        """UPDATE runs SET state='running',lease=?,attempts=attempts+1 WHERE id=(
    SELECT r.id FROM runs r JOIN rules a ON r.rule_id=a.id WHERE a.enabled AND
    (r.state='queued' OR (r.state IN ('running','retry') AND r.lease<=?)) ORDER BY r.scheduled LIMIT 1)
    RETURNING *""",
        (now + 1800, now),
    ).fetchone()


def tick(api, now=None):
    now = now or int(time.time())
    with api.database() as db:
        run = claim(db, now)
        if not run:
            return
        rid = run["rule_id"]
        rule = Rule.model_validate_json(
            db.execute("SELECT spec FROM rules WHERE id=?", (rid,)).fetchone()[0]
        )
        ids = [
            r[0]
            for r in db.execute(
                "SELECT id FROM channels WHERE followed=1 AND (? IS NULL OR id IN (SELECT channel_id FROM group_channels WHERE group_id=?))",
                (rule.group_id, rule.group_id),
            )
        ]
    failed = 0
    live = []
    if rule.discover:
        try:
            live = collectors.search(rule.keyword, enrich=True)
        except Exception:
            failed += 1
    if rule.refresh:
        for cid in ids:
            if cid == "demo" or cid.startswith("csv-"):
                continue
            try:
                api.sync(cid)
            except HTTPException:
                failed += 1
    with api.database() as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute(
            "SELECT 1 FROM runs JOIN rules ON rules.id=runs.rule_id WHERE runs.id=? AND enabled AND attempts=? AND state='running'",
            (run["id"], run["attempts"]),
        ).fetchone():
            return
        if failed and run["attempts"] <= 3:
            db.execute(
                "UPDATE runs SET state='retry',lease=? WHERE id=?",
                (now + [60, 300, 900][run["attempts"] - 1], run["id"]),
            )
            return
        matches = []
        scanned = 0
        groups = [
            dict(name=v["channel"] or "YouTube", subscribers=v["subscribers"], videos=[v])
            for v in live
            if v.get("channel_id") not in ids
        ]
        for cid in ids:
            if not db.execute(
                "SELECT 1 FROM channels WHERE followed AND id=?", (cid,)
            ).fetchone():
                continue
            if (
                rule.group_id
                and not db.execute(
                    "SELECT 1 FROM group_channels WHERE group_id=? AND channel_id=?",
                    (rule.group_id, cid),
                ).fetchone()
            ):
                continue
            groups.append(api.report(db, cid))
        for c in groups:
            for v in c["videos"]:
                scanned += 1
                if not v["published"] or not 0 <= now - v["published"] <= rule.hours * 3600:
                    continue
                if rule.mode == "alert" and (
                    v["score"] is None or v["score"] < rule.threshold
                ):
                    continue
                if rule.mode == "niche" and (
                    c["subscribers"] is None
                    or c["subscribers"] > rule.max_subs
                    or v["views"] is None
                    or v["views"] < rule.min_views
                    or (
                        not v.get("channel")
                        and rule.keyword.casefold() not in v["title"].casefold()
                    )
                ):
                    continue
                title = c["name"] + " · " + v["title"]
                if rule.mode == "weekly":
                    matches.append(reports.line(dict(v, title=title)))
                elif db.execute(
                    "INSERT OR IGNORE INTO alerts(rule_id,video,title,score,created) VALUES(?,?,?,?,?)",
                    (rid, v["id"], title, v["score"], now),
                ).rowcount:
                    matches.append(reports.line(dict(v, title=title)))
        notify = bool(matches or rule.include_empty)
        if rule.mode == "weekly" and notify:
            db.execute(
                "INSERT INTO alerts(rule_id,title,created) VALUES(?,?,?)",
                (rid, rule.name + " · " + str(len(matches)), now),
            )
        sending = notify and rule.email
        db.execute(
            "UPDATE runs SET state=?,scanned=?,matches=?,delivery=?,result=? WHERE id=?",
            (
                "partial" if failed else "succeeded" if notify else "skipped",
                scanned,
                len(matches),
                "sending" if sending else "",
                json.dumps(matches),
                run["id"],
            ),
        )
    if sending:
        deliver(api, run["id"], rule, matches)


def deliver(api, run_id, rule, matches):
    try:
        attachment = reports.pdf(rule.name, matches) if rule.mode == "weekly" else None
        connect.mail(rule.name, matches or ["0"], attachment, rule.recipient)
        status = "sent"
    except (OSError, HTTPException, ValueError) as exc:
        status = "unknown" if isinstance(exc, TimeoutError) else "failed"
    with api.database() as db:
        db.execute("UPDATE runs SET delivery=? WHERE id=?", (status, run_id))

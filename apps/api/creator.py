"""Small, isolated discovery sample. Never auto-follow channels."""

import json
import re
import secrets
import time
from collections import Counter
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel, Field, model_validator

from packages import collectors, insights, tenancy

router = APIRouter(prefix="/api/v1/creator")


class Goal(BaseModel):
    keywords: str = Field(default="", max_length=160)
    examples: str = Field(default="", max_length=300)
    lang: Literal["tr", "en"] = "tr"

    @model_validator(mode="after")
    def clean(self):
        terms = list(dict.fromkeys(x.strip() for x in self.keywords.split(",") if x.strip()))
        examples = list(
            dict.fromkeys(x.strip() for x in self.examples.split(",") if x.strip())
        )
        if len(terms) > 5 or len(examples) > 3 or not (terms or examples):
            raise ValueError("goal")
        for value in examples:
            collectors.normalize(value)
        self.keywords = ", ".join(terms)
        self.examples = ", ".join(examples)
        return self


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS creator_plan(
    id INTEGER PRIMARY KEY CHECK(id=1), goal TEXT, revision TEXT, started INTEGER, result TEXT)""")


def discover(goal):
    groups = {}
    failed = []
    for example in goal.examples.split(", ") if goal.examples else []:
        try:
            cid, name, _, _, videos = collectors.collect(
                collectors.normalize(example), limit=12, lang=goal.lang
            )
            groups[cid] = {
                "id": cid,
                "name": name,
                "example": True,
                "videos": [dict(id=v[0], title=v[1], views=v[5]) for v in videos],
            }
        except Exception:
            failed.append(example)
    query = goal.keywords.replace(", ", " ")
    if not query and groups:
        terms = Counter()
        for group in groups.values():
            for video in group["videos"]:
                tokens = re.findall(r"[^\W\d_]{4,}", video["title"].lower().replace("̇", ""))
                terms.update(dict.fromkeys((t for t in tokens if t not in insights.STOP), 1))
        query = " ".join(t for t, n in terms.most_common(3))[:160]
    if query:
        try:
            for v in collectors.search(query, lang=goal.lang):
                cid = v["channel_id"]
                if (
                    not cid
                    or not v["title"]
                    or not v["channel"]
                    or groups.get(cid, {}).get("example")
                ):
                    continue
                group = groups.setdefault(
                    cid, dict(id=cid, name=v["channel"], example=False, videos=[])
                )
                if not any(item["id"] == v["id"] for item in group["videos"]):
                    group["videos"].append({k: v[k] for k in ("id", "title", "views")})
        except Exception:
            failed.append(query)

    def rank(group):
        return (
            group["example"],
            max(v["views"] if v["views"] is not None else -1 for v in group["videos"]),
        )

    return dict(
        query=query, groups=sorted(groups.values(), key=rank, reverse=True)[:6], failed=failed
    )


def research(api, owner, revision, goal):
    result = discover(goal)
    with tenancy.workspace(owner), api.database() as db:
        db.execute(
            "UPDATE creator_plan SET result=? WHERE revision=?", (json.dumps(result), revision)
        )


@router.get("")
def get_plan(request: Request):
    with request.app.state.api.database() as db:
        init(db)
        row = db.execute("SELECT * FROM creator_plan").fetchone()
    if not row:
        return None
    return dict(
        goal=json.loads(row["goal"]),
        started=row["started"],
        pending=not row["result"] and time.time() - row["started"] < 180,
        result=json.loads(row["result"]) if row["result"] else None,
    )


@router.put("")
def save_plan(body: Goal, request: Request, background: BackgroundTasks):
    api = request.app.state.api
    revision = secrets.token_hex(16)
    now = int(time.time())
    with api.database() as db:
        init(db)
        db.execute("BEGIN IMMEDIATE")
        previous = db.execute("SELECT started FROM creator_plan").fetchone()
        if previous and now - previous[0] < 15:
            raise HTTPException(429, "rateLimit")
        db.execute(
            "INSERT OR REPLACE INTO creator_plan VALUES(1,?,?,?,NULL)",
            (body.model_dump_json(), revision, now),
        )
    background.add_task(research, api, tenancy.current.get(), revision, body)
    return dict(goal=body, started=now, pending=True, result=None)


@router.delete("")
def forget(request: Request):
    with request.app.state.api.database() as db:
        init(db)
        db.execute("DELETE FROM creator_plan")
    return None

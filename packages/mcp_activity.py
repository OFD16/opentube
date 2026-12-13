"""Local MCP session metadata, independent of workspace backups and tool payloads."""

import logging
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from functools import wraps

import anyio

from packages import tenancy

log = logging.getLogger(__name__)
HEARTBEAT = 10
STALE = 45
RETENTION = 7 * 86400


@contextmanager
def database(folder):
    root = tenancy.scoped(folder)
    root.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(root / "mcp-activity.db", timeout=2)) as db:
        db.row_factory = sqlite3.Row
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS clients (
                id TEXT PRIMARY KEY, name TEXT, version TEXT, transport TEXT, scopes TEXT,
                started INTEGER, seen INTEGER, heartbeat INTEGER, ended INTEGER, tool TEXT, calls INTEGER
            )""")
            yield db


def cleanup(db, now):
    db.execute(
        "UPDATE clients SET ended=heartbeat WHERE ended IS NULL AND heartbeat<?",
        (now - STALE,),
    )
    db.execute("DELETE FROM clients WHERE ended<?", (now - RETENTION,))
    db.execute("""DELETE FROM clients WHERE id IN (
        SELECT id FROM clients WHERE ended IS NOT NULL ORDER BY ended DESC LIMIT -1 OFFSET 100)""")


def overview(folder):
    if tenancy.hosted():
        return {"supported": False, "sessions": []}
    with database(folder) as db:
        now = int(time.time())
        cleanup(db, now)
        rows = db.execute("""SELECT id,name,version,transport,scopes,started,seen,ended,tool,calls
        FROM clients ORDER BY ended IS NULL DESC,seen DESC,rowid DESC""")
        return {"supported": True, "sessions": [dict(row) for row in rows]}


def clear(folder):
    if not tenancy.hosted():
        with database(folder) as db:
            cleanup(db, int(time.time()))
            db.execute("DELETE FROM clients WHERE ended IS NOT NULL")
    return {"ok": True}


def clean(value):
    if not isinstance(value, str):
        return ""
    return "".join(c for c in value if c.isprintable()).strip()[:80]


class Observer:
    """Pass SDK messages through unchanged, remembering just the session identity and tool name."""

    def __init__(self, stream, folder, transport, scopes):
        self.stream = stream
        self.folder = folder
        self.transport = transport
        self.scopes = scopes
        self.key = secrets.token_hex(12)
        self.client = None
        self.started = False

    async def __aenter__(self):
        await self.stream.__aenter__()
        return self

    async def __aexit__(self, *exc):
        return await self.stream.__aexit__(*exc)

    async def __aiter__(self):
        async for message in self.stream:
            packet = getattr(getattr(message, "message", None), "root", None)
            method = getattr(packet, "method", None)
            params = getattr(packet, "params", None) or {}
            if method == "initialize" and isinstance(params, dict) and not self.started:
                info = params.get("clientInfo")
                if isinstance(info, dict):
                    self.client = (clean(info.get("name")), clean(info.get("version")))
            elif method == "notifications/initialized" and self.client and not self.started:
                self.started = True
                await self.record("start")
            elif self.started and method:
                name = (
                    clean(params.get("name"))
                    if method == "tools/call" and isinstance(params, dict)
                    else ""
                )
                await self.record("activity", name)
            yield message

    def write(self, event, tool):
        now = int(time.time())
        with database(self.folder) as db:
            if event == "start":
                cleanup(db, now)
                db.execute(
                    "INSERT INTO clients VALUES(?,?,?,?,?,?,?,?,NULL,'',0)",
                    (self.key, *self.client, self.transport, self.scopes, now, now, now),
                )
            elif event == "end":
                db.execute("UPDATE clients SET ended=? WHERE id=?", (now, self.key))
            elif event == "activity":
                db.execute(
                    """UPDATE clients SET seen=?,heartbeat=?,ended=NULL,
                    tool=CASE WHEN ?='' THEN tool ELSE ? END,calls=calls+? WHERE id=?""",
                    (now, now, tool, tool, int(bool(tool)), self.key),
                )
            else:
                db.execute(
                    "UPDATE clients SET heartbeat=?,ended=NULL WHERE id=?", (now, self.key)
                )

    async def record(self, event, tool=""):
        try:
            await anyio.to_thread.run_sync(self.write, event, tool)
        except (OSError, sqlite3.Error, RuntimeError):
            log.warning("MCP presence update unavailable")

    async def heartbeat(self):
        while True:
            await anyio.sleep(HEARTBEAT)
            if self.started:
                await self.record("heartbeat")


def instrument(server, folder, scopes):
    # One low-level SDK run per stdio or Streamable HTTP session. Direct calls from
    # the dashboard do not open a transport, so they never appear as external clients.
    sdk = server._mcp_server
    run = sdk.run

    @wraps(run)
    async def observed(read_stream, *args, **kwargs):
        transport = "http" if server._session_manager is not None else "stdio"
        observer = Observer(read_stream, folder, transport, scopes)
        try:
            async with anyio.create_task_group() as group:
                group.start_soon(observer.heartbeat)
                try:
                    await run(observer, *args, **kwargs)
                finally:
                    group.cancel_scope.cancel()
        finally:
            if observer.started:
                with anyio.CancelScope(shield=True):
                    await observer.record("end")

    sdk.run = observed

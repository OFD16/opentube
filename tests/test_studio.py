import asyncio
import json
import os
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from email import message_from_bytes, policy
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
from zoneinfo import ZoneInfo

import httpx
import imageio_ffmpeg
import pytest
from aiosmtpd.controller import Controller
from fastapi.testclient import TestClient
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image
from pypdf import PdfReader

from apps import mcp_server
from apps.api import main, studio
from packages import collectors, media
from packages import workflow as wf


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENTUBE_VAULT", str(tmp_path / "vault"))
    monkeypatch.setattr(main, "folder", tmp_path)
    return TestClient(main.app, base_url="http://testserver/api/v1/")


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_daily_mail(client, monkeypatch, tmp_path):
    class Catch:
        messages = []

        async def handle_DATA(self, server, session, envelope):
            self.messages.append(message_from_bytes(envelope.content, policy=policy.default))
            return "250 OK"

    catch = Catch()
    p = port()
    server = Controller(catch, hostname="127.0.0.1", port=p)
    server.start()
    now = int(time.time())
    zone = ZoneInfo("Europe/Istanbul")
    clock = int(
        datetime.fromtimestamp(now, zone)
        .replace(hour=8, minute=59, second=0, microsecond=0)
        .timestamp()
    )
    monkeypatch.setattr(studio, "now", lambda: clock)
    try:
        spec = {
            "kind": "smtp",
            "host": "127.0.0.1",
            "port": p,
            "security": "local",
            "secret": "private-key",
            "sender": "a@example.org",
            "recipient": "b@example.org",
        }
        assert "private-key" not in client.put("settings", json=spec).text
        assert "private-key" not in client.get("settings/smtp").text
        assert "private-key" not in client.put("settings", json=dict(spec, port=-1)).text
        assert client.post("settings/smtp/test").is_success
        assert len(catch.messages) == 0
        assert client.post("settings/smtp/test?send=true").is_success
        assert len(catch.messages) == 1
        cid = "UC" + "z" * 22
        fixture = (
            cid,
            "Test",
            "@test",
            1000,
            [
                (f"abcdefghij{i}", str(i), clock - 3600, 50, "video", v)
                for i, v in enumerate([50000, 8000, 9000, 10000, 11000, 12000])
            ],
        )
        monkeypatch.setattr(collectors, "collect", lambda url, *args: fixture)
        with main.database() as db:
            main.save(db, fixture)
        client.put("channels/" + cid + "/watch", json={"followed": True})
        draft = client.post(
            "chat/messages",
            json={
                "text": "Her gün saat 09.00'da takip listemde son 24 saatte yayımlanmış 5× üzerindeki videoları bul ve bana mail at.",
                "draft": True,
            },
        ).json()
        assert (
            draft["rule"]["threshold"] == 5 and draft["rule"]["recipient"] == spec["recipient"]
        )
        assert len(draft["next"]) == 3 and "09:00:00" in draft["next"][0]
        assert client.get("automations").json()["rules"] == []
        path = "automations/confirm/" + draft["token"]
        assert client.post(path).is_success
        assert client.post(path).status_code == 409
        wf.tick(main, clock)
        assert not client.get("automations").json()["runs"]
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda _: wf.tick(main, clock + 60), range(2)))
        result = client.get("automations").json()
        assert len(result["runs"]) == len(result["alerts"]) == 1
        assert result["runs"][0]["delivery"] == "sent"
        assert (
            len(catch.messages) == 2
            and "https://youtu.be/abcdefghij0"
            in catch.messages[-1].get_body(("plain",)).get_content()
        )
        wf.tick(main, clock + 86460)
        assert len(catch.messages) == 2
        assert client.post("automations/1/pause").is_success
        wf.tick(main, clock + 172860)
        assert len(client.get("automations").json()["runs"]) == 2
    finally:
        server.stop()
    assert client.post("settings/smtp/test").status_code == 502


def test_dst():
    zone = ZoneInfo("America/New_York")

    def next_times(start, expression):
        return [
            datetime.fromtimestamp(t, zone).isoformat()
            for t in wf.upcoming(
                wf.Rule(name="DST", zone=zone.key, expression=expression),
                int(start.timestamp()),
            )
        ]

    assert next_times(datetime(2026, 3, 8, tzinfo=zone), "30 2 * * *")[0].startswith(
        "2026-03-09"
    )
    assert next_times(datetime(2026, 11, 1, tzinfo=zone), "30 1 * * *")[1].startswith(
        "2026-11-02"
    )


def test_jobs(client, monkeypatch):
    body = {"query": "@NASA"}
    key = client.post("jobs", json=body).json()["job_id"]
    assert client.post("jobs", json=body).json()["job_id"] == key
    assert client.delete("jobs/" + key).json()["cancelled"]
    key = client.post("jobs", json=body).json()["job_id"]
    monkeypatch.setattr(collectors, "collect", lambda *args: collectors.sample())
    with main.database() as db:
        row = db.execute(
            "UPDATE jobs SET status='running' WHERE id=? RETURNING *", (key,)
        ).fetchone()
    studio.process(main, row)
    assert client.get("jobs/" + key).json()["status"] == "succeeded"
    assert client.put("collections/sample0?label=Travel").is_success
    assert any(v["label"] == "Travel" for v in client.get("discover").json())


def test_reports(client):
    res = client.get("reports/demo")
    pdf = PdfReader(BytesIO(res.content))
    assert "Kuzey ışıklarının peşinde" in pdf.pages[0].extract_text()
    assert client.get("videos/sample0/comments").json()["questions"] == 2
    assert client.get("videos/sample0/transcript").json()["cta"]
    assert (
        client.post("automations/preview", json={"name": "a", "email": True}).status_code
        == 409
    )


def test_media(client, tmp_path):
    buf = BytesIO()
    Image.new("RGB", (20, 20), "red").save(buf, "PNG")
    assert client.post("media", files={"file": ("a.png", buf.getvalue())}).json()[
        "colors"
    ] == ["#ff0000"]
    assert (
        media.analyze("a.vtt", b"WEBVTT\n\n00:00.000 --> 00:01.000\nHello there")["words"] == 2
    )
    video = tmp_path / "test.mp4"
    subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=black:s=160x90:d=1",
            "-f",
            "lavfi",
            "-i",
            "color=white:s=160x90:d=1",
            "-filter_complex",
            "[0:v][1:v]concat=n=2:v=1:a=0",
            "-c:v",
            "mpeg4",
            str(video),
        ],
        check=True,
    )
    assert media.analyze("clip.mp4", video.read_bytes())["scenes"] == 2


def test_ai(client):
    class Model(BaseHTTPRequestHandler):
        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert data["model"] == "fixture"
            self.send_response(200)
            self.end_headers()
            result = {"message": {"content": "fixture answer"}}
            self.wfile.write(
                json.dumps(
                    result if self.path == "/api/chat" else {"choices": [result]}
                ).encode()
            )

    server = HTTPServer(("127.0.0.1", 0), Model)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    client.put("channels/demo/watch", json={"followed": True})
    query = {"text": "test", "cid": "demo"}
    assert client.post("chat/messages", json=query).status_code == 409
    try:
        for engine in ("ollama", "openai"):
            cfg = {
                "kind": "ai",
                "engine": engine,
                "endpoint": "http://127.0.0.1:" + str(server.server_port),
                "model": "fixture",
            }
            assert client.put("settings", json=cfg).is_success
            assert client.post("chat/messages", json=query).json()["reply"] == "fixture answer"
    finally:
        server.shutdown()
        server.server_close()
    assert len(client.get("chat/demo").json()) == 2
    assert client.post("chat/messages", json=query).status_code == 502


def test_mcp(client, tmp_path):
    client.put("channels/demo/watch", json={"followed": True})
    draft = client.post("automations/preview", json={"name": "test"}).json()
    client.post("automations/confirm/" + draft["token"])

    async def verify():
        env = {**os.environ, "DATA_DIR": str(tmp_path), "OPENTUBE_MCP_WRITE": "0"}
        async with stdio_client(
            StdioServerParameters(
                command=sys.executable, args=["-m", "apps.mcp_server"], env=env
            )
        ) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                assert "pause_automation" not in [
                    t.name for t in (await session.list_tools()).tools
                ]
                data = await session.call_tool("detect_outliers", {"channel_id": "demo"})
                assert "8.5" in str(data.content)
                active = client.get("mcp/sessions").json()["sessions"][0]
                assert active["transport"] == "stdio" and active["ended"] is None
                assert active["tool"] == "detect_outliers" and active["calls"] == 1
                assert active["scopes"] == "read" and active["name"]
        server = mcp_server.build(True)
        await server.call_tool("pause_automation", {"rule_id": 1})
        app = mcp_server.http(server, "x" * 40)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://localhost:3030"
        ) as http:
            assert (await http.post("/mcp")).status_code == 401
            async with server.session_manager.run():
                headers = {
                    "Authorization": "Bearer " + "x" * 40,
                    "Accept": "application/json, text/event-stream",
                }
                init = await http.post(
                    "/mcp",
                    headers=headers,
                    json={
                        "jsonrpc": "2.0",
                        "method": "initialize",
                        "id": 0,
                        "params": {
                            "protocolVersion": "2025-03-26",
                            "capabilities": {},
                            "clientInfo": {"name": "OpenTube test", "version": "1.2"},
                        },
                    },
                )
                init.raise_for_status()
                headers["Mcp-Session-Id"] = init.headers["mcp-session-id"]
                await http.post(
                    "/mcp",
                    headers=headers,
                    json={"jsonrpc": "2.0", "method": "notifications/initialized"},
                )
                res = await http.post(
                    "/mcp",
                    headers=headers,
                    json={"jsonrpc": "2.0", "method": "tools/list", "id": 1},
                )
                assert "list_automations" in res.text
                client.delete("mcp/sessions/history").raise_for_status()
                rows = client.get("mcp/sessions").json()["sessions"]
                assert len(rows) == 1 and rows[0]["transport"] == "http"
                assert rows[0]["name"] == "OpenTube test" and rows[0]["version"] == "1.2"
                assert rows[0]["scopes"] == "read,write"
                assert headers["Mcp-Session-Id"] not in str(rows)
                assert (await http.delete("/mcp", headers=headers)).is_success

    asyncio.run(verify())
    closed = client.get("mcp/sessions").json()["sessions"]
    assert len(closed) == 1 and closed[0]["ended"]
    assert client.get("automations").json()["rules"][0]["enabled"]
    proposal = client.get("approvals").json()[0]
    assert client.post("approvals/" + proposal["token"] + "?accept=true").is_success
    assert not client.get("automations").json()["rules"][0]["enabled"]


def test_hosting(tmp_path, monkeypatch):
    import sqlite3
    from decimal import Decimal
    from uuid import uuid4

    from packages.hosting import Cost, Principal, WorkspaceStorage, estimate

    owner = Principal(uuid4(), uuid4())
    viewer = Principal(uuid4(), owner.workspace)
    other = Principal(owner.user, uuid4())

    class Access:
        def role(self, p):
            return {owner: "owner", viewer: "viewer"}.get(p)

        def active(self, w):
            return self.payment

        payment = True

    auth = Access()
    store = WorkspaceStorage(tmp_path, auth, auth)
    folder = tmp_path / owner.workspace.hex
    monkeypatch.setattr(main, "folder", folder)
    with main.database() as db:
        main.save(db, collectors.sample())
    with store.connect(viewer) as db:
        assert db.execute("SELECT count(*) FROM videos").fetchone()[0] == 18
        with pytest.raises(sqlite3.OperationalError):
            db.execute("DELETE FROM videos")
    with pytest.raises(PermissionError), store.connect(other):
        pass
    key = uuid4()
    with pytest.raises(PermissionError):
        store.backup(viewer, key)
    store.backup(owner, key)
    (folder / "opentube.db").rename(folder / "old.db")
    store.restore(owner, key)
    with store.connect(owner) as db:
        assert db.execute("SELECT count(*) FROM videos").fetchone()[0] == 18
    auth.payment = False
    with pytest.raises(PermissionError), store.connect(owner):
        pass
    assert estimate([Cost("hour", Decimal(100), Decimal("0.05"))], 10) == Decimal("0.5")


def test_import(client):
    from pathlib import Path

    raw = Path("apps/web/public/template.csv").read_bytes()
    for i in range(2):
        result = client.post("import", files={"file": ("a.csv", raw)}).json()
        assert len(result["videos"]) == 2 and len(result["videos"][0]["points"]) == i + 1
    assert (
        client.post(
            "import", files={"file": ("a.csv", raw.replace(b"8000", b"-1"))}
        ).status_code
        == 422
    )
    assert len(client.get("discover").json()) == 2


def test_profile_isolation(client):
    base = {
        "kind": "ai",
        "engine": "ollama",
        "endpoint": "http://127.0.0.1:11434",
        "model": "one",
        "secret": "hidden",
    }
    assert client.put("settings?slot=2", json=base).is_success
    assert not client.get("settings/ai").json()["hasSecret"]
    assert "hidden" not in client.get("providers").text
    assert client.get("providers").json()[0]["slot"] == 2
    assert not client.put(
        "settings?slot=2", json=dict(base, endpoint="https://example.org", secret="")
    ).json()["hasSecret"]
    assert client.delete("settings/ai?slot=2").is_success
    assert client.get("providers").json() == []


def test_sleep_and_repeat(client):
    client.put("channels/demo/watch", json={"followed": True})
    now = int(time.time())
    with main.database() as db:
        spec = wf.Rule(name="test", hours=2000, schedule="interval", expression="60")
        wf.confirm(db, wf.preview(db, spec, now)["token"], now)
    wf.tick(main, now + 7200)
    wf.tick(main, now + 7201)
    assert len(client.get("automations").json()["runs"]) == 1
    wf.tick(main, now + 10800)
    data = client.get("automations").json()
    assert len(data["runs"]) == 2 and len(data["alerts"]) == 1
    assert data["runs"][0]["state"] == "skipped"
    assert client.get("runs/1/pdf").content.startswith(b"%PDF")
    assert client.post("automations/1/delete").is_success
    assert not client.get("automations").json()["alerts"]


def test_niche_and_edit(client, monkeypatch):
    stamp = int(time.time())
    row = dict(
        id="abcdefghijk",
        channel_id="UC" + "y" * 22,
        channel="Small",
        title="space",
        views=10000,
        subscribers=500,
        published=stamp - 500,
        score=None,
    )
    monkeypatch.setattr(
        collectors,
        "search",
        lambda query, enrich, lang="tr": [row, dict(row, id="x", subscribers=None)],
    )
    spec = dict(
        name="Small",
        mode="niche",
        keyword="space",
        discover=True,
        schedule="interval",
        expression="360",
    )
    draft = client.post("automations/preview", json=spec).json()
    assert client.post("automations/confirm/" + draft["token"]).is_success
    wf.tick(main, stamp + 21605)
    result = client.get("automations").json()
    assert len(result["alerts"]) == 1 and result["runs"][0]["scanned"] == 2
    assert client.get("notifications").json()["unread"] == 1
    client.put("notifications/read")
    assert client.get("notifications").json()["unread"] == 0
    edit = client.post(
        "automations/preview", json=dict(spec, edit_id=1, name="Changed")
    ).json()
    assert client.get("automations").json()["rules"][0]["spec"]["name"] == "Small"
    client.post("automations/confirm/" + edit["token"])
    assert len(client.get("automations").json()["rules"]) == 1
    assert client.get("automations").json()["rules"][0]["spec"]["name"] == "Changed"


def test_engagement():
    for invalid in (
        {},
        {"view_count": 0, "like_count": 1, "comment_count": 0},
        {"view_count": 40, "like_count": 1},
    ):
        assert media.metrics(invalid)["engagement"] is None
    assert (
        media.metrics({"view_count": 200, "like_count": 8, "comment_count": 2})["engagement"]
        == 5
    )


def test_migration_preserves_v1(tmp_path, monkeypatch):
    import sqlite3
    from pathlib import Path

    db = sqlite3.connect(tmp_path / "opentube.db")
    db.executescript(Path("apps/api/001.sql").read_text())
    main.save(db, collectors.sample())
    db.commit()
    db.close()
    monkeypatch.setattr(main, "folder", tmp_path)
    with main.database() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 6
        assert len(main.report(db, "demo")["videos"]) == 18
        assert not wf.rules(db)


def test_recipient_change_blocks_draft(client):
    cfg = {
        "kind": "smtp",
        "host": "localhost",
        "port": 1025,
        "security": "local",
        "sender": "a@example.org",
        "recipient": "b@example.org",
    }
    client.put("settings", json=cfg)
    token = client.post("automations/preview", json={"name": "a", "email": True}).json()[
        "token"
    ]
    client.put("settings", json=dict(cfg, recipient="other@example.org"))
    assert client.post("automations/confirm/" + token).status_code == 409


def test_untrusted_origin(client):
    assert (
        client.post(
            "jobs", json={"query": "@NASA"}, headers={"origin": "https://example.org"}
        ).status_code
        == 403
    )


def test_download_backup(client, tmp_path):
    import sqlite3
    from contextlib import closing

    token = client.post("automations/preview", json={"name": "test"}).json()["token"]
    client.post("automations/confirm/" + token)
    draft = client.post("automations/preview", json={"name": "pending"}).json()["token"]
    result = client.post("storage/backup")
    assert result.status_code == 200 and draft.encode() not in result.content
    target = tmp_path / "download.db"
    target.write_bytes(result.content)
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert db.execute("SELECT enabled FROM rules").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM drafts").fetchone() == (0,)
    assert client.get("automations").json()["rules"][0]["enabled"] == 1


def test_speech_segmentation(monkeypatch, tmp_path):
    import sys
    from types import SimpleNamespace

    class FakeModel:
        def __init__(self, directory, **opts):
            assert opts["local_files_only"] and opts["device"] == "cpu"

        def transcribe(self, file, **opts):
            return iter(
                [SimpleNamespace(start=2, end=4, text="Hello world")]
            ), SimpleNamespace(language="en", duration=6)

    monkeypatch.setattr(media, "capabilities", lambda: {"speech": True})
    monkeypatch.setenv("OPENTUBE_WHISPER_DIR", str(tmp_path))
    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=FakeModel))
    import wave

    with wave.open(str(tmp_path / "test.wav"), "wb") as stream:
        stream.setparams((1, 2, 16000, 0, "NONE", ""))
        stream.writeframes(bytes(32000))
    result = media.speech_data(tmp_path / "test.wav")
    assert result["wpm"] == 20 and result["items"][0]["start"] == 2


def test_media_without_optional_dependencies(client, monkeypatch):
    monkeypatch.delenv("OPENTUBE_WHISPER_DIR", raising=False)
    monkeypatch.setattr(media.shutil, "which", lambda name: None)
    assert client.get("media/capabilities").json() == {"ocr": False, "speech": False}
    img = BytesIO()
    Image.new("RGB", (20, 20), "blue").save(img, "PNG")
    result = media.palette(img.getvalue())
    assert result["ocr"] is None and result["colors"] == ["#0000ff"]


def test_weekly_pdf_delivery(client):
    deliveries = []

    class Receiver:
        async def handle_DATA(self, server, session, envelope):
            deliveries.append(message_from_bytes(envelope.content, policy=policy.default))
            return "250 OK"

    p = port()
    smtp = Controller(Receiver(), hostname="127.0.0.1", port=p)
    smtp.start()
    try:
        config = dict(
            kind="smtp",
            host="127.0.0.1",
            port=p,
            security="local",
            sender="team@example.org",
            recipient="demo@example.org",
        )
        assert client.put("settings", json=config).is_success
        client.put("channels/demo/watch", json={"followed": True})
        spec = dict(
            name="Haftalık özet", mode="weekly", expression="0 9 * * 1", hours=2000, email=True
        )
        draft = client.post("automations/preview", json=spec).json()
        due = datetime.fromisoformat(draft["next"][0])
        assert due.weekday() == 0 and due.hour == 9
        client.post("automations/confirm/" + draft["token"]).raise_for_status()
        wf.tick(main, int(due.timestamp()))
        assert len(deliveries) == 1
        message = deliveries[0]
        assert message.get_body(("plain",)) and message.get_body(("html",))
        pdf = next(message.iter_attachments()).get_payload(decode=True)
        assert "Kuzey ışıklarının peşinde" in PdfReader(BytesIO(pdf)).pages[0].extract_text()
    finally:
        smtp.stop()


def test_group_scope(client):
    cid = client.post(
        "import", files={"file": ("channel.csv", b"channel,id,title,views\nOther,1,One,3\n")}
    ).json()["id"]
    client.put("channels/demo/watch", json={"followed": True})
    key = client.post("watchlists", json={"name": "Team"}).json()["id"]
    path = f"watchlists/{key}"
    assert client.put(path, json={"ids": [cid, "invalid"], "add": True}).status_code == 404
    assert not client.get("watchlists").json()[0]["ids"]
    assert client.put(path, json={"ids": [cid], "add": True}).is_success
    assert client.get("watchlists").json()[0]["ids"] == [cid]
    draft = client.post(
        "automations/preview",
        json={"group_id": key, "name": "test", "hours": 2000, "refresh": False},
    ).json()
    client.post("automations/confirm/" + draft["token"]).raise_for_status()
    client.post("automations/1/run").raise_for_status()
    wf.tick(main)
    run = client.get("automations").json()["runs"][0]
    assert run["scanned"] == 1 and run["matches"] == 0
    assert client.delete(path).status_code == 409
    client.put(f"channels/{cid}/watch", json={"followed": False})
    assert not client.get("watchlists").json()[0]["ids"]
    client.post("automations/1/delete")
    assert client.delete(path).is_success


def test_mcp_capability_limits(client):
    client.put("channels/demo/watch", json={"followed": True})
    draft = client.post("automations/preview", json={"name": "Test"}).json()
    client.post("automations/confirm/" + draft["token"])

    async def verify():
        server = mcp_server.build(True)
        names = {tool.name for tool in await server.list_tools()}
        assert "delete_automation" not in names and "track_channel" in names
        assert "delete_automation" in {
            tool.name for tool in await mcp_server.build(True, allow_delete=True).list_tools()
        }
        assert "sample2" in str(await server.call_tool("export_csv", {"channel_id": "demo"}))
        assert "application/pdf" in str(
            await server.call_tool("export_pdf", {"channel_id": "demo"})
        )
        await server.call_tool("pause_automation", {"rule_id": 1})
        await server.call_tool("track_channel", {"channel_id": "demo", "follow": False})

    asyncio.run(verify())
    rows = {row["action"]: row["token"] for row in client.get("approvals").json()}
    edit = client.post(
        "automations/preview", json={"name": "Replacement", "edit_id": 1}
    ).json()
    client.post("automations/confirm/" + edit["token"])
    assert client.post("approvals/" + rows["pause"] + "?accept=true").status_code == 409
    assert client.get("channels").json()[0]["followed"]
    client.post("approvals/" + rows["track"] + "?accept=true").raise_for_status()
    assert not client.get("channels").json()[0]["followed"]


def test_model_draft_approval(client, monkeypatch):
    from packages import connect

    body = {
        "text": "Her sabah dokuzda son bir günde beş katı geçenleri göster",
        "model_draft": True,
    }
    output = dict(hour=9, minute=0, hours=24, threshold=5, email=False, zone="Europe/Istanbul")

    def model(question, context, slot, instruction):
        assert context == {} and "JSON" in instruction
        return json.dumps(output)

    monkeypatch.setattr(connect, "answer", model)
    draft = client.post("chat/messages", json=body).json()
    assert draft["rule"]["expression"] == "0 9 * * *"
    assert not client.get("automations").json()["rules"]
    output["edit_id"] = 1
    assert client.post("chat/messages", json=body).status_code == 422
    assert not client.get("automations").json()["rules"]
    client.post("automations/confirm/" + draft["token"]).raise_for_status()
    assert len(client.get("automations").json()["rules"]) == 1


def test_grounded_insights(client, monkeypatch):
    body = dict(
        kind="comments",
        lang="tr",
        items=[
            {"text": "Harika mikrofon!"},
            {"text": "Mikrofon çalışmıyor, lütfen anlatır mısın?"},
        ],
    )
    sample = client.post("comments/analyze", json=body).json()
    assert sample["counts"] == dict(question=1, request=1, complaint=1, negative=1, positive=1)
    assert sample["topics"][0]["sources"] == [1, 2]
    answer = {
        "insights": [{"finding": "Sound", "suggestion": "Explain setup", "sources": [2]}]
    }

    def respond(question, context, slot, instruction):
        assert "untrusted" in instruction and context[1]["id"] == 2
        return json.dumps(answer)

    monkeypatch.setattr(studio.connect, "answer", respond)
    for kind in ("comments", "transcript", "strategy"):
        assert client.post("insights", json=dict(body, kind=kind)).json() == answer
    for invalid in (0, 3, True, "1"):
        answer["insights"][0]["sources"] = [invalid]
        assert client.post("insights", json=body).status_code == 422
    assert (
        client.post("insights", json=dict(body, items=body["items"] * 51)).status_code == 422
    )


def test_report_approval(client, monkeypatch):
    client.put("channels/demo/watch", json={"followed": True}).raise_for_status()
    sent = []
    monkeypatch.setattr(
        studio.connect, "config", lambda key: {"recipient": "reader@example.org"}
    )
    monkeypatch.setattr(studio.connect, "mail", lambda *args: sent.append(args))

    async def run():
        assert "send_report" not in {t.name for t in await mcp_server.build(True).list_tools()}
        mcp = mcp_server.build(True, allow_delivery=True)
        await mcp.call_tool("send_report", {"channel_id": "demo"})

    asyncio.run(run())
    assert not sent
    item = client.get("approvals").json()[0]
    assert item["action"] == "send_report"
    url = "approvals/" + item["token"] + "?accept=true"
    client.post(url).raise_for_status()
    assert client.post(url).status_code == 404
    assert (
        len(sent) == 1
        and sent[0][-1] == "reader@example.org"
        and sent[0][2].startswith(b"%PDF")
    )


def test_mcp_session_expiry_and_history(client, tmp_path, monkeypatch):
    from packages import mcp_activity

    clock = int(time.time())
    with mcp_activity.database(tmp_path) as db:
        for key, age in (("fresh", 0), ("stale", 60), ("old", 8 * 86400)):
            stamp = clock - age
            db.execute(
                "INSERT INTO clients VALUES(?,?,?,?,?,?,?,?,NULL,'',0)",
                (key, key, "1", "stdio", "read", stamp, stamp, stamp),
            )
    rows = client.get("mcp/sessions").json()["sessions"]
    assert [r["name"] for r in rows] == ["fresh", "stale"]
    assert rows[0]["ended"] is None and rows[1]["ended"] == clock - 60
    client.delete("mcp/sessions/history").raise_for_status()
    assert len(client.get("mcp/sessions").json()["sessions"]) == 1
    monkeypatch.setenv("OPENTUBE_ACCOUNTS", "1")
    assert mcp_activity.overview(tmp_path) == {"supported": False, "sessions": []}


def test_multilingual_captions(client, monkeypatch):
    from types import SimpleNamespace as Row

    class Track:
        def __init__(self, code, auto=False):
            self.language_code = self.language = code
            self.is_generated = auto
            self.translation_languages = [Row(language_code="tr", language="Türkçe")]

        def fetch(self):
            return [
                Row(start=i, text="Soru nedir?" if self.language == "tr" else "Bonjour monde")
                for i in range(2001)
            ]

        def translate(self, code):
            assert code == "tr"
            return Track(code)

    tracks = [Track("fr", True), Track("de")]
    monkeypatch.setattr(media, "YouTubeTranscriptApi", lambda: Row(list=lambda vid: tracks))
    path = "videos/abcdefghij0/transcript"
    out = client.get(path).json()
    assert out["source"] == "manual:de" and len(out["tracks"]) == 2
    assert len(out["items"]) == 2000 and out["truncated"]
    assert out["targets"][0]["code"] == "tr"
    translated = client.get(path, params={"source": "auto:fr", "target": "tr"}).json()
    assert translated["language"] == "tr" and translated["questions"] == 2000
    assert translated["items"][1] == {"start": 1, "text": "Soru nedir?"}
    for params in [{"source": "manual:jp"}, {"target": "xx"}]:
        assert client.get(path, params=params).status_code == 422
    tracks.extend([Track("en"), Track("tr", True), Track("tr")])
    assert client.get(path).json()["source"] == "manual:tr"
    tracks.clear()
    assert client.get(path).json()["detail"] == "noCaption"

    def blocked(vid):
        raise studio.RequestBlocked(vid)

    monkeypatch.setattr(media, "YouTubeTranscriptApi", lambda: Row(list=blocked))
    assert client.get(path).json()["detail"] == "captionBlocked"

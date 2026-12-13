import json
import sqlite3
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from apps.api import conversations, main
from packages import collectors, connect


@pytest.fixture
def chat(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "folder", tmp_path)
    monkeypatch.setenv("OPENTUBE_VAULT", str(tmp_path / "vault"))
    replies = []
    calls = []

    def answer(text, context, slot, **kwargs):
        calls.append((text, context, kwargs))
        return replies.pop(0) if replies else "Sample answer"

    monkeypatch.setattr(connect, "answer", answer)
    client = TestClient(main.app, base_url="http://testserver/api/v1/")
    return client, replies, calls


def test_migration(chat, tmp_path):
    client, _, _ = chat
    db = sqlite3.connect(tmp_path / "opentube.db")
    for version in range(1, 5):
        db.executescript(Path(f"apps/api/{version:03d}.sql").read_text(encoding="utf8"))
    main.save(db, collectors.sample())
    db.execute(
        "INSERT INTO chat(channel_id,prompt,reply,created) VALUES('demo','first','answer',1)"
    )
    db.commit()
    db.close()
    thread = client.get("conversations").json()[0]
    assert thread["title"] == "Atlas Films"
    assert client.get("conversations/" + thread["id"]).json()[0]["prompt"] == "first"


def test_context_cards_memory_and_mcp(chat):
    client, replies, calls = chat
    assert len(conversations.catalog()[1]) == 32
    body = dict(
        lang="tr", text="Yorumlar ne diyor?", screen=dict(video_id="sample2", label="Demo")
    )
    replies.append(
        json.dumps(
            {
                "reply": "Örnek",
                "questions": [{"label": "Tür?", "options": ["Kısa", "Uzun"]}],
                "suggestions": ["Devam"],
            }
        )
    )
    response = client.post("conversations", json=body).json()
    assert response["tools"] == [{"name": "get_video_comments", "ok": True}]
    assert calls[0][1]["results"][0]["result"]["counts"]["question"] == 2
    thread = response["thread"]
    path = "conversations/" + thread
    assert client.get(path).json()[0]["card"]["suggestions"] == ["Devam"]
    client.put("channels/demo/watch", json={"followed": True}).raise_for_status()
    replies.extend(
        [
            json.dumps({"tool": "get_channel_videos", "arguments": {"channel_id": "demo"}}),
            "18 videos",
        ]
    )
    client.post(
        "conversations", json=dict(body, thread=thread, text="Kısa", screen={})
    ).raise_for_status()
    assert len(calls[-1][1]["results"][0]["result"]) == 18
    assert calls[-1][1]["conversation"][0]["answer"] == "Örnek"
    assert calls[-1][1]["conversation"][0]["questions"][0]["label"] == "Tür?"
    replies.append(
        json.dumps(
            {"tool": "track_channel", "arguments": {"channel_id": "demo", "follow": False}}
        )
    )
    client.post(
        "conversations", json=dict(body, thread=thread, text="Takibi bırak")
    ).raise_for_status()
    assert client.get(path).json()[-1]["action"] == "pending"
    assert client.get("channels").json()[0]["followed"]
    token = client.get("approvals").json()[0]["token"]
    assert token not in client.get(path).text
    client.post("approvals/" + token + "?accept=true").raise_for_status()
    assert client.get(path).json()[-1]["action"] == "approved"
    assert not client.get("channels").json()[0]["followed"]
    response = client.post("conversations", json=dict(body, tools=False)).json()
    assert not calls[-1][1]["conversation"] and not response["tools"]
    assert client.delete(path).is_success
    assert client.get(path).status_code == 404
    assert client.post("conversations", json=dict(body, thread=thread)).status_code == 404


def test_files(chat):
    client, replies, calls = chat
    data = BytesIO()
    Image.new("RGB", (16, 16), "blue").save(data, "PNG")

    def upload(name, content):
        return client.post(
            "conversations/upload",
            data={"message": json.dumps(dict(lang="tr", text="incele"))},
            files={"file": (name, content)},
        )

    for name, content in [("a.png", data.getvalue()), ("notes.md", b"Hello")]:
        thread = upload(name, content).json()["thread"]
        if name.endswith("png"):
            assert calls[-1][-1]["image"]
        else:
            assert calls[-1][1]["attachment"]["analysis"]["text"] == "Hello"
        path = "conversations/" + thread
        turn = client.get(path).json()[0]
        assert turn["name"] == name
        url = path + "/files/" + str(turn["id"])
        response = client.get(url, headers={"Range": "bytes=1-3"})
        assert response.status_code == 206 and len(response.content) == 3
        assert client.get(url.replace(thread, "other")).status_code == 404
        client.delete(path).raise_for_status()
        assert client.get(url).status_code == 404
    assert upload("file.exe", b"test").status_code == 422
    assert upload("file.jpg", b"text").status_code == 422


def test_export_buttons_and_audio(chat):
    import wave

    client, replies, calls = chat
    client.put("channels/demo/watch", json={"followed": True}).raise_for_status()
    replies.extend(
        [
            json.dumps({"tool": name, "arguments": {"channel_id": "demo"}})
            for name in ("export_pdf", "export_csv")
        ]
    )
    replies.append(
        json.dumps({"reply": "Ready", "metrics": [{"label": "Videos", "value": "18"}]})
    )
    data = client.post("conversations", json=dict(text="Export channel", lang="en")).json()
    path = "conversations/" + data["thread"]
    turn = client.get(path).json()[0]
    assert turn["card"]["metrics"][0]["value"] == "18"
    assert "base64" not in str(calls[-1])
    assert client.get(path + f"/exports/{turn['id']}/0").content.startswith(b"%PDF")
    assert b"sample2" in client.get(path + f"/exports/{turn['id']}/1").content
    sound = BytesIO()
    with wave.open(sound, "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(16000)
        stream.writeframes(bytes(32000))
    response = client.post(
        "conversations/upload",
        data={
            "message": json.dumps(dict(thread=data["thread"], lang="en", text="play audio"))
        },
        files={"file": ("audio.wav", sound.getvalue())},
    )
    response.raise_for_status()
    assert client.get(path).json()[-1]["mime"] == "audio/wav"


def test_mcp_help_uses_packaged_docs_without_tools(chat):
    client, _, calls = chat
    body = dict(lang="tr", text="MCP bağlantı linki nedir?", tools=False)
    result = client.post("conversations", json=body).json()
    docs = calls[0][1]["documentation"]
    assert docs["link"] == "/rehber/#mcp"
    assert "http://127.0.0.1:3030/mcp" in docs["sections"]["MCP"]
    assert "Hosted accounts have no external MCP URL" in calls[0][2]["instruction"]
    assert "Markdown" in calls[0][2]["instruction"]
    client.post(
        "conversations", json=dict(body, thread=result["thread"], text="JSON örneği?")
    ).raise_for_status()
    assert calls[1][1]["documentation"] == docs
    client.post(
        "conversations", json=dict(body, text="SMTP nasıl ayarlanır?")
    ).raise_for_status()
    assert "SMTP" in calls[2][1]["documentation"]["sections"]

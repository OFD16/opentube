import pytest
from fastapi.testclient import TestClient

from apps.api import main
from packages import collectors
from packages.analytics import measure


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "folder", tmp_path)
    return TestClient(main.app)


def test_sample(client):
    assert client.get("/health/ready").json()["ok"]
    data = client.get("/api/v1/sample").json()
    target = next(v for v in data["videos"] if v["views"] == 85000)
    assert (target["score"], target["n"], target["baseline"]) == (8.5, 5, 10000)
    assert client.get(main.prefix).json() == []


@pytest.mark.parametrize(
    "raw",
    [
        "https://youtube.com.evil.com/@test",
        "https://127.0.0.1",
        "@abc/videos",
        "https://youtube.com/watch?v=x",
        "https://youtube.com/@a%2Fb",
    ],
)
def test_invalid(client, raw):
    assert client.post(main.prefix + "/resolve", json={"query": raw}).status_code == 422


def test_history(client, monkeypatch):
    cid = "UC" + "x" * 22

    def fixture(url, *args):
        assert url in [
            "https://www.youtube.com/@test/videos",
            "https://www.youtube.com/channel/" + cid + "/videos",
        ]
        return cid, "Test", "@test", None, collectors.sample()[-1]

    monkeypatch.setattr(collectors, "collect", fixture)
    path = main.prefix + "/" + cid
    assert client.post(main.prefix + "/resolve", json={"query": "@test"}).json()["id"] == cid
    assert client.put(path + "/watch", json={"followed": True}).json()["followed"]
    result = client.post(path + "/sync").json()
    assert len(result["videos"]) == 18
    assert result["followed"] and len(result["videos"][0]["points"]) == 2
    assert len(client.get(path + "/history").json()) == 2

    def fail(url, *args):
        raise ValueError

    monkeypatch.setattr(collectors, "collect", fail)
    assert client.post(path + "/sync").status_code == 502
    assert client.get(path + "/videos").json() == result
    assert client.delete(path).is_success
    assert client.get(main.prefix).json() == []


def test_missing_and_age():
    rows = [
        dict(
            id=i, format="video", published=100, captured=200000, views=v, points=[(200000, v)]
        )
        for i, v in enumerate([85000, 8000, 9000, 10000, 11000, 12000])
    ]
    assert measure(rows)[0]["score"] == 8.5
    rows[-1].update(format="short")
    assert measure(rows)[0]["score"] is None
    rows[-1].update(format="video", points=[(250000, 14000)])
    assert measure(rows)[0]["score"] is None
    rows[-1]["points"].append((201000, 12000))
    assert measure(rows)[0]["score"] == 8.5
    rows[0]["views"] = None
    assert measure(rows)[0]["score"] is None
    for row in rows:
        row.update(views=0, points=[(200000, 0)])
    assert measure(rows)[0]["score"] is None


def test_restore(client, tmp_path):
    from apps.api.storage import copy_database

    path = main.prefix + "/demo"
    original = client.put(path + "/watch", json={"followed": True}).json()
    source = tmp_path / "opentube.db"
    backup = tmp_path / "copy.db"
    copy_database(source, backup)
    with pytest.raises(FileExistsError):
        copy_database(backup, source)
    source.rename(tmp_path / "previous.db")
    copy_database(backup, source)
    assert client.get(path + "/videos").json() == original


def test_overview_uses_latest_snapshot_only(client):
    with main.database() as db:
        main.save(db, collectors.sample())
        for views in [100, 500]:
            main.save(
                db,
                ("one", "Channel one", "@a", 123, [("video1", "One", 1, 60, "video", views)]),
            )
        main.save(
            db, ("two", "Channel two", "@b", None, [("video2", "Two", 1, 60, "video", None)])
        )
    rows = client.get("/api/v1/overview").json()
    assert [(r["id"], r["views"], r["measured"], r["videos"]) for r in rows] == [
        ("one", 500, 1, 1),
        ("two", None, 0, 1),
    ]


def test_channel_avatar_cache(client, monkeypatch):
    cid = "UC" + "a" * 22
    raw = "https://yt3.googleusercontent.com/photo=s0"
    assert collectors.logo_url("https://example.org/image") is None
    assert collectors.logo_url("https://yt3.ggpht.com.evil.test/avatar") is None

    class MockYoutube:
        def __init__(self, *args):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, *args, **kwargs):
            return {
                "channel_id": cid,
                "channel": "Sample",
                "thumbnails": [{"id": "avatar_uncropped", "url": raw}],
                "entries": [{"id": "abcdefghij0", "title": "Sample"}],
            }

    monkeypatch.setattr(collectors, "YoutubeDL", MockYoutube)
    path = main.prefix + "/" + cid + "/avatar"
    assert client.get(path).status_code == 404
    client.post(main.prefix + "/resolve", json={"query": "@test"}).raise_for_status()
    response = client.get(path, follow_redirects=False)
    assert response.headers["location"] == collectors.logo_url(raw)


def test_deep_scan_localized_titles(client, monkeypatch):
    cid = "UC" + "z" * 22

    class Listing:
        def __init__(self, opts):
            self.tr = opts["extractor_args"]["youtube"]["lang"] == ["tr"]
            self.limit = opts["playlistend"]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download):
            rows = [
                dict(id=f"{i:011}", title=f"Video {i}", view_count=i + 1)
                for i in range(self.limit)
            ]
            if self.tr:
                rows = [
                    dict(id=row["id"], title="TR " + row["title"], view_count=999999)
                    for row in reversed(rows[1:])
                ]
            return dict(
                channel_id=cid,
                channel="Kanal" if self.tr else "Channel",
                entries=rows,
                channel_follower_count=None if self.tr else 123,
            )

    monkeypatch.setattr(collectors, "YoutubeDL", Listing)
    url = main.prefix + "/resolve"
    client.post(url, json={"query": "@test", "lang": "en"}).raise_for_status()
    result = client.post(url, json={"query": "@test", "limit": 1000, "lang": "tr"}).json()
    assert result["name"] == "Kanal" and result["subscribers"] == 123
    videos = {v["id"]: v for v in result["videos"]}
    assert len(videos) == len(result["videos"]) == 1000
    assert videos["00000000000"]["title"] == "Video 0"
    assert videos["00000000001"]["title"] == "TR Video 1"
    assert videos["00000000001"]["views"] == 2
    assert len(videos["00000000001"]["points"]) == 2
    assert client.post(url, json={"query": "@test", "limit": 1001}).status_code == 422

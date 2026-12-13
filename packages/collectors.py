import re
import time
from collections import OrderedDict
from html import unescape
from threading import Lock
from urllib.parse import unquote, urlsplit

import httpx
from yt_dlp import YoutubeDL

_logos = OrderedDict()
_logo_lock = Lock()


def logo_url(url):
    if not isinstance(url, str) or not re.fullmatch(
        r"https://yt3\.(?:googleusercontent\.com|ggpht\.com)/[A-Za-z0-9_./-]+(?:=[A-Za-z0-9_-]+)?",
        url,
    ):
        return None
    return url.split("=")[0] + "=s96-c-k-c0x00ffffff-no-rj"


def cache_logo(cid, url):
    with _logo_lock:
        _logos[cid] = (time.monotonic() + (21600 if url else 300), url)
        _logos.move_to_end(cid)
        if len(_logos) > 1024:
            _logos.popitem(last=False)


def channel_logo(cid):
    if not re.fullmatch(r"UC[a-zA-Z0-9_-]{22}", cid):
        return None
    with _logo_lock:
        if cid in _logos and _logos[cid][0] > time.monotonic():
            return _logos[cid][1]
    # Also handles channels saved before avatar collection was introduced.
    url = None
    try:
        with httpx.stream("GET", "https://www.youtube.com/channel/" + cid, timeout=5) as res:
            res.raise_for_status()
            head = bytearray()
            for chunk in res.iter_bytes(65536):
                head.extend(chunk)
                if b"</head>" in chunk or len(head) >= 3 * 1024 * 1024:
                    break
            match = re.search(rb'<meta property="og:image" content="([^"]+)"', head)
            if match:
                url = logo_url(unescape(match[1].decode("utf-8", errors="replace")))
    except httpx.HTTPError:
        pass
    cache_logo(cid, url)
    return url


def normalize(raw):
    raw = raw.strip()
    if raw.startswith("@"):
        path = raw
    else:
        url = urlsplit(raw if "://" in raw else "https://" + raw)
        if url.scheme not in ("https", "http") or url.netloc.lower() not in (
            "youtube.com",
            "www.youtube.com",
            "m.youtube.com",
        ):
            raise ValueError
        path = unquote(url.path).strip("/").removesuffix("/videos")
    if not re.fullmatch(r"@[\w.·-]{1,50}|channel/UC[\w-]{22}|(?:c|user)/[\w.-]{1,80}", path):
        raise ValueError
    return "https://www.youtube.com/" + path + "/videos"


def _listing(url, opts, lang):
    # Localized counts and relative dates are unreliable. Only overlay text by ID.
    opts["extractor_args"]["youtube"] = {"lang": ["en"]}
    with YoutubeDL(opts) as client:
        info = client.extract_info(url, download=False)
    if lang == "en":
        return info
    localized = dict(
        opts,
        no_warnings=True,
        extractor_retries=0,
        retries=0,
        extractor_args={"youtube": {"lang": [lang]}},
    )
    try:
        with YoutubeDL(localized) as client:
            translated = client.extract_info(url, download=False)
        if translated.get("channel_id") != info.get("channel_id"):
            return info
        by_id = {v["id"]: v for v in translated["entries"] if v and v.get("id")}
    except Exception:
        return info
    if info.get("channel_id") and translated.get("channel"):
        info["channel"] = translated["channel"]
    for item in info["entries"]:
        if not item or not (match := by_id.get(item.get("id"))):
            continue
        if match.get("title"):
            item["title"] = match["title"]
        if (
            item.get("channel_id")
            and item["channel_id"] == match.get("channel_id")
            and match.get("channel")
        ):
            item["channel"] = match["channel"]
    return info


def collect(url, shorts=False, limit=60, lang="tr"):
    if shorts:
        url = url.removesuffix("/videos") + "/shorts"
    opts = dict(
        quiet=True,
        extract_flat=True,
        playlistend=limit,
        socket_timeout=10,
        retries=1,
        extractor_retries=1,
        extractor_args={"youtubetab": {"approximate_date": ["true"]}},
    )
    info = _listing(url, opts, lang)
    cid = info["channel_id"]
    if not re.fullmatch("UC[a-zA-Z0-9_-]{22}", cid):
        raise ValueError
    for thumb in info.get("thumbnails") or []:
        if thumb.get("id") == "avatar_uncropped" or (
            thumb.get("width") and thumb.get("width") == thumb.get("height")
        ):
            avatar = logo_url(thumb.get("url"))
            if avatar:
                cache_logo(cid, avatar)
                break
    videos = [
        (
            e["id"],
            e["title"],
            e.get("timestamp"),
            e.get("duration"),
            "short" if shorts else "video",
            e.get("view_count"),
        )
        for e in info["entries"]
        if e and re.fullmatch("[a-zA-Z0-9_-]{11}", e.get("id", "")) and e.get("title")
    ]
    if not videos:
        raise ValueError
    return (
        cid,
        info["channel"],
        info.get("uploader_id"),
        info.get("channel_follower_count"),
        videos,
    )


def sample():
    names = [
        "İzlanda’da 7 gün",
        "Dolomitler’de gün doğumu",
        "Kuzey ışıklarının peşinde",
        "Norveç’in gizli koyları",
        "Patagonya’da kamp",
        "Faroe Adaları rehberi",
        "Alpler’de yalnız yürüyüş",
        "Lofoten’de bir gece",
        "Sisler içindeki vadi",
        "Kapadokya’ya yolculuk",
        "Japonya’da sonbahar",
        "Atlas Dağları",
        "Çölde bir gün",
        "Karadeniz yaylaları",
        "Kutup dairesi",
        "Fiyortlar boyunca",
        "Dağ evinde 48 saat",
        "Kanyon rotası",
    ]
    counts = [12, 9, 85, 11, 8, 10, 18, 24, 14, 36, 23, 10, 8, 17, 31, 16, 11, 7]
    return (
        "demo",
        "Atlas Films",
        "@atlas.example",
        128400,
        [
            (
                f"sample{i}",
                name,
                int(time.time()) - (36 + i + (12 if i >= 6 else 0)) * 86400,
                421 + i * 47,
                "video",
                counts[i] * 1000,
            )
            for i, name in enumerate(names)
        ],
    )


def search(query, enrich=False, lang="tr"):
    result = _listing(
        "ytsearch20:" + query,
        {
            "quiet": True,
            "extract_flat": True,
            "socket_timeout": 10,
            "extractor_retries": 1,
            "extractor_args": {"youtubetab": {"approximate_date": ["true"]}},
        },
        lang,
    )
    items = [
        dict(
            id=e["id"],
            channel_id=e.get("channel_id"),
            title=e.get("title", ""),
            channel=e.get("channel") or e.get("uploader"),
            views=e.get("view_count"),
            published=e.get("timestamp"),
            duration=e.get("duration"),
            subscribers=e.get("channel_follower_count"),
            format="short" if "/shorts/" in e.get("url", "") else "unknown",
            speed=None,
            score=None,
            label=None,
        )
        for e in result["entries"]
        if e and re.fullmatch("[A-Za-z0-9_-]{11}", e.get("id", ""))
    ]
    if enrich:
        ids = list(dict.fromkeys(v["channel_id"] for v in items if v["channel_id"]))[:5]
        for cid in ids:
            try:
                channel = collect(
                    normalize("https://youtube.com/channel/" + cid), limit=1, lang="en"
                )
            except Exception:
                continue
            for v in items:
                if v["channel_id"] == cid:
                    v["subscribers"] = channel[3]
    return items


def csv_data(raw):
    import csv
    import io
    from datetime import datetime, timezone
    from hashlib import sha256

    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    videos = {}
    name = ""

    def count(value):
        if not value:
            return None
        n = int(value)
        if not 0 <= n <= 10**15:
            raise ValueError()
        return n

    for index, row in enumerate(reader):
        if index >= 1000:
            raise ValueError()
        if index == 0:
            name = row["channel"].strip()
            if not 1 <= len(name) <= 150:
                raise ValueError()
            cid = "csv-" + sha256(name.encode()).hexdigest()[:20]
            subscribers = count(row.get("subscribers"))
        if row["channel"].strip() != name:
            raise ValueError()
        title = row["title"].strip()
        key = row["id"].strip()
        if not key or not 1 <= len(title) <= 300:
            raise ValueError()
        vid = "csv-" + sha256((cid + ":" + key).encode()).hexdigest()[:24]
        fmt = row.get("format") or "video"
        if fmt not in ("video", "short") or vid in videos:
            raise ValueError()
        published = None
        if row.get("published"):
            stamp = datetime.fromisoformat(row["published"])
            published = int(
                (stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)).timestamp()
            )
            if published > time.time() or published < 0:
                raise ValueError()
        videos[vid] = (
            vid,
            title,
            published,
            count(row.get("seconds")),
            fmt,
            count(row["views"]),
        )
    if not videos:
        raise ValueError()
    return cid, name, "CSV", subscribers, list(videos.values())

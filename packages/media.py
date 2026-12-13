import importlib.util
import io
import os
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from itertools import islice
from pathlib import Path
from threading import Lock

import httpx
import imageio_ffmpeg
from PIL import Image, ImageStat
from youtube_transcript_api import NoTranscriptFound, TranscriptsDisabled, YouTubeTranscriptApi
from yt_dlp import YoutubeDL

speech_lock = Lock()


def capabilities():
    directory = os.getenv("OPENTUBE_WHISPER_DIR")
    return {
        "ocr": bool(shutil.which("tesseract")),
        "speech": bool(
            directory
            and (Path(directory) / "model.bin").is_file()
            and importlib.util.find_spec("faster_whisper")
        ),
    }


def read_text(im):
    if not shutil.which("tesseract"):
        return None
    stream = io.BytesIO()
    image = im.convert("RGB")
    image.thumbnail((1800, 1800))
    image.save(stream, "PNG")
    try:
        output = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "tur+eng", "--psm", "11"],
            input=stream.getvalue(),
            capture_output=True,
            check=True,
            timeout=15,
        )
        return output.stdout.decode("utf-8", errors="replace").strip()[:4000]
    except (subprocess.SubprocessError, OSError):
        return None


def speech_data(wave_path):
    if not capabilities()["speech"]:
        raise ValueError("No local model")
    import wave

    import numpy as np
    from faster_whisper import WhisperModel

    with wave.open(str(wave_path), "rb") as stream:
        if (stream.getnchannels(), stream.getsampwidth(), stream.getframerate()) != (
            1,
            2,
            16000,
        ):
            raise ValueError("Expected mono 16 kHz PCM")
        samples = (
            np.frombuffer(stream.readframes(stream.getnframes()), dtype="<i2").astype(
                np.float32
            )
            / 32768.0
        )

    with speech_lock:
        model = WhisperModel(
            os.environ["OPENTUBE_WHISPER_DIR"],
            device="cpu",
            compute_type="int8",
            cpu_threads=2,
            local_files_only=True,
        )
        segments, info = model.transcribe(samples, beam_size=2)
        data = language(
            [
                {"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()}
                for s in segments
            ]
        )
        data.update(
            language=info.language,
            wpm=round(data["words"] * 60 / info.duration) if info.duration else None,
        )
        return data


def palette(raw):
    with Image.open(io.BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as im:
        if im.width * im.height > 20000000:
            raise ValueError()
        ocr = read_text(im)
        im.thumbnail((256, 256))
        rgb = im.convert("RGB")
        contrast = ImageStat.Stat(rgb.convert("L")).stddev[0]
        quant = rgb.quantize(5).convert("RGB")
        return {
            "ocr": ocr,
            "colors": [
                "#%02x%02x%02x" % c for n, c in sorted(quant.getcolors(), reverse=True)
            ],
            "contrast": round(contrast, 1),
        }


def captions(text):
    entries = []
    for block in re.split(r"\n\s*\n", text.replace("\r", "")):
        m = re.search(r"(?:(\d+):)?(\d\d):(\d\d)[,.](\d{3})\s*-->[^\n]*\n(.+)", block, re.S)
        if m:
            entries.append(
                {
                    "start": int(m[1] or 0) * 3600
                    + int(m[2]) * 60
                    + int(m[3])
                    + int(m[4]) / 1000,
                    "text": re.sub("<[^>]+>", "", m[5]),
                }
            )
    if not entries:
        raise ValueError()
    return entries[:2000]


def language(entries):
    words = " ".join(e["text"] for e in entries).lower()
    return {
        "items": entries,
        "words": len(words.split()),
        "questions": sum("?" in e["text"] for e in entries),
        "keywords": Counter(re.findall(r"\b\w{5,}\b", words)).most_common(10),
        "cta": [
            e
            for e in entries
            if re.search("abone|subscribe|beğen|follow|takip", e["text"], re.I)
        ][:10],
    }


def analyze(name, data, transcribe=False):
    ext = Path(name).suffix.lower()
    if ext in (".png", ".jpg", ".jpeg", ".webp"):
        return palette(data)
    if ext in (".srt", ".vtt"):
        return language(captions(data.decode("utf-8-sig")))
    if ext not in (".mp4", ".mov", ".webm"):
        raise ValueError()
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / ("clip" + ext)
        source.write_bytes(data)
        cmd = [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-nostdin",
            "-hide_banner",
            "-threads",
            "2",
            "-protocol_whitelist",
            "file",
            "-f",
            "matroska" if ext == ".webm" else "mov",
            "-i",
            str(source),
            "-t",
            "120",
            "-vf",
            "scale=192:-2,select='gt(scene,0.32)',showinfo",
            "-af",
            "silencedetect=n=-40dB:d=0.4",
            "-f",
            "null",
            "-",
        ]
        result = subprocess.run(cmd, capture_output=True, timeout=45, check=True)
        log = result.stderr.decode(errors="replace")
        duration = re.search(r"Duration: (\d+):(\d+):([\d.]+)", log)
        seconds = min(
            120, int(duration[1]) * 3600 + int(duration[2]) * 60 + float(duration[3])
        )
        cuts = [
            float(v) for v in re.findall(r"pts_time:\s*([\d.]+)", log) if float(v) < seconds
        ]
        details = {}
        if transcribe and "Audio:" in log:
            wave = Path(folder) / "speech.wav"
            try:
                subprocess.run(
                    cmd[: cmd.index("-vf")] + ["-vn", "-ar", "16000", "-ac", "1", str(wave)],
                    check=True,
                    capture_output=True,
                    timeout=40,
                )
                details = speech_data(wave)
            except Exception:
                details = {"speech_error": True}
        elif transcribe:
            details = {"speech_error": True}
        return {
            **details,
            "seconds": seconds,
            "scenes": len(cuts) + 1,
            "mean": round(seconds / (len(cuts) + 1), 2),
            "cuts": cuts,
            "windows": {str(t): sum(v < t for v in cuts) for t in [5, 15, 30] if seconds >= t},
            "silence": round(
                sum(map(float, re.findall(r"silence_duration: ([\d.]+)", log))), 2
            )
            if "Audio:" in log
            else None,
        }


class CaptionUnavailable(ValueError):
    pass


def captions_for_video(vid, source="", target=""):
    try:
        tracks = list(YouTubeTranscriptApi().list(vid))
    except (NoTranscriptFound, TranscriptsDisabled) as exc:
        raise CaptionUnavailable() from exc
    if not tracks:
        raise CaptionUnavailable()

    def key(track):
        return ("auto:" if track.is_generated else "manual:") + track.language_code

    if source:
        selected = next((t for t in tracks if key(t) == source), None)
        if selected is None:
            raise CaptionUnavailable()
    else:

        def order(t):
            lang = t.language_code.split("-")[0]
            return ({"tr": 0, "en": 1}.get(lang, 2), t.is_generated)

        selected = min(tracks, key=order)
    targets = [
        {"code": item.language_code, "name": item.language}
        for item in selected.translation_languages
        if item.language_code != selected.language_code
    ]
    if target and not any(item["code"] == target for item in targets):
        raise CaptionUnavailable()
    transcript = selected.translate(target) if target else selected
    entries = [{"start": s.start, "text": s.text} for s in islice(transcript.fetch(), 2001)]
    if not entries:
        raise CaptionUnavailable()
    return {
        **language(entries[:2000]),
        "truncated": len(entries) > 2000,
        "tracks": [
            {
                "key": key(t),
                "name": t.language,
                "code": t.language_code,
                "generated": t.is_generated,
            }
            for t in tracks
        ],
        "targets": targets,
        "source": key(selected),
        "target": target,
        "language": target or selected.language_code,
    }


def extras(vid, kind, source="", target=""):
    if kind == "transcript" and re.fullmatch(r"sample\d+", vid) and (source or target):
        raise CaptionUnavailable()
    if re.fullmatch(r"sample\d+", vid):
        if kind == "thumbnail":
            raise ValueError()
        return language(
            [
                {
                    "start": 0,
                    "text": "Kuzey ışıklarını nasıl çektiniz?"
                    if kind == "comments"
                    else "Kuzey ışıklarının peşindeyiz.",
                },
                {
                    "start": 12,
                    "text": "Kamera ayarları neler?"
                    if kind == "comments"
                    else "Yeni rotalar için abone olun.",
                },
            ]
        )
    if not re.fullmatch("[a-zA-Z0-9_-]{11}", vid):
        raise ValueError()
    if kind == "details":
        with YoutubeDL(
            {
                "quiet": True,
                "skip_download": True,
                "socket_timeout": 10,
                "extractor_retries": 1,
                "ignore_no_formats_error": True,
            }
        ) as dl:
            v = dl.extract_info("https://www.youtube.com/watch?v=" + vid, download=False)
        return metrics(v)
    if kind == "thumbnail":
        res = httpx.get("https://i.ytimg.com/vi/" + vid + "/mqdefault.jpg", timeout=10)
        res.raise_for_status()
        return palette(res.content)
    if kind == "transcript":
        return captions_for_video(vid, source, target)
    with YoutubeDL(
        {
            "quiet": True,
            "skip_download": True,
            "getcomments": True,
            "socket_timeout": 10,
            "extractor_retries": 1,
            "extractor_args": {"youtube": {"max_comments": ["50"]}},
        }
    ) as dl:
        result = dl.extract_info("https://www.youtube.com/watch?v=" + vid, download=False)
    analysis = language(
        [
            {"text": c["text"], "comment": c.get("id")}
            for c in (result.get("comments") or [])[:50]
        ]
    )

    return {**analysis, "title": (result.get("title") or "")[:250]}


def metrics(v):
    views, likes, comments = (v.get(k) for k in ("view_count", "like_count", "comment_count"))
    engagement = (
        100 * (likes + comments) / views
        if views and likes is not None and comments is not None
        else None
    )
    return {
        "title": (v.get("title") or "")[:250],
        "description": (v.get("description") or "")[:8000],
        "views": views,
        "likes": likes,
        "commentCount": comments,
        "engagement": engagement,
        "language": v.get("language"),
    }

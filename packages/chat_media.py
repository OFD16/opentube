"""Validate and prepare user-selected files for a single model request."""

import base64
import io
import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg
from fastapi import HTTPException
from PIL import Image, ImageOps

from packages import media

MIMES = {
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
}


def prepare(upload):
    if not upload.size or upload.size > 40 * 1024 * 1024:
        raise HTTPException(413, "size")
    data = upload.file.read()
    name = Path(upload.filename or "").name[:180]
    ext = Path(name).suffix.lower()
    image = None
    if ext in {".jpg", ".jpeg", ".png", ".webp"}:
        with Image.open(io.BytesIO(data)) as im:
            if im.width * im.height > 24_000_000:
                raise ValueError()
            im.thumbnail((1536, 1536))
            out = io.BytesIO()
            ImageOps.exif_transpose(im).convert("RGB").save(out, "JPEG", quality=88)
        data = out.getvalue()
        image = base64.b64encode(data).decode("ascii")
        info = {"image": "attached"}
        mime = "image/jpeg"
    elif ext in {".txt", ".md", ".csv", ".json", ".srt", ".vtt"}:
        if len(data) > 1_000_000 or b"\0" in data:
            raise ValueError()
        text = data.decode("utf-8-sig")
        info = {"text": text[:24000], "truncated": len(text) > 24000}
        mime = "text/plain"
    elif ext in MIMES:
        mime = MIMES[ext]
        if mime.startswith("video"):
            info = media.analyze(name, data, media.capabilities()["speech"])
        else:
            with tempfile.TemporaryDirectory() as directory:
                wave = Path(directory) / "audio.wav"
                subprocess.run(
                    [
                        imageio_ffmpeg.get_ffmpeg_exe(),
                        "-nostdin",
                        "-protocol_whitelist",
                        "pipe",
                        "-f",
                        {".wav": "wav", ".mp3": "mp3", ".m4a": "mov"}[ext],
                        "-i",
                        "pipe:0",
                        "-t",
                        "120",
                        "-vn",
                        "-ar",
                        "16000",
                        "-ac",
                        "1",
                        str(wave),
                    ],
                    input=data,
                    check=True,
                    timeout=30,
                    capture_output=True,
                )
                info = (
                    media.speech_data(wave)
                    if media.capabilities()["speech"]
                    else {
                        "transcript": "unavailable",
                        "seconds": round(wave.stat().st_size / 32000, 1),
                    }
                )
    else:
        raise ValueError()
    return (name, mime, data), {"name": name, "analysis": info}, image

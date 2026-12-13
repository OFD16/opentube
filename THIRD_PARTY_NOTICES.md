# Dependency inventory

Selected runtime dependencies are listed below. Version pins and artifact hashes are in uv.lock and apps/web/package-lock.json. Preserve actual license and notice files when preparing a distribution.

| Component | Metadata |
|---|---|
| React, React DOM, react-markdown, remark-gfm, lowlight | MIT |
| highlight.js | BSD-3-Clause |
| argon2-cffi | MIT |
| lucide-react | ISC |
| Manrope variable font via Fontsource | OFL-1.1 |
| FastAPI, Pydantic, croniter, MCP Python SDK, youtube-transcript-api | MIT |
| uvicorn and httpx | BSD-3-Clause |
| yt-dlp Python package | Unlicense |
| cryptography | Apache-2.0 OR BSD-3-Clause |
| python-multipart, tzdata | Apache-2.0 |
| ReportLab | BSD, see upstream license.txt |
| Pillow | MIT-CMU |
| imageio-ffmpeg Python wrapper | BSD-2-Clause |

The Windows FFmpeg executable installed by imageio-ffmpeg reports GPL version 3 or later with its -L flag. Verify the actual binary and build options on each platform before distributing any images. Review FFmpeg source distribution, codec, notices, fonts and system package obligations separately. The Windows PDF renderer uses a locally installed Arial font. The container recipe includes DejaVu Sans.

This repository distributes application source and build instructions only. Dependencies and model weights retain their upstream terms. Use only permitted media and metadata. No right to redistribute YouTube content is implied. OpenTube is independent of YouTube.

The Docker build includes Tesseract with English and Turkish language files. The optional speech extra brings in Faster Whisper, CTranslate2, PyAV, ONNX Runtime, NumPy and related packages. Review the licenses of the actual distribution artifacts, language files and selected model before redistribution. The local test used the Faster Whisper tiny model downloaded by its standard helper. Model files are excluded from the source tree and build context.

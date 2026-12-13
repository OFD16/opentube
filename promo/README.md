# OpenTube product films

36 seconds, 30 fps, H.264 with an original stereo AAC synth score. The narrative uses on-screen text and synthetic Atlas Films data. No voice-over. The MCP request and notification overlay illustrate the workflow.

| Language | Website · 1920 × 1080 | Reels · 1080 × 1920 |
| --- | --- | --- |
| Türkçe | [Film](../apps/web/public/launch/opentube.mp4) | [Reels](OpenTube-Reels.mp4) |
| English | [Film](../apps/web/public/launch/en/opentube.mp4) | [Reels](OpenTube-Reels-EN.mp4) |

## Rebuild locally

Run in the repository root after installing Node 24, uv, Python 3.12 and FFmpeg. The reference render uses Windows, Segoe UI and Chrome. Other fonts can change text metrics. Screenshots come from a temporary sample workspace. The English capture localizes the synthetic titles and comments. The renderer uses Skia via @napi-rs/canvas. These build tools are separate from the production app.

```sh
uv sync --frozen --python 3.12
uv run playwright install chromium
npm --prefix apps/web ci
npm --prefix apps/web run build
npm --prefix tools/promo ci
uv run python tools/promo/capture.py
uv run python tools/promo/capture.py en
node tools/promo/score.cjs
node tools/promo/render.cjs
node tools/promo/render.cjs vertical
node tools/promo/render.cjs en
node tools/promo/render.cjs en vertical
npm --prefix apps/web run build
```

Append `proof` to any render command to generate a nine-frame contact sheet under data. The web build only serves the landscape exports. The portrait compositions have their own layout.

## Instagram · TR

18 videodan biri benzerlerinin medyanını 8,5 kat aştı. Peki izleyiciler neyi merak etti?

OpenTube ile öne çıkan videoyu bul, yorumlardaki soruları incele ve sıradaki içeriğini planla. Kendi bilgisayarında çalıştırabilir, MCP üzerinden ajanına bağlayabilirsin.

Örnek verilerle ürün turu · github.com/OFD16/opentube · PolyForm Noncommercial 1.0.0

## Instagram · EN

One of 18 videos reached 8.5 times the median of comparable uploads. What did viewers want to know?

Use OpenTube to spot breakout videos, explore the questions in the comments and plan your next upload. Run it locally and connect your agent through MCP.

Product tour with sample data · github.com/OFD16/opentube · PolyForm Noncommercial 1.0.0

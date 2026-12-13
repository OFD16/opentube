"""Select bounded excerpts from the documentation shipped with this build."""

import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Web guide anchor, query terms, packaged Markdown headings.
TOPICS = {
    "mcp": (
        r"\bmcp|stdio|codex|claude code|claude desktop|streamable|3030|cursor|open webui",
        ("MCP", "MCP client setup and compatibility", "Connected MCP clients"),
    ),
    "extension": (
        r"eklenti|extension|companion",
        ("Browser companion and multilingual captions",),
    ),
    "yayin": (
        r"davet|invit|dokploy|deploy|account|hesap|backup|yedek|volume",
        ("Local accounts", "Storage and recovery"),
    ),
    "otomasyon": (
        r"smtp|posta|mail|resend|otomasyon|automation|schedule|zamanla",
        ("SMTP", "Automations and notifications"),
    ),
    "ai": (
        r"\bai\b|yapay zek|model|sağlayıcı|provider|sohbet|chat|ollama|openai|gemini|anthropic|api key",
        ("Model profiles", "Contextual assistant"),
    ),
    "medya": (
        r"transcript|subtitle|caption|altyaz|medya|media|yorum analizi|comment analysis",
        ("Media sources", "Comment analysis and AI"),
    ),
    "kurulum": (
        r"kurulum|nasıl kur|install|docker|compose|localhost",
        ("Start locally", "Docker Compose"),
    ),
    "kanal": (
        r"nasıl tara|kanal ekle|scan more|add a channel|how to scan|opentube|rehber|doküman|döküman|documentation",
        ("Using the app",),
    ),
}


@lru_cache(maxsize=1)
def sections():
    result = {}
    for name in ("README.md", "docs/GUIDE.md"):
        path = ROOT / name
        if path.is_file():
            for part in re.split(r"^#{2,3} ", path.read_text(encoding="utf-8"), flags=re.M)[
                1:
            ]:
                heading, _, text = part.partition("\n")
                result[heading.strip()] = text.strip()
    return result


def lookup(question, previous):
    text = question.lower().replace("\u0307", "")
    topic = next(
        (key for key, (pattern, _) in TOPICS.items() if re.search(pattern, text)), None
    )
    if (
        not topic
        and previous
        and re.search(
            r"link|url|adres|bağlan|setup|config|örnek|example|komut|command|json|nasıl", text
        )
    ):
        topic = previous[-1]["screen"].get("guide")
    if topic not in TOPICS:
        return None
    docs = sections()
    excerpts = {title: docs[title][:3000] for title in TOPICS[topic][1] if title in docs}
    return {"topic": topic, "link": "/rehber/#" + topic, "sections": excerpts}

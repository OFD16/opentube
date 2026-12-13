import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import httpx
from playwright.sync_api import expect, sync_playwright


@contextmanager
def server(folder):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "apps.api.main:app", "--port", str(port)],
        env={**os.environ, "DATA_DIR": str(folder)},
    )
    try:
        with httpx.Client() as http:
            for _ in range(100):
                try:
                    if http.get(url + "/health/ready").is_success:
                        break
                except httpx.ConnectError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("Server failed")
        yield url
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def test_dashboard(tmp_path):
    with sync_playwright() as pw:
        chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
        browser = pw.chromium.launch(channel="chrome" if chrome.exists() else None)
        with server(tmp_path) as url:
            page = browser.new_page(viewport={"width": 1440, "height": 960})
            page.goto(url)
            page.locator(".trySample").click()
            expect(page.locator("tbody tr").first).to_contain_text("8,5×")
            page.get_by_text("Takip et", exact=True).click()
            expect(page.get_by_text("Takip ediliyor")).to_be_visible()
            page.screenshot(path="data/desktop.png")
            page.locator("tbody button").first.click()
            expect(page.locator("dialog")).to_contain_text("10.000")
            page.keyboard.press("Escape")
            page.get_by_text("Öne çıkanlar", exact=True).click()
            expect(page.locator("tbody tr")).to_have_count(1)
            page.get_by_text("EN", exact=True).click()
            expect(page.locator("tbody")).to_contain_text("8.5×")
            with page.expect_download() as dl:
                page.get_by_label("Download CSV").click()
            assert len(dl.value.path().read_text(encoding="utf-8").splitlines()) == 2
        with server(tmp_path) as url:
            page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True)
            page.goto(url)
            page.locator(".trySample").click()
            expect(page.get_by_text("Takip ediliyor")).to_be_visible()
            page.screenshot(path="data/mobile.png", full_page=True)
            assert page.evaluate("document.documentElement.scrollWidth") <= 390
            assert page.locator("tbody tr").first.locator("td").last.bounding_box()["x"] < 340
            page.get_by_placeholder("Video ara").fill("kuzey")
            expect(page.locator("tbody tr")).to_have_count(1)
            page.get_by_label("Menü").click()
            page.get_by_text("Takip listem").click()
            expect(page.locator("article")).to_contain_text("Atlas Films")
        browser.close()


def test_layout_and_comparison(tmp_path):
    with sync_playwright() as pw, server(tmp_path) as url:
        chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
        browser = pw.chromium.launch(channel="chrome" if chrome.exists() else None)
        page = browser.new_page()
        data = httpx.get(url + "/api/v1/sample").json()
        data["videos"][2]["title"] = "A"
        data["videos"][9]["title"] = "Long video title " * 10
        data["videos"][10]["title"] = "X" * 110
        page.route("**/api/v1/sample", lambda route: route.fulfill(json=data))
        page.goto(url)
        page.locator(".trySample").click()
        expect(page.locator(".thumb")).to_have_count(10)
        for width in [1440, 930, 680, 390, 360]:
            page.set_viewport_size({"width": width, "height": 880})
            for selector in [".thumb", ".video-title"]:
                lefts = page.locator(selector).evaluate_all(
                    "els => els.map(e=>e.getBoundingClientRect().left)"
                )
                assert max(lefts) - min(lefts) < 1
            assert page.locator(".scroll").evaluate("e=>e.scrollWidth<=e.clientWidth")
            if width in [390, 1440]:
                page.locator(".table").screenshot(path=f"data/list-{width}.png")
            page.locator(".video-link").first.click()
            dialog = page.locator("dialog")
            dialog.locator("h2").click()
            expect(dialog).to_be_visible()
            page.mouse.click(5, 5)
            expect(dialog).to_have_count(0)
        page.set_viewport_size({"width": 1300, "height": 900})
        now = int(time.time())
        records = [
            dict(
                data,
                id=str(i),
                name=f"Channel {i}",
                subscribers=1000 * i,
                videos=[
                    dict(data["videos"][0], views=v, published=now - days * 86400)
                    for v, days in [(500 * i, 2), (1000, 40), (None, 1)]
                ],
            )
            for i in (1, 2)
        ]
        page.route("**/api/v1/channels", lambda route: route.fulfill(json=records))
        for row in records:
            page.route(
                "**/channels/" + row["id"] + "/videos",
                lambda route, request, row=row: route.fulfill(json=row),
            )
        page.reload()
        expect(page.locator(".overview")).to_be_visible()
        page.get_by_text("Karşılaştır", exact=True).click()
        expect(page.locator(".metric").nth(2).locator("strong")).to_have_text(
            ["1.500", "2.000"]
        )
        page.get_by_label("Yayın dönemi").select_option("7")
        expect(page.locator(".metric").nth(2).locator("strong")).to_have_text(["500", "1.000"])
        expect(page.locator(".metric").last.locator("strong")).to_have_text(["500", "500"])
        page.get_by_label("Kanal 1", exact=True).select_option("2")
        expect(page.locator(".metric").nth(2).locator("strong")).to_have_text(["1.000", "500"])
        browser.close()


def test_studio_ui(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENTUBE_VAULT", str(tmp_path / "vault"))
    with sync_playwright() as pw, server(tmp_path) as url:
        chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
        browser = pw.chromium.launch(channel="chrome" if chrome.exists() else None)
        page = browser.new_page(viewport={"width": 1366, "height": 830})
        page.set_default_timeout(6500)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url)
        page.locator(".trySample").click()
        page.get_by_text("Takip et", exact=True).click()
        expect(page.get_by_text("Takip ediliyor")).to_be_visible()
        page.locator(".video-link").first.click()
        page.get_by_text("Yorumlar", exact=True).click()
        expect(page.locator("dialog")).to_contain_text("Kamera ayarları")
        page.keyboard.press("Escape")

        def go(name):
            page.locator("nav").get_by_text(name, exact=True).click()
            expect(page.locator("h1")).to_contain_text(name)

        go("Keşfet")
        expect(page.locator(".hit")).to_have_count(18)
        page.on("dialog", lambda d: d.accept("Tests"))
        page.locator(".hit button").first.click()
        expect(page.locator(".hit").first).to_contain_text("Tests")
        go("Koleksiyonlar")
        expect(page.locator(".hit")).to_have_count(1)
        go("Otomasyonlar")
        page.get_by_label("Son kaç saat").fill("2000")
        page.get_by_text("Önizle", exact=True).click()
        expect(page.locator(".preview")).to_contain_text("Europe/Istanbul")
        page.screenshot(path="data/automation.png")
        page.get_by_text("Onayla ve etkinleştir").click()
        page.get_by_text("Şimdi çalıştır").click()
        expect(page.get_by_text("Tamamlandı", exact=False)).to_be_visible(timeout=16000)
        go("Bildirimler")
        expect(page.locator(".studio")).to_contain_text("Kuzey ışıklarının peşinde")
        go("Sohbet")
        page.locator("textarea").fill("Her gün 09.00 takip listem son 24 saat 5×")
        page.get_by_text("Kural taslağı").click()
        expect(page.locator(".preview")).to_contain_text("≥ 5×")
        for name in ["Ayarlar", "Medya analizi", "Otomasyonlar", "Keşfet"]:
            go(name)
            if name == "Medya analizi":
                page.get_by_text("Yorumları yapıştır", exact=True).click()
                page.get_by_label("Yorumları yapıştır").fill(
                    "Harika mikrofon!\nMikrofon çalışmıyor mu?"
                )
                page.get_by_text("Yerel analiz yap", exact=True).click()
                page.get_by_text("Şikâyet · 1", exact=True).click()
                expect(page.locator(".inspector")).to_contain_text("#2 · Mikrofon")
                expect(
                    page.locator(".inspector p").filter(has_text="Harika mikrofon")
                ).to_have_count(0)
            page.set_viewport_size({"width": 390, "height": 810})
            page.screenshot(path=f"data/studio-{name}.png", full_page=True)
            assert page.evaluate("document.documentElement.scrollWidth") <= 390
            page.set_viewport_size({"width": 1366, "height": 830})
        assert not errors
        browser.close()


def test_group_selection(tmp_path):
    with sync_playwright() as pw, server(tmp_path) as url:
        chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
        browser = pw.chromium.launch(channel="chrome" if chrome.exists() else None)
        page = browser.new_page()
        page.set_default_timeout(6000)
        page.goto(url)
        page.locator(".trySample").click()
        page.get_by_text("Takip et", exact=True).click()
        expect(page.get_by_text("Takip ediliyor")).to_be_visible()
        page.locator("nav").get_by_text("Takip listem").click()
        page.once("dialog", lambda d: d.accept("Travel"))
        page.get_by_text("+ Yeni grup", exact=True).click()
        page.get_by_text("Gruptaki kanalları düzenle").click()
        page.get_by_label("Atlas Films").check()
        page.get_by_text("Kaydet", exact=True).click()
        expect(page.locator(".item")).to_have_count(1)
        page.locator("nav").get_by_text("Otomasyonlar").click()
        page.get_by_label("Takip grubu").select_option(label="Travel")
        page.get_by_text("Önizle", exact=True).click()
        expect(page.locator(".preview")).to_contain_text("Travel")
        browser.close()


def test_navigation_during_startup(tmp_path):
    with sync_playwright() as pw, server(tmp_path) as url:
        chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
        browser = pw.chromium.launch(channel="chrome" if chrome.exists() else None)
        page = browser.new_page()
        # Hold the summary until the user has left the dashboard.
        pending = []
        page.route("**/api/v1/overview", lambda route: pending.append(route))
        with page.expect_request("**/api/v1/overview"):
            page.goto(url)
        page.locator("nav").get_by_text("Medya analizi", exact=True).click()
        expect(page.get_by_text("Yorumları yapıştır", exact=True)).to_be_visible()
        with page.expect_response("**/api/v1/overview"):
            pending[0].continue_()
        page.wait_for_load_state("networkidle")
        expect(page.get_by_text("Yorumları yapıştır", exact=True)).to_be_visible()
        browser.close()


def test_contextual_assistant(tmp_path, monkeypatch):
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    requests = []

    class Model(BaseHTTPRequestHandler):
        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            info = json.loads(data["messages"][-1]["content"])
            requests.append(info)
            answer = {
                "reply": (
                    "Kamera soruları **öne çıkıyor**.\n\n"
                    "[MCP rehberi](/rehber/#mcp)\n\n"
                    "|Tür|Sayı|\n|---|---|\n|Kamera|2|\n\n"
                    '```json\n{"model":"demo","active":true}\n```\n\n'
                    "![remote](https://example.org/blocked.jpg)"
                ),
                "suggestions": ["Fikir üret"],
                "questions": [{"label": "Hedef kitle?", "options": ["Yeni başlayanlar"]}],
            }
            self.send_response(200)
            self.end_headers()
            self.wfile.write(
                json.dumps(
                    {"choices": [{"message": {"content": json.dumps(answer)}}]}
                ).encode()
            )

    monkeypatch.setenv("OPENTUBE_VAULT", str(tmp_path / "vault"))
    with (
        HTTPServer(("127.0.0.1", 0), Model) as model,
        sync_playwright() as pw,
        server(tmp_path) as url,
    ):
        threading.Thread(target=model.serve_forever, daemon=True).start()
        chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
        browser = pw.chromium.launch(channel="chrome" if chrome.exists() else None)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(9000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url)
        page.locator(".chatFab").click()
        page.locator(".floatingChat").get_by_text("AI bağla", exact=True).click()
        expect(page.locator("#modelSetup")).to_be_visible()
        page.request.put(
            url + "/api/v1/settings",
            data=dict(
                kind="ai",
                engine="openai",
                model="fixture",
                endpoint=f"http://127.0.0.1:{model.server_port}",
            ),
        ).ok
        page.reload()
        page.locator(".trySample").click()
        page.locator(".video-link").first.click()
        page.get_by_text("Yorumlar", exact=True).click()
        expect(page.locator("dialog")).to_contain_text("Kamera ayarları")
        page.locator("dialog .chatFab.ready").click()
        page.locator(".floatingChat textarea").fill("Yorumları incele")
        page.locator(".floatingChat textarea").press("Enter")
        expect(page.locator(".answer")).to_contain_text("Kamera")
        expect(page.locator(".answer strong")).to_have_text("öne çıkıyor")
        expect(page.locator(".answer table tbody td").first).to_have_text("Kamera")
        expect(page.locator(".answer img")).to_have_count(0)
        expect(page.locator(".answer a")).to_have_attribute("href", "/rehber/#mcp")
        expect(page.locator(".answer .hljs-attr").first).to_have_text('"model"')
        page.context.grant_permissions(["clipboard-read", "clipboard-write"])
        page.locator(".answer .codeBar button").click()
        expect(page.locator(".answer .codeBar button")).to_have_text("Kopyalandı")
        assert (
            page.evaluate("navigator.clipboard.readText()") == '{"model":"demo","active":true}'
        )
        assert requests[0]["data"]["screen"]["items"][1]["number"] == 2
        assert not requests[0]["data"]["results"]
        page.screenshot(path="data/assistant-dialog.png")
        page.get_by_text("Yeni başlayanlar", exact=True).click()
        page.get_by_text("Yanıtları gönder", exact=True).click()
        expect(page.locator(".answer")).to_have_count(2)
        assert requests[1]["data"]["conversation"][0]["answer"].startswith("Kamera")
        page.get_by_label("Asistanı kapat").click()
        page.keyboard.press("Escape")
        page.locator("nav").get_by_text("Medya analizi").click()
        page.screenshot(path="data/media-options.png")
        page.get_by_label("Video seç", exact=True).select_option("sample2")
        expect(page.locator(".inspector")).to_contain_text("Kamera ayarları")
        page.locator(".chatFab").click()
        page.locator(".chatView input[type=file]").set_input_files(
            {"name": "notes.txt", "mimeType": "text/plain", "buffer": b"test upload"}
        )
        page.locator(".chatView textarea").fill("Dosyayı oku")
        page.locator(".chatView textarea").press("Enter")
        expect(page.locator(".answer")).to_have_count(3)
        assert requests[2]["data"]["attachment"]["analysis"]["text"] == "test upload"
        assert requests[2]["data"]["screen"]["video_id"] == "sample2"
        page.get_by_label("Yeni sohbet").click()
        expect(page.locator(".answer")).to_have_count(0)
        page.get_by_label("Sohbet geçmişi").select_option(index=1)
        expect(page.locator(".answer")).to_have_count(3)
        page.set_viewport_size({"width": 390, "height": 820})
        page.screenshot(path="data/assistant-phone.png")
        assert page.evaluate("document.documentElement.scrollWidth") <= 390
        page.get_by_label("Asistanı kapat").click()
        page.locator(".sourceBox button").filter(has_text="YouTube").click()
        link = page.locator(".sourceBox input")
        link.fill("https://example.org/watch?v=abcdefghij0")
        link.press("Enter")
        expect(page.locator(".sourceBox [role=alert]")).to_be_visible()
        page.route(
            "**/videos/abcdefghij0/comments",
            lambda route: route.fulfill(
                json={
                    "items": [{"text": "Test audience", "comment": "xyz", "number": 1}],
                    "counts": {"question": 1},
                }
            ),
        )
        link.fill("https://youtube.com/shorts/abcdefghij0?si=demo")
        link.press("Enter")
        expect(page.locator(".inspector")).to_contain_text("Test audience")
        assert not errors
        browser.close()
        model.shutdown()


def test_provider_setup(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENTUBE_VAULT", str(tmp_path / "vault"))
    with sync_playwright() as pw, server(tmp_path) as url:
        chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
        browser = pw.chromium.launch(channel="chrome" if chrome.exists() else None)
        page = browser.new_page(viewport={"width": 1366, "height": 900})
        page.set_default_timeout(6500)
        page.goto(url)
        page.locator("nav").get_by_text("Ayarlar", exact=True).click()
        form = page.locator(".providerForm")
        provider = form.locator("select").first
        expect(provider.locator("option")).to_have_count(62)
        provider.select_option("Anthropic · Claude")
        expect(form.locator('input[type="url"]')).to_have_value("https://api.anthropic.com/v1")
        form.locator("input[type=password]").fill("temporary")
        provider.select_option("Google Gemini")
        expect(form.locator("input[type=password]")).to_have_value("")
        page.screenshot(path="data/providers-desktop.png")
        provider.select_option("custom")
        form.locator("input[type=url]").fill("https://example.org/v1")
        form.locator("input[type=password]").fill("fixture")
        form.get_by_placeholder("Özel sağlayıcı").fill("Workspace")
        page.route(
            "**/providers/0/models", lambda route: route.fulfill(json=["mock-v1", "mock-v2"])
        )
        form.get_by_text("Modelleri listele").click()
        form.get_by_label("Model seç").select_option("mock-v2")
        form.get_by_text("Kaydet", exact=True).click()
        expect(form.get_by_role("status")).to_have_text("İşlem tamamlandı")
        page.locator(".chatFab.ready").click()
        expect(page.locator(".composer select")).to_contain_text("Workspace · mock-v2")
        page.get_by_label("Asistanı kapat").click()
        page.reload()
        page.locator("nav").get_by_text("Ayarlar", exact=True).click()
        expect(provider).to_have_value("custom")
        expect(form.locator("input[type=password]")).to_have_value("")
        page.set_viewport_size({"width": 390, "height": 820})
        assert page.evaluate("document.documentElement.scrollWidth") <= 390
        page.screenshot(path="data/providers-mobile.png", full_page=True)
        browser.close()


def test_product_tour(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENTUBE_LANDING", "1")
    with sync_playwright() as pw, server(tmp_path) as url:
        chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
        browser = pw.chromium.launch(channel="chrome" if chrome.exists() else None)
        for locale, lang in [("tr-TR", "tr"), ("en-US", "en")]:
            page = browser.new_page(
                locale=locale,
                viewport={"width": 390, "height": 844},
                permissions=["clipboard-read", "clipboard-write"],
            )
            page.goto(url)
            expect(page.locator("html")).to_have_attribute("lang", lang)
            page.locator(".ghost").click()
            movie = "/launch/" + ("en/" if lang == "en" else "") + "opentube.mp4"
            expect(page.locator("video")).to_have_attribute("src", movie)
            assert (
                page.request.get(url + movie, headers={"Range": "bytes=0-120"}).status == 206
            )
            page.keyboard.press("Escape")
            expect(page.locator("dialog")).to_have_count(0)
            page.locator(".switcher button").nth(2).click()
            expect(page.locator(".capture img")).to_have_attribute(
                "src", movie.replace("opentube.mp4", "comments.png")
            )
            page.locator(".promptChoices button").nth(2).click()
            page.locator(".agents .copyBox button").click()
            expect(page.locator(".agents .copyBox button")).to_have_text(
                "Copied" if lang == "en" else "Kopyalandı"
            )
            assert "detect_outliers" in page.evaluate("navigator.clipboard.readText()")
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            page.locator(".agents .under").click()
            expect(page.locator("#mcp")).to_contain_text("codex mcp add")
            page.locator("input").fill("mcp")
            expect(page.locator("aside a")).to_have_count(1)
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            page.locator(".language").click()
            other = "en" if lang == "tr" else "tr"
            expect(page.locator("html")).to_have_attribute("lang", other)
            page.locator("header .logo").click()
            expect(page.locator(".ghost")).to_contain_text(
                "Watch film" if other == "en" else "Filmi izle"
            )
            page.locator(".mint").click()
            page.locator(".trySample").click()
            expect(page.locator("tbody tr").first).to_contain_text(
                "8.5×" if other == "en" else "8,5×"
            )
            page.close()
        browser.close()


def test_video_link_and_subtitles(tmp_path):
    with sync_playwright() as pw, server(tmp_path) as url:
        chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
        browser = pw.chromium.launch(channel="chrome" if chrome.exists() else None)
        page = browser.new_page(viewport={"width": 540, "height": 800})
        page.set_default_timeout(6000)
        page.route(
            "**/videos/abcdefghij0/comments",
            lambda r: r.fulfill(
                json={"items": [{"text": "Hello viewer"}], "counts": {"question": 0}}
            ),
        )

        def caption(route):
            translated = "target=tr" in route.request.url
            route.fulfill(
                json={
                    "tracks": [
                        {
                            "key": "manual:fr",
                            "name": "French",
                            "code": "fr",
                            "generated": False,
                        }
                    ],
                    "targets": [{"code": "tr", "name": "Turkish"}],
                    "source": "manual:fr",
                    "target": "tr" if translated else "",
                    "language": "tr" if translated else "fr",
                    "items": [
                        {
                            "start": 1,
                            "text": "Merhaba dünya" if translated else "Bonjour monde",
                        }
                    ],
                }
            )

        page.route("**/videos/abcdefghij0/transcript*", caption)
        page.goto(url + "/app/#video=abcdefghij0")
        view = page.locator(".inspector")
        expect(view).to_contain_text("Hello viewer")
        view.get_by_role("checkbox").check()
        with page.expect_request("**/videos/abcdefghij0/comments"):
            view.get_by_text("Şimdi yenile").click()
        view.locator("button[aria-pressed]").nth(1).click()
        expect(view).to_contain_text("Bonjour monde")
        view.locator(".subtitleTools select").last.select_option("tr")
        expect(view).to_contain_text("Merhaba dünya")
        expect(view).to_contain_text("YouTube otomatik çevirisi")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        browser.close()


def test_companion_popup():
    with sync_playwright() as pw:
        chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
        browser = pw.chromium.launch(channel="chrome" if chrome.exists() else None)
        page = browser.new_page()
        page.set_default_timeout(4000)
        page.route(
            "https://companion.test/*",
            lambda r: r.fulfill(path=Path("extension") / r.request.url.rsplit("/", 1)[-1]),
        )
        page.add_init_script("""window.close=()=>{}; window.chrome ??= {};
            window.chrome.storage={local:{get:async defaults=>defaults,set:async data=>window.saved=data}};
            window.chrome.i18n={getUILanguage:()=>'en'};
            window.chrome.tabs={query:async()=>[{url:'https://www.youtube.com/watch?v=abcdefghij0&list=personal',title:'Sample'}],create:async data=>window.opened=data};
            window.chrome.windows={create:async data=>window.opened=data};""")
        page.goto("https://companion.test/popup.html")
        expect(page.locator("#video")).to_have_text("Sample")
        page.locator("#analyze").click()
        assert (
            page.evaluate("window.opened.url")
            == "http://localhost:3000/app/#video=abcdefghij0"
        )
        page.locator("#profile").select_option("own")
        page.locator("#url").fill("http://example.org")
        page.locator("#analyze").click()
        expect(page.locator("#error")).to_contain_text("HTTPS")
        page.locator("#profile").select_option("hosted")
        expect(page.locator("#url")).to_have_value("https://opentube.com.tr")
        page.locator("#url").fill("https://opentube.com.tr/app/")
        page.locator("#account").click()
        assert page.evaluate("window.opened.url") == "https://opentube.com.tr/app/"
        assert page.evaluate("window.saved.hosted") == "https://opentube.com.tr"
        page.locator("#url").fill("https://workspace.example.org/app/")
        page.locator("#analyze").click()
        assert (
            page.evaluate("window.opened.url")
            == "https://workspace.example.org/app/#video=abcdefghij0"
        )
        assert page.evaluate("window.saved") == {
            "hosted": "https://workspace.example.org",
            "profile": "hosted",
        }
        browser.close()


def test_invitation_link(tmp_path, monkeypatch):
    import secrets

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("OPENTUBE_VAULT", str(tmp_path / "vault"))
    monkeypatch.setenv("OPENTUBE_ACCOUNTS", "1")
    monkeypatch.setenv("OPENTUBE_SECURE_COOKIE", "0")
    monkeypatch.setenv("OPENTUBE_SIGNUP", "invite")
    monkeypatch.setenv("OPENTUBE_WORKER", "0")

    def cli(*args):
        return subprocess.check_output(
            [sys.executable, "-m", "apps.api.accounts", *args], text=True
        ).strip()

    with sync_playwright() as pw, server(tmp_path) as url:
        chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
        browser = pw.chromium.launch(channel="chrome" if chrome.exists() else None)
        owner = browser.new_page()
        owner.set_default_timeout(6500)
        email = "owner@example.org"
        assert owner.request.post(
            url + "/api/v1/auth/register",
            data={
                "email": email,
                "password": secrets.token_urlsafe(24),
                "invite": cli("invite"),
            },
        ).ok
        cli("grant-invites", email)
        owner.goto(url + "/app/")
        owner.locator("nav").get_by_text("Ayarlar").click()
        expect(
            owner.get_by_label("Sistem e-postaları için bu SMTP hesabını kullan")
        ).to_be_disabled()
        owner.get_by_text("Davet oluştur").click()
        link = owner.locator(".inviteLink input").input_value()
        owner.reload()
        owner.locator("nav").get_by_text("Ayarlar").click()
        owner.get_by_role("button", name="Tekrar kopyala", exact=True).click()
        expect(owner.locator(".inviteLink input")).to_have_value(link)
        guest = browser.new_page()
        guest.set_default_timeout(6500)
        guest.goto(link)
        expect(guest.locator("input[name=invite]")).to_be_visible()
        assert "#" not in guest.url
        guest.locator("input[name=email]").fill("guest@example.org")
        guest.locator("input[name=password]").fill(secrets.token_urlsafe(24))
        guest.locator("form .primary").click()
        expect(guest.locator(".startBanner")).to_be_visible()
        guest.locator("nav").get_by_text("Ayarlar").click()
        expect(guest.locator(".studio h1")).to_have_text("Ayarlar")
        expect(guest.locator(".inviteStats strong").first).to_have_text("3 / 3")
        expect(
            guest.get_by_label("Sistem e-postaları için bu SMTP hesabını kullan")
        ).to_have_count(0)
        for _ in range(3):
            guest.get_by_text("Davet oluştur").click()
        expect(guest.get_by_text("Davet oluştur")).to_be_disabled()
        expect(guest.locator(".inviteStats strong").first).to_have_text("0 / 3")
        guest.on("dialog", lambda d: d.accept())
        guest.locator(".inviteRow").get_by_text("İptal et").first.click()
        expect(guest.locator(".inviteStats strong").first).to_have_text("1 / 3")
        expect(guest.get_by_text("Davet oluştur")).to_be_enabled()
        owner.locator(".invites").get_by_text("Yenile").click()
        expect(owner.locator(".inviteStats strong").first).to_have_text("Sınırsız")
        expect(owner.locator(".inviteStats strong").last).to_have_text("1")
        expect(owner.locator(".inviteRow button")).to_have_count(2)
        expect(owner.locator(".inviteLink")).to_have_count(0)
        from apps.api import accounts
        from packages import connect, tenancy

        with accounts.registry() as db:
            workspace = db.execute(
                "SELECT id FROM accounts WHERE email=?", (email,)
            ).fetchone()[0]
        with tenancy.workspace(workspace):
            connect.store(
                connect.SMTP(
                    host="smtp.resend.com",
                    port=587,
                    security="STARTTLS",
                    username="resend",
                    secret=secrets.token_urlsafe(),
                    sender="info@example.org",
                    recipient=email,
                )
            )
        owner.reload()
        owner.locator("nav").get_by_text("Ayarlar").click()
        selector = owner.get_by_label("Sistem e-postaları için bu SMTP hesabını kullan")
        selector.click()
        expect(
            owner.get_by_text(
                "Şifre sıfırlama ve davetler bu hesaptan gönderiliyor.", exact=False
            )
        ).to_be_visible()
        owner.reload()
        owner.locator("nav").get_by_text("Ayarlar").click()
        expect(selector).to_be_checked()
        owner.get_by_text("Davet oluştur").click()
        expect(owner.get_by_label("Davet alıcısı")).to_be_visible()
        selector.click()
        expect(owner.get_by_label("Davet alıcısı")).to_have_count(0)
        browser.close()


def test_extension_guide_tab(tmp_path):
    with sync_playwright() as pw, server(tmp_path) as url:
        chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
        browser = pw.chromium.launch(channel="chrome" if chrome.exists() else None)
        for path, width in [("/app/", 1366), ("/tanitim/", 390)]:
            page = browser.new_page(locale="tr-TR", viewport={"width": width, "height": 800})
            page.set_default_timeout(6000)
            page.goto(url + path)
            page.get_by_label("Sonraki slayt").click()
            with page.expect_popup() as popup:
                page.get_by_role("link", name="Eklentiyi keşfet").click()
            guide = popup.value
            expect(page).to_have_url(url + path)
            expect(guide).to_have_url(url + "/rehber/#extension")
            expect(guide.locator('aside a[aria-current="location"]')).to_have_attribute(
                "href", "#extension"
            )
            guide.evaluate("document.fonts.ready")
            expect(guide.locator("#extension h2")).to_be_in_viewport()
            expect(guide.locator("#extension .extensionDownload")).to_be_in_viewport()
            guide.locator('aside a[href="#mcp"]').click()
            expect(guide.locator('aside a[aria-current="location"]')).to_have_attribute(
                "href", "#mcp"
            )
            guide.close()
            page.close()
        browser.close()


def test_channel_depth(tmp_path):
    with server(tmp_path) as url, sync_playwright() as pw:
        chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
        browser = pw.chromium.launch(channel="chrome" if chrome.exists() else None)
        data = httpx.get(url + "/api/v1/sample").json()
        data["id"] = "UC" + "a" * 22
        expanded = dict(data, videos=data["videos"] + [dict(data["videos"][0], id="new")])
        for width in [390, 1440]:
            page = browser.new_page(viewport={"width": width, "height": 880})
            page.set_default_timeout(5000)
            page.route("**/api/v1/sample", lambda r: r.fulfill(json=data))
            page.route("**/api/v1/jobs", lambda r: r.fulfill(json={"job_id": "test"}))
            page.route(
                "**/api/v1/jobs/test",
                lambda r: r.fulfill(json={"status": "succeeded", "channel": data["id"]}),
            )
            page.route("**/channels/*/videos", lambda r: r.fulfill(json=expanded))
            page.goto(url)
            page.locator(".trySample").click()
            page.get_by_label("Kanal tarama sınırı").select_option("1000")
            with page.expect_request("**/api/v1/jobs") as job:
                page.get_by_text("Daha fazla tara", exact=True).click()
            assert job.value.post_data_json == dict(
                query="https://www.youtube.com/channel/" + data["id"],
                limit=1000,
                shorts=False,
                lang="tr",
            )
            page.get_by_text("1 yeni video eklendi").wait_for()
            assert page.evaluate("document.documentElement.scrollWidth") <= width
            page.close()


def test_recovery_and_creator_brief(tmp_path, monkeypatch):
    import secrets

    monkeypatch.setenv("OPENTUBE_ACCOUNTS", "1")
    monkeypatch.setenv("OPENTUBE_SIGNUP", "open")
    monkeypatch.setenv("OPENTUBE_SECURE_COOKIE", "0")
    monkeypatch.setenv("OPENTUBE_WORKER", "0")
    monkeypatch.setenv("OPENTUBE_VAULT", str(tmp_path / "vault"))
    with sync_playwright() as pw, server(tmp_path) as url:
        chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
        browser = pw.chromium.launch(channel="chrome" if chrome.exists() else None)
        page = browser.new_page(viewport={"width": 390, "height": 840})
        page.set_default_timeout(6000)
        page.goto(url + "/app/")
        page.get_by_text("Şifremi unuttum").click()
        page.locator("input[name=email]").fill("unknown@example.org")
        page.locator(".access .primary").click()
        expect(page.get_by_role("status")).to_contain_text("30 dakika")
        page.goto(url + "/app/?reset=1#reset=" + secrets.token_urlsafe(32))
        expect(page.get_by_text("Yeni şifreyi tekrarla")).to_be_visible()
        assert "#" not in page.url
        page.locator("[name=password]").fill(secrets.token_urlsafe(24))
        page.locator("[name=confirm]").fill(secrets.token_urlsafe(24))
        page.locator(".access .primary").click()
        expect(page.get_by_role("alert")).to_contain_text("eşleşmiyor")
        page.get_by_text("Girişe dön").click()
        page.locator(".access .switch").first.click()
        page.locator(".access summary").click()
        expect(page.locator("input[name=examples]")).to_be_visible()
        page.locator("input[name=email]").fill("person@example.org")
        page.locator("input[name=password]").fill(secrets.token_urlsafe(24))
        page.route(
            "**/api/v1/creator",
            lambda route: route.fulfill(
                json={
                    "goal": {"examples": "@coffee", "keywords": "espresso", "lang": "tr"},
                    "started": 1700000000,
                    "pending": False,
                    "result": {
                        "failed": [],
                        "groups": [
                            {
                                "name": "Coffee",
                                "example": True,
                                "id": "abc",
                                "videos": [
                                    {
                                        "id": "abcdefghij0",
                                        "title": "Espresso nasıl yapılır?",
                                        "views": 1100,
                                    },
                                    {
                                        "id": "abcdefghij1",
                                        "title": "3 Espresso hatası",
                                        "views": 4000,
                                    },
                                    {"id": "abcdefghij2", "title": "Kahve", "views": 500},
                                ],
                            }
                        ],
                    },
                }
            ),
        )
        page.route(
            "**/videos/abcdefghij1/thumbnail",
            lambda r: r.fulfill(
                json={"contrast": 65, "colors": ["#ff0000"], "ocr": "ESPRESSO"}
            ),
        )
        page.route("https://i.ytimg.com/**", lambda r: r.abort())
        page.locator(".access .primary").click()
        brief = page.locator(".creator .brief")
        expect(brief).to_contain_text("Belirgin açık-koyu farkı")
        expect(brief).to_contain_text("espresso ×2")
        expect(brief).to_contain_text("3 Espresso hatası")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        browser.close()

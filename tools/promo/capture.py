"""Capture synthetic Atlas Films data in a temporary standalone workspace."""

import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path.cwd()))
from packages import media  # noqa: E402

sys.path.insert(0, str(Path("tests").resolve()))
from test_browser import server  # noqa: E402


def capture():
    en = "en" in sys.argv
    folder = Path("apps/web/public/launch")
    if en:
        folder = folder / "en"
    folder.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        os.environ["OPENTUBE_VAULT"] = str(Path(tmp) / "vault")
        os.environ["OPENTUBE_WORKER"] = "0"
        os.environ["OPENTUBE_ACCOUNTS"] = "0"
        with server(tmp) as url:
            chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
            browser = pw.chromium.launch(channel="chrome" if chrome.exists() else None)
            page = browser.new_page(viewport={"width": 1440, "height": 990})
            page.set_default_timeout(8000)
            page.add_init_script("localStorage.lang='" + ("en" if en else "tr") + "'")
            if en:
                # Localize only the synthetic fixture for the English product shoot.
                def translate(route):
                    response = route.fetch()
                    data = response.json()
                    if "videos" in data:
                        for video in data["videos"]:
                            idx = int(video["id"].removeprefix("sample"))
                            video["title"] = [
                                "Seven days in Iceland",
                                "Sunrise in the Dolomites",
                                "Chasing the northern lights",
                                "Hidden bays of Norway",
                                "Camping in Patagonia",
                                "Faroe Islands guide",
                                "A solo hike in the Alps",
                                "A night in Lofoten",
                                "Valley in the mist",
                                "A trip to Cappadocia",
                                "Autumn in Japan",
                                "Atlas Mountains",
                                "A day in the desert",
                                "Black Sea highlands",
                                "Arctic Circle",
                                "Along the fjords",
                                "48 hours in a cabin",
                                "Canyon trail",
                            ][idx]
                    route.fulfill(response=response, json=data)

                page.route("**/api/v1/sample", translate)

                def comments(route):
                    response = route.fetch()
                    body = (
                        response.text()
                        .replace(
                            "Kuzey ışıklarını nasıl çektiniz?",
                            "How did you film the northern lights?",
                        )
                        .replace("Kamera ayarları neler?", "What camera settings did you use?")
                    )
                    data = json.loads(body)
                    data.update(media.language(data["items"]))
                    route.fulfill(response=response, json=data)

                page.route("**/videos/sample2/comments", comments)
            page.goto(url + "/app/")
            page.locator(".trySample").click()
            expect(page.locator("tbody tr").first).to_contain_text("8.5×" if en else "8,5×")
            page.evaluate("document.fonts.ready")

            def shot(name):
                page.screenshot(path=str(folder / (name + ".png")), animations="disabled")

            shot("overview")
            page.get_by_text("Follow" if en else "Takip et", exact=True).click()
            expect(page.get_by_text("Following" if en else "Takip ediliyor")).to_be_visible()

            def go(name):
                page.locator("nav").get_by_text(name, exact=True).click()

            go("Outliers" if en else "Öne çıkanlar")
            expect(page.locator("tbody tr")).to_have_count(1)
            shot("outlier")
            page.locator(".video-link").first.click()
            page.get_by_text("Comments" if en else "Yorumlar", exact=True).click()
            expect(page.locator("dialog")).to_contain_text(
                "What camera settings" if en else "Kamera ayarları"
            )
            shot("comments")
            page.keyboard.press("Escape")
            go("Discover" if en else "Keşfet")
            expect(page.locator(".hit")).to_have_count(18)
            shot("discover")
            go("Automations" if en else "Otomasyonlar")
            page.get_by_text("Preview" if en else "Önizle", exact=True).click()
            expect(page.locator(".preview")).to_contain_text("Europe/Istanbul")
            shot("rules")
            page.set_viewport_size({"width": 1440, "height": 930})
            page.goto(url + "/tanitim/")
            expect(page.locator(".heroGraphic")).to_be_visible()
            page.evaluate("document.fonts.ready")
            Path("data").mkdir(exist_ok=True)
            page.screenshot(
                path="data/site-preview-en.png" if en else "data/site-preview.png",
                animations="disabled",
            )
            browser.close()


if __name__ == "__main__":
    capture()

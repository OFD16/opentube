"""Browser test using temporary accounts, ports and Docker volumes."""

import os
import secrets
import socket
import subprocess
from pathlib import Path
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


def main():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    project = "opentube-accounts-test-" + uuid4().hex[:12]
    url = f"http://127.0.0.1:{port}"
    env = dict(os.environ, OPENTUBE_ACCOUNTS_PORT=str(port), OPENTUBE_SIGNUP="open")

    def compose(*args):
        subprocess.run(
            ["docker", "compose", "-p", project, "-f", "compose.accounts.yaml", *args],
            env=env,
            check=True,
        )

    def authenticate(page, email, password, register=True):
        page.goto(url)
        if register:
            page.locator(".access .switch").click()
        page.locator("[name=email]").fill(email)
        page.locator("[name=password]").fill(password)
        page.locator(".access form button").click()
        expect(page.locator(".signout").first).to_have_attribute("title", email, timeout=10000)

    try:
        compose("up", "-d", "--build", "--wait", "--wait-timeout", "120")
        with sync_playwright() as pw:
            chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
            browser = pw.chromium.launch(channel="chrome" if chrome.exists() else None)
            a, b = browser.new_page(), browser.new_page()
            pw1 = secrets.token_urlsafe(24)
            authenticate(a, "alice@example.org", pw1)
            authenticate(b, "bob@example.org", secrets.token_urlsafe(24))
            api = url + "/api/v1/"
            assert a.request.put(api + "channels/demo/watch", data={"followed": True}).ok
            token = a.request.post(api + "automations/preview", data={"name": "Alice"}).json()[
                "token"
            ]
            assert b.request.post(api + "automations/confirm/" + token).status == 409
            assert a.request.post(api + "automations/confirm/" + token).ok
            compose("up", "-d", "--force-recreate", "--wait")
            assert len(a.request.get(api + "channels").json()) == 1
            assert b.request.get(api + "channels").json() == []
            assert b.request.get(api + "automations").json()["rules"] == []
            assert a.request.post(api + "storage/backup").body().startswith(b"SQLite format 3")
            a.locator(".signout").first.click()
            expect(a.locator(".access")).to_be_visible()
            assert a.request.get(api + "channels").status == 401
            authenticate(a, "alice@example.org", pw1, False)
            assert len(a.request.get(api + "channels").json()) == 1
            browser.close()
            print("Account isolation, persistence, backup, sign out and sign in passed")
    finally:
        compose("down", "-v")


if __name__ == "__main__":
    main()

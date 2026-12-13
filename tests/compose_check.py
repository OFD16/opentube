"""Exercise a disposable Compose project, keeping the developer's data untouched."""

import json
import os
import socket
import subprocess
from urllib.request import Request, urlopen
from uuid import uuid4


def main():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    project = "opentube-test-" + uuid4().hex[:12]
    env = {**os.environ, "OPENTUBE_PORT": str(port), "OPENTUBE_WORKER": "0"}

    def compose(*args):
        subprocess.run(["docker", "compose", "-p", project, *args], env=env, check=True)

    def get(path, body=None):
        payload = None if body is None else json.dumps(body).encode()
        req = Request(
            f"http://127.0.0.1:{port}" + path,
            data=payload,
            method="GET" if body is None else "PUT",
            headers={"Content-Type": "application/json"},
        )
        with urlopen(req, timeout=10) as res:
            return res.read()

    compose("config", "--quiet")
    try:
        compose("up", "-d", "--build", "--wait", "--wait-timeout", "120")
        assert json.loads(get("/health/ready"))["ok"]
        assert b"OpenTube" in get("/")
        assert json.loads(get("/api/v1/channels")) == []
        saved = json.loads(get("/api/v1/channels/demo/watch", {"followed": True}))
        assert saved["followed"] and any(v["score"] == 8.5 for v in saved["videos"])
        assert get("/api/v1/reports/demo").startswith(b"%PDF")

        def storage(*args):
            compose(
                "exec", "-T", "opentube", ".venv/bin/python", "-m", "apps.api.storage", *args
            )

        storage("backup", "/app/data/check.db")
        compose("up", "-d", "--force-recreate", "--wait", "--wait-timeout", "120")
        assert json.loads(get("/api/v1/channels/demo/videos")) == saved
        compose(
            "exec",
            "-T",
            "-e",
            "DATA_DIR=/app/data/restore",
            "opentube",
            ".venv/bin/python",
            "-m",
            "apps.api.storage",
            "restore",
            "/app/data/check.db",
        )
        compose(
            "exec",
            "-T",
            "-e",
            "DATA_DIR=/app/data/restore",
            "opentube",
            ".venv/bin/python",
            "-c",
            "from apps.api.main import videos; assert videos('demo')['followed']",
        )
        print("Container persistence, PDF and recovery passed.")
    finally:
        compose("down", "--volumes", "--rmi", "local")


if __name__ == "__main__":
    main()

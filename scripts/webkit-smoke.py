#!/usr/bin/env python3
"""Build and exercise the local reader in an isolated WKWebView fixture server."""

from __future__ import annotations

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import urllib.error
import urllib.request
import uuid


ROOT = Path(__file__).resolve().parents[1]


def free_port() -> int:
    while True:
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        if port != 8765:
            return port


def request(
    base: str, path: str, *, method: str = "GET", body: bytes | None = None, content_type: str | None = None
) -> bytes:
    headers = {"Content-Type": content_type} if content_type else {}
    call = urllib.request.Request(base + path, data=body, headers=headers, method=method)
    with urllib.request.urlopen(call, timeout=15) as response:
        return response.read()


def add_fixture_book(base: str) -> str:
    pdf = request(base, "/test-fixture.pdf")
    boundary = "book-keeper-smoke-" + uuid.uuid4().hex
    body = (
        (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="webkit-smoke.pdf"\r\n'
            "Content-Type: application/pdf\r\n\r\n"
        ).encode()
        + pdf
        + f"\r\n--{boundary}--\r\n".encode()
    )
    prepared = json.loads(
        request(
            base,
            "/api/books/prepare",
            method="POST",
            body=body,
            content_type=f"multipart/form-data; boundary={boundary}",
        )
    )
    created = json.loads(
        request(
            base,
            "/api/books",
            method="POST",
            body=json.dumps(
                {
                    "token": prepared["token"],
                    "included_pages": prepared["included_pages"],
                    "ingest_model": "fake-a",
                }
            ).encode(),
            content_type="application/json",
        )
    )
    return created["id"]


def wait_for_server(base: str, server: subprocess.Popen[bytes]) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError(f"Fixture server exited with status {server.returncode}")
        try:
            if json.loads(request(base, "/api/health"))["status"] == "ok":
                return
        except (OSError, urllib.error.URLError):
            time.sleep(0.2)
    raise TimeoutError("Fixture server did not become healthy")


def main() -> None:
    subprocess.run(["npm", "--prefix", str(ROOT / "frontend"), "run", "build"], check=True)
    with TemporaryDirectory(prefix="book-keeper-webkit-smoke-") as temp:
        binary = Path(temp) / "webkit-smoke"
        subprocess.run(
            [
                "swiftc",
                "-module-cache-path",
                str(Path(temp) / "swift-module-cache"),
                "-o",
                str(binary),
                str(ROOT / "scripts" / "webkit-smoke.swift"),
            ],
            check=True,
        )
        port = free_port()
        base = f"http://127.0.0.1:{port}"
        env = os.environ.copy()
        env.update({"BOOK_STUDY_TEST_PORT": str(port), "TMPDIR": temp})
        env.pop("ANTHROPIC_API_KEY", None)
        env.pop("OPENAI_API_KEY", None)
        server = subprocess.Popen(
            [str(ROOT / ".venv" / "bin" / "python"), "tests/test_server.py"], cwd=ROOT / "frontend", env=env
        )
        try:
            wait_for_server(base, server)
            book_id = add_fixture_book(base)
            subprocess.run([str(binary), base + "/", book_id], check=True, timeout=45)
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)


if __name__ == "__main__":
    try:
        main()
    except (
        OSError,
        RuntimeError,
        subprocess.CalledProcessError,
        subprocess.TimeoutExpired,
        urllib.error.URLError,
        ValueError,
        KeyError,
    ) as error:
        print(f"WebKit smoke failed: {error}", file=sys.stderr)
        raise SystemExit(1) from error

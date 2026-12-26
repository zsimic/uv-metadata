import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from runez.conftest import cli, ClickRunner

from uv_metadata import main

__all__ = ["cli"]

ClickRunner.default_main = main
SAMPLES = Path(__file__).parent / "samples"


class LocalIndex(BaseHTTPRequestHandler):
    """
    Package index that has the archives in `tests/samples/`, and proxy that refuses to go anywhere else.

    A server rather than mocks: most requests come from `uv` and `git`, mocks only see those made by this process.
    """

    protocol_version = "HTTP/1.1"

    def do_GET(self):
        folder, _, name = self.path.strip("/").partition("/")
        if folder == "simple":
            links = [f'<a href="/files/{p.name}">{p.name}</a>' for p in SAMPLES.iterdir() if p.is_file() and project_name(p) == name]
            self.reply(200 if links else 404, "\n".join(links).encode(), content_type="text/html")

        elif folder == "files" and (SAMPLES / name).is_file():
            self.reply_with_range((SAMPLES / name).read_bytes())

        else:
            self.refuse()

    do_HEAD = do_GET

    def refuse(self):
        self.close_connection = True
        self.reply(403, f"No network in tests: {self.path}".encode())

    do_CONNECT = refuse  # What a proxy gets for https:// URLs

    def reply_with_range(self, content: bytes):
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if not m:
            return self.reply(200, content)

        first, last = m.groups()
        start = int(first) if first else max(0, len(content) - int(last))
        end = min(int(last), len(content) - 1) if first and last else len(content) - 1
        return self.reply(206, content[start : end + 1], content_range=f"bytes {start}-{end}/{len(content)}")

    def reply(self, status: int, body: bytes, **headers):
        self.send_response(status)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(len(body)))
        for k, v in headers.items():
            self.send_header(k.replace("_", "-"), v)

        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def log_message(self, format, *args):
        """Keep stderr for what the tests check"""


def project_name(path: Path) -> str:
    """Normalized name of the project that archive `path` is for"""
    return re.sub(r"[-_.]+", "-", re.split(r"-\d", path.name)[0]).lower()


@pytest.fixture(scope="session", autouse=True)
def local_index(tmp_path_factory):
    """URL of the local index, the only place that the tests, `uv` and `git` can reach"""
    with ThreadingHTTPServer(("127.0.0.1", 0), LocalIndex) as server, pytest.MonkeyPatch.context() as mp:
        url = f"http://127.0.0.1:{server.server_port}"
        for name in ("http_proxy", "https_proxy", "all_proxy"):
            mp.setenv(name, url)
            mp.setenv(name.upper(), url)

        mp.setenv("no_proxy", "127.0.0.1")
        mp.setenv("NO_PROXY", "127.0.0.1")
        mp.setenv("UV_CACHE_DIR", str(tmp_path_factory.mktemp("uv-cache")))  # The user's cache could hide a request
        mp.setenv("UV_DEFAULT_INDEX", f"{url}/simple/")
        mp.setenv("UV_HTTP_RETRIES", "0")
        mp.setenv("UV_NO_CONFIG", "1")
        mp.setenv("UV_NO_GITHUB_FAST_PATH", "1")  # Otherwise uv asks api.github.com first
        mp.setenv("UV_PYTHON_DOWNLOADS", "never")
        threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
        yield url
        server.shutdown()

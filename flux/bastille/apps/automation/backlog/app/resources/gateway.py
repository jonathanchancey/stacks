import json
import logging
import re
import select
import socket
import threading
import time
from base64 import b64decode
from http.client import HTTPConnection, HTTPException, parse_headers
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote

from board_git import Board

HOST = "backlog.chancey.dev"
ORIGIN = f"https://{HOST}"
BACKEND = ("127.0.0.1", 6420)
BACKEND_HOST = f"{BACKEND[0]}:{BACKEND[1]}"
REVISION_HEADER = "X-Board-Revision"
SCRIPT_URL = "/__board/revision.js"
SCRIPT = Path(__file__).with_name("revision.js")
MAX_BODY = 4 * 1024 * 1024

RECORD = r"[a-zA-Z0-9][a-zA-Z0-9_.-]*"
TASK_ID = r"(?:[a-zA-Z]+-)?[0-9]+(?:\.[0-9]+)*|[a-zA-Z]+-[a-zA-Z0-9]+(?:[._-][a-zA-Z0-9]+)*"
TASK_ID = f"(?:{TASK_ID})"
PAGES = re.compile(
    r"/(?:(?:tasks|board|flow|documentation|decisions)(?:/[^/]+)*/?|"
    r"(?:architecture|milestones|drafts|statistics|settings)/?)?"
)
BUNDLE_ASSET = re.compile(r"/[a-zA-Z0-9_.-]+\.(?:js|css|woff2?|ttf|png|svg|ico)")
BOARD_ASSET = re.compile(r"/assets/[a-zA-Z0-9_.-]+\.(?:png|jpe?g|gif|webp|avif|svg|pdf)", re.IGNORECASE)
API = {
    "GET": re.compile(
        r"/api/(?:workspace|version|status|statuses|config|overview|search|statistics|"
        r"groma/status|decision-statuses|drafts|docs|decisions|milestones(?:/archived)?|"
        rf"tasks(?:/cleanup|/duplicates)?|tasks?/{TASK_ID}|"
        rf"(?:docs?|decisions?|milestones)/{RECORD})"
    ),
    "POST": re.compile(
        r"/api/(?:tasks|docs|decisions|milestones|tasks/(?:reorder|move|cleanup/execute|duplicates)|"
        rf"tasks/{TASK_ID}/(?:archive|restore|delete|demote|promote-answer)|"
        rf"drafts/{TASK_ID}/(?:promote|restore|delete)|"
        rf"(?:docs|decisions|milestones)/{RECORD}/(?:archive|restore|delete)|"
        rf"decisions/{RECORD}/(?:accept|reject|supersede))"
    ),
    "PUT": re.compile(rf"/api/(?:tasks/{TASK_ID}|(?:docs|decisions|milestones)/{RECORD})"),
    "DELETE": re.compile(rf"/api/(?:docs|decisions|milestones)/{RECORD}"),
}
GROMA_DISABLED = {
    "cliInstalled": False,
    "needsUpgrade": False,
    "architectureInitialized": False,
    "running": False,
    "canInstall": False,
    "installer": {"detectedSource": "binary", "manager": None, "command": None},
    "releasesUrl": "https://github.com/MrLesk/groma.md/releases/latest",
}
LOG = logging.getLogger("backlog-gateway")


def request_backend(method, target, body=None, content_type=None, timeout=25):
    headers = {"Host": BACKEND_HOST}
    if content_type:
        headers["Content-Type"] = content_type
    if method not in ("GET", "HEAD"):
        headers["Origin"] = f"http://{BACKEND_HOST}"
    connection = HTTPConnection(*BACKEND, timeout=timeout)
    try:
        connection.request(method, target, body, headers)
        response = connection.getresponse()
        return response.status, response.headers, response.read()
    finally:
        connection.close()


class Gateway(ThreadingHTTPServer):
    def __init__(self, address, board):
        super().__init__(address, Handler)
        self.board = board
        self.lock = threading.Lock()
        self.synced = True
        self.needs_restore = False
        self.backend_uncertain = False

    def restore(self):
        self.needs_restore = True
        self.board.restore()
        self.needs_restore = False

    def refresh(self):
        if self.needs_restore:
            self.restore()
        try:
            self.board.refresh()
        except Exception:
            self.synced = False
            self.restore()
            raise
        self.synced = True

    def sync_forever(self):
        while True:
            time.sleep(30)
            with self.lock:
                if self.backend_uncertain:
                    return
                try:
                    self.refresh()
                except Exception:
                    LOG.error("board refresh failed")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "backlog-gateway"
    sys_version = ""

    def setup(self):
        self.request.settimeout(10)
        super().setup()

    def log_request(self, code="-", size="-"):
        pass

    def log_error(self, format, *args):
        LOG.warning("http request failed")

    def send_payload(self, status, body, content_type, revision=None, reload=False, sandbox=False, encoding=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Connection", "close")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if revision is not None:
            self.send_header(REVISION_HEADER, revision)
        if reload:
            self.send_header("X-Board-Reload", "1")
        if sandbox:
            self.send_header("Content-Security-Policy", "sandbox; default-src 'none'")
        if encoding:
            self.send_header("Content-Encoding", encoding)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD" and body:
            self.wfile.write(body)

    def reply(self, status, payload, **options):
        self.send_payload(status, json.dumps(payload).encode(), "application/json", **options)

    def fail(self, status, message, **options):
        self.reply(status, {"error": message}, **options)

    def health(self):
        try:
            status, _, body = request_backend("GET", "/api/status", timeout=2)
            if (
                self.server.synced
                and not self.server.backend_uncertain
                and status == 200
                and json.loads(body).get("initialized")
            ):
                return self.reply(200, {"ok": True})
        except (HTTPException, OSError, ValueError):
            pass
        self.fail(503, "board server is unavailable")

    def read_body(self):
        lengths = self.headers.get_all("Content-Length", [])
        if self.headers.get_all("Transfer-Encoding") or len(lengths) > 1:
            self.close_connection = True
            self.fail(400, "invalid request framing")
            return None
        raw_length = lengths[0] if lengths else "0"
        if not re.fullmatch(r"[0-9]{1,9}", raw_length):
            self.close_connection = True
            self.fail(400, "invalid content length")
            return None
        length = int(raw_length)
        if length > MAX_BODY:
            self.close_connection = True
            self.fail(413, "request is too large")
            return None
        body = self.rfile.read(length)
        if len(body) == length:
            return body
        self.close_connection = True
        self.fail(400, "incomplete request body")
        return None

    def do_request(self):
        # each handler accepts one request, including early errors with unread bodies.
        self.close_connection = True
        raw_target = self.requestline.split()[1]
        raw_path, sep, query = raw_target.partition("?")
        if raw_target == "/healthz" and self.command in ("GET", "HEAD"):
            return self.health()
        if self.headers.get_all("Host") != [HOST]:
            return self.fail(403, "invalid board host")
        if not raw_path.startswith("/") or raw_path.startswith("//") or re.search(r"[^\x21-\x7e]|#", raw_target):
            return self.fail(400, "invalid board address")
        try:
            path = unquote(raw_path, errors="strict")
        except UnicodeError:
            return self.fail(400, "invalid board address")
        if re.search(r"[\\%\x00-\x1f\x7f]", path) or any(part in (".", "..") for part in path.split("/")):
            return self.fail(400, "invalid board address")

        origins = self.headers.get_all("Origin")
        upgrade = self.headers.get("Upgrade")
        read = self.command in ("GET", "HEAD")
        if upgrade or not read:
            if origins != [ORIGIN]:
                return self.fail(403, "board writes and sockets require the board origin")
        if upgrade:
            if self.command != "GET" or raw_target != "/" or upgrade.lower() != "websocket":
                return self.fail(404, "board route is unavailable")
            if self.server.backend_uncertain or not self.server.synced:
                return self.fail(503, "board is unavailable")
            return self.websocket()

        target = quote(path, safe="/") + sep + query
        shell = read and bool(PAGES.fullmatch(path))
        asset = read and bool(BOARD_ASSET.fullmatch(path))
        if read and path == SCRIPT_URL:
            return self.send_payload(200, SCRIPT.read_bytes(), "text/javascript")
        if read and not asset and BUNDLE_ASSET.fullmatch(path):
            return self.proxy_read(target, shell=False, asset=False)

        allowed = API.get("GET" if read else self.command)
        if not (shell or asset or allowed and allowed.fullmatch(path)):
            return self.fail(404, "board route is unavailable")
        if read:
            with self.server.lock:
                if not self.server.synced or self.server.backend_uncertain:
                    return self.fail(503, "board is unavailable")
                if path == "/api/workspace":
                    return self.reply(200, {"mode": "single"})
                if path == "/api/groma/status":
                    return self.reply(200, GROMA_DISABLED)
                return self.proxy_read(target, shell, asset)

        body = self.read_body()
        if body is None:
            return
        with self.server.lock:
            return self.mutate(target, body)

    do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = do_request

    def proxy_read(self, target, shell, asset):
        try:
            status, headers, body = request_backend("GET", target)
        except (HTTPException, OSError):
            return self.fail(502, "board server did not respond")
        encoding = headers.get("Content-Encoding")
        if shell and status == 200:
            if encoding and encoding.lower() != "identity":
                return self.fail(502, "board shell has an unexpected encoding")
            script = (
                f'<script src="{SCRIPT_URL}" data-revision="{self.server.board.revision}"></script>'
            ).encode()
            body, count = re.subn(rb"<head(?:\s[^>]*)?>", lambda m: m[0] + script, body, count=1, flags=re.I)
            if count != 1:
                return self.fail(502, "board shell is missing its head element")
        self.send_payload(
            status,
            body,
            headers.get("Content-Type", "application/octet-stream"),
            sandbox=asset or status >= 400,
            encoding=encoding,
        )

    def mutate(self, target, body):
        server = self.server
        if not server.synced or server.backend_uncertain:
            return self.fail(503, "board is unavailable. reload after it recovers", reload=True)
        if self.headers.get_all(REVISION_HEADER) != [server.board.revision]:
            return self.fail(409, "the board changed. keep a copy of your edit, then reload the board", reload=True)
        try:
            status, headers, result = request_backend(self.command, target, body, self.headers.get("Content-Type"))
        except (HTTPException, OSError):
            # a lost upstream response can leave a handler still modifying the working tree.
            server.backend_uncertain = True
            LOG.error("board server lost during a mutation")
            return self.fail(503, "the save outcome is unknown. reload after the board recovers", reload=True)

        if not 200 <= status < 300:
            try:
                server.restore()
            except Exception:
                server.synced = False
                LOG.error("board rollback failed")
                return self.fail(503, "board recovery is pending. reload after it recovers", reload=True)
            if status >= 500:
                return self.fail(409, "the board rejected the save. keep a copy of your edit, then reload", reload=True)
            return self.send_payload(status, result, headers.get("Content-Type", "application/json"))

        try:
            server.board.publish()
        except Exception:
            server.synced = False
            LOG.error("board publish failed")
            try:
                server.restore()
                server.refresh()
            except Exception:
                return self.fail(503, "board recovery is pending. reload after it recovers", reload=True)
            return self.fail(409, "the save could not be confirmed. keep a copy of your edit, then reload", reload=True)

        self.send_payload(
            status, result, headers.get("Content-Type", "application/json"), revision=server.board.revision
        )

    def websocket(self):
        keys = self.headers.get_all("Sec-WebSocket-Key", [])
        try:
            valid_key = len(keys) == 1 and len(b64decode(keys[0], validate=True)) == 16
        except ValueError:
            valid_key = False
        if not valid_key or self.headers.get_all("Sec-WebSocket-Version") != ["13"]:
            return self.fail(400, "invalid websocket handshake")

        try:
            upstream = socket.create_connection(BACKEND, timeout=5)
        except OSError:
            return self.fail(502, "board socket is unavailable")
        with upstream:
            try:
                upstream.sendall(
                    (
                        "GET / HTTP/1.1\r\n"
                        f"Host: {BACKEND_HOST}\r\nOrigin: http://{BACKEND_HOST}\r\n"
                        "Connection: Upgrade\r\nUpgrade: websocket\r\n"
                        f"Sec-WebSocket-Key: {keys[0]}\r\nSec-WebSocket-Version: 13\r\n\r\n"
                    ).encode("ascii")
                )
                with upstream.makefile("rb", buffering=0) as stream:
                    status = stream.readline(8192)
                    headers = parse_headers(stream)
                accept = headers.get("Sec-WebSocket-Accept")
                if not status.startswith(b"HTTP/1.1 101 ") or not accept:
                    return self.fail(502, "board socket upgrade failed")
            except (HTTPException, OSError):
                return self.fail(502, "board socket upgrade failed")

            self.send_response(101)
            self.send_header("Upgrade", "websocket")
            self.send_header("Connection", "Upgrade")
            self.send_header("Sec-WebSocket-Accept", accept)
            self.end_headers()
            self.wfile.flush()
            peers = {self.connection: upstream, upstream: self.connection}
            try:
                while ready := select.select(list(peers), [], [], 150)[0]:
                    for source in ready:
                        data = source.recv(65536)
                        if not data:
                            return
                        peers[source].sendall(data)
            except OSError:
                return


def main():
    logging.basicConfig(level=logging.INFO)
    board = Board("git@github.com:jonathanchancey/backlog.git", "/board", "/tmp/git")
    with Gateway(("0.0.0.0", 8080), board) as gateway:
        Path("/board/.ready").touch()
        threading.Thread(target=gateway.sync_forever, daemon=True).start()
        gateway.serve_forever()


if __name__ == "__main__":
    main()

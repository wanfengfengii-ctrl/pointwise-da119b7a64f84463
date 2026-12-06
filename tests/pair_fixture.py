from concurrent.futures import Future
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Lock, Thread

from tests.http_client import Request, mark_request


COURSE_ID = "joint-review"
HOP_HEADERS = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailer", "transfer-encoding", "upgrade", "content-length",
    "proxy-connection",
}


def end_to_end_headers(headers):
    excluded = HOP_HEADERS | {"host"}
    for value in headers.get_all("Connection", []):
        excluded.update(part.strip().lower() for part in value.split(","))
    return [(name, value) for name, value in headers.items() if name.lower() not in excluded]


class _ForwardingHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def forward(self):
        link = self.server.link
        body = None
        length = self.headers.get("Content-Length")
        if length is not None:
            body = self.rfile.read(int(length))

        with link.lock:
            pause = link.pause
        if pause is not None:
            reached, resume = pause
            reached.set()
            if not resume.wait(20):
                self._reply(504, [], b"{}")
                return

        with link.lock:
            target = link.target_port
        if target is None:
            self._reply(502, [], b"{}")
            return
        upstream = HTTPConnection("127.0.0.1", target, timeout=10)
        try:
            upstream.request(self.command, self.path, body, dict(end_to_end_headers(self.headers)))
            with upstream.getresponse() as response:
                status = response.status
                headers = end_to_end_headers(response.headers)
                data = response.read()
        except (HTTPException, OSError):
            self._reply(502, [], b"{}")
            return
        finally:
            upstream.close()

        with link.lock:
            dropped = link.drop
            link.drop = None
        if dropped is not None:
            self.close_connection = True
            dropped.set_result(status)
            return
        self._reply(status, headers, data)

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = forward

    def _reply(self, status, headers, data):
        try:
            self.send_response_only(status)
            for name, value in headers:
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True


class DeskLink:
    """One origin on localhost, with independent controls for each direction."""

    def __init__(self, target_port=None):
        self.lock = Lock()
        self.pause = None
        self.drop = None
        self.target_port = target_port
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _ForwardingHandler)
        self.server.link = self
        self.port = self.server.server_port
        self.url = f"http://127.0.0.1:{self.port}"
        self.thread = Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, exc_type, exc, traceback):
        with self.lock:
            if self.pause is not None:
                self.pause[1].set()
        try:
            self.server.shutdown()
            self.thread.join()
        finally:
            self.server.server_close()

    def set_target(self, port):
        with self.lock:
            self.target_port = port

    def pause_deliveries(self):
        """Return events for observing the first held request and releasing the gate."""
        with self.lock:
            if self.pause is not None and not self.pause[1].is_set():
                raise RuntimeError("deliveries are already paused")
            self.pause = (Event(), Event())
            return self.pause

    def drop_next_reply(self):
        """Return a future for the status of the complete response that was discarded."""
        with self.lock:
            if self.drop is not None:
                raise RuntimeError("a reply drop is already armed")
            self.drop = Future()
            return self.drop


def seed_frame(desk, face):
    def send(request, expected_status):
        status, body = desk.deliver(request)
        if status != expected_status:
            raise AssertionError((request, expected_status, status, body))
        return body

    release = send(Request("POST", "/releases", {
        "course_id": COURSE_ID, "width": 2, "height": 1,
        "required": [[0, 0]], "suggested": [[0, 0]],
    }), 201)
    frame = send(Request("POST", "/frames", {
        "release_id": release["release_id"], "desk_id": desk.desk_id,
        "claim_id": "claim-pair-sample", "face": face,
    }), 201)
    frame_id = frame["frame_id"]
    cell = [0, 0] if face == "front" else [0, 1]
    receipt = send(mark_request(frame_id, "sample-mark", desk.desk_id, cell), 200)
    return frame_id, receipt

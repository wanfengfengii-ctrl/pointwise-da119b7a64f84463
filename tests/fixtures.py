import hashlib
import json
import queue
import subprocess
import sys
import threading
import time
import unittest
from concurrent.futures import Future
from http.client import RemoteDisconnected
from pathlib import Path
from tempfile import TemporaryDirectory

from app.bench.http_service import serve_desk
from tests.http_client import Request, finish_request, mark_request


ROOT = Path(__file__).resolve().parents[1]
DISCONNECTED = (RemoteDisconnected, ConnectionResetError)


class MarkGate:
    def __init__(self, directory: Path):
        self.directory = directory

    def flag(self, frame_id: str, request_id: str, kind: str) -> Path:
        key = json.dumps([frame_id, request_id]).encode('utf-8')
        return self.directory / f'{hashlib.sha256(key).hexdigest()}.{kind}'

    def wait(self, frame_id: str, request_id: str, kind: str) -> None:
        marker = self.flag(frame_id, request_id, kind)
        deadline = time.monotonic() + 10
        while not marker.exists():
            if time.monotonic() >= deadline:
                raise TimeoutError(f'{kind} was not observed for {request_id}')
            time.sleep(0.01)

    def before_mark(self, frame_id: str, request_id: str) -> None:
        if self.flag(frame_id, request_id, 'pause').exists():
            self.flag(frame_id, request_id, 'waiting').touch()
            self.wait(frame_id, request_id, 'release')

    def after_mark(self, frame_id: str, request_id: str) -> bool:
        try:
            self.flag(frame_id, request_id, 'drop').replace(self.flag(frame_id, request_id, 'dropped'))
        except FileNotFoundError:
            return False
        return True


class DeskProcess:
    def __init__(self, directory: Path, desk_id: str):
        self.desk_id = desk_id
        self.database = directory / f'{desk_id}.sqlite3'
        gates = directory / f'{desk_id}-gates'
        gates.mkdir()
        self.gate = MarkGate(gates)
        self.process = None
        self.port = None

    def start(self) -> None:
        if self.process is not None:
            raise RuntimeError('desk is already started')
        self.process = subprocess.Popen(
            [sys.executable, '-B', '-m', 'tests.fixtures', str(self.database),
             self.desk_id, str(self.gate.directory)],
            cwd=ROOT, stdout=subprocess.PIPE, text=True, encoding='utf-8',
        )
        ready = queue.Queue()
        stream = self.process.stdout
        threading.Thread(target=lambda: ready.put(stream.readline()), daemon=True).start()
        try:
            line = ready.get(timeout=10)
            if not line:
                raise RuntimeError(f'{self.desk_id} stopped before listening')
            announcement = json.loads(line)
            if announcement['desk_id'] != self.desk_id:
                raise RuntimeError('unexpected desk at startup')
            self.port = announcement['port']
        except Exception:
            self.stop()
            raise

    def stop(self) -> None:
        if self.process is None:
            return
        try:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=5)
        finally:
            self.process.stdout.close()
            self.process = None
            self.port = None

    def restart(self) -> None:
        self.stop()
        self.start()

    def deliver(self, request: Request) -> tuple[int, dict]:
        if self.port is None:
            raise RuntimeError(f'{self.desk_id} is stopped')
        return request.send(self.port)

    def begin_delivery(self, request: Request) -> Future:
        port = self.port
        if port is None:
            raise RuntimeError(f'{self.desk_id} is stopped')
        pending = Future()

        def send() -> None:
            if pending.set_running_or_notify_cancel():
                try:
                    pending.set_result(request.send(port))
                except Exception as error:
                    pending.set_exception(error)

        threading.Thread(target=send, daemon=True).start()
        return pending

    def arm_pause(self, frame_id: str, request_id: str) -> None:
        for kind in ('waiting', 'release'):
            self.gate.flag(frame_id, request_id, kind).unlink(missing_ok=True)
        self.gate.flag(frame_id, request_id, 'pause').touch()

    def wait_paused(self, frame_id: str, request_id: str) -> None:
        self.gate.wait(frame_id, request_id, 'waiting')

    def release_mark(self, frame_id: str, request_id: str) -> None:
        self.gate.flag(frame_id, request_id, 'pause').unlink(missing_ok=True)
        self.gate.flag(frame_id, request_id, 'release').touch()

    def drop_reply(self, frame_id: str, request_id: str) -> None:
        self.gate.flag(frame_id, request_id, 'dropped').unlink(missing_ok=True)
        self.gate.flag(frame_id, request_id, 'drop').touch()

    def wait_dropped(self, frame_id: str, request_id: str) -> None:
        self.gate.wait(frame_id, request_id, 'dropped')


def lesson(**changes) -> dict:
    fields = {
        'course_id': 'workshop', 'width': 5, 'height': 2,
        'required': [[0, 1], [1, 4]], 'suggested': [[0, 1], [1, 4]],
    }
    fields.update(changes)
    return fields


class DeskTestCase(unittest.TestCase):
    def setUp(self) -> None:
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.desk = self.start_desk('front')

    def start_desk(self, desk_id: str) -> DeskProcess:
        desk = DeskProcess(self.directory, desk_id)
        self.addCleanup(desk.stop)
        desk.start()
        return desk

    def expect(self, request: Request, status: int, *, desk: DeskProcess | None = None) -> dict:
        actual_status, body = (desk or self.desk).deliver(request)
        self.assertEqual(actual_status, status, (request, body))
        return body

    def publish(self, *, desk: DeskProcess | None = None, **changes) -> dict:
        return self.expect(Request('POST', '/releases', lesson(**changes)), 201, desk=desk)

    def claim(
        self, release_id: str, claim_id: str = 'claim', face: str = 'front',
        *, desk: DeskProcess | None = None,
    ) -> dict:
        desk = desk or self.desk
        return self.expect(Request('POST', '/frames', {
            'release_id': release_id, 'desk_id': desk.desk_id, 'claim_id': claim_id, 'face': face,
        }), 201, desk=desk)

    def mark(self, frame_id: str, request_id: str, cell: list[int]) -> dict:
        return self.expect(mark_request(frame_id, request_id, self.desk.desk_id, cell), 200)

    def finish(self, frame_id: str, request_id: str = 'finish') -> dict:
        return self.expect(finish_request(frame_id, request_id), 200)


def _worker() -> None:
    database, desk_id, gate_directory = sys.argv[1:]
    gate = MarkGate(Path(gate_directory))
    serve_desk(database, desk_id, 0, before_mark=gate.before_mark, after_mark=gate.after_mark)


if __name__ == '__main__':
    _worker()

import http.client
import json
from dataclasses import dataclass
from urllib.parse import quote, urlencode


@dataclass(frozen=True)
class Request:
    method: str
    path: str
    body: dict | None = None

    def send(self, port: int) -> tuple[int, dict]:
        connection = http.client.HTTPConnection('127.0.0.1', port, timeout=15)
        try:
            if self.body is None:
                connection.request(self.method, self.path)
            else:
                encoded = json.dumps(self.body).encode('utf-8')
                connection.request(
                    self.method, self.path, body=encoded,
                    headers={'Content-Type': 'application/json'},
                )
            with connection.getresponse() as response:
                return response.status, json.loads(response.read())
        finally:
            connection.close()


def frame_path(frame_id: str, suffix: str) -> str:
    return f'/frames/{quote(frame_id, safe="")}/{suffix}'


def mark_request(frame_id: str, request_id: str, desk_id: str, cell: list[int]) -> Request:
    return Request('POST', frame_path(frame_id, 'marks'), {
        'request_id': request_id, 'desk_id': desk_id, 'desk_cell': cell,
    })


def receipt_request(frame_id: str, request_id: str) -> Request:
    return Request('GET', frame_path(frame_id, f'marks/{quote(request_id, safe="")}'))


def finish_request(frame_id: str, request_id: str) -> Request:
    return Request('POST', frame_path(frame_id, 'finish'), {'request_id': request_id})


def course_pieces_request(course_id: str) -> Request:
    return Request('GET', '/pieces?' + urlencode({'course_id': course_id}))

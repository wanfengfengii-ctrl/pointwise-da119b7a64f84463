import argparse
import json
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

from app.bench.intake import ClaimConflict, UnknownFrame, claim_frame
from app.bench.mounts import InvalidFace
from app.bench.store import initialize_bench_store
from app.finish.issue import IncompletePiece, issue_piece
from app.finish.lookup import PieceNotFound, course_pieces_response, get_finished_piece, piece_response
from app.finish.store import initialize_finish_store
from app.marks.admission import OutsidePattern, WrongDesk, require_own_desk
from app.marks.receipts import ReceiptConflict, ReceiptNotFound, get_original_receipt
from app.marks.recording import OccupiedHole, record_mark
from app.marks.store import initialize_mark_store
from app.review.queries import get_piece_review, review_response
from app.review.store import initialize_review_store
from app.templates.drafts import InvalidDraft
from app.templates.releases import UnknownRelease, publish_release
from app.templates.store import initialize_template_store


class InvalidRequest(ValueError):
    pass


class RouteNotFound(LookupError):
    pass


ERRORS = {
    InvalidRequest: (422, 'invalid_request'),
    InvalidDraft: (422, 'invalid_draft'),
    InvalidFace: (422, 'invalid_face'),
    OutsidePattern: (422, 'outside_pattern'),
    UnknownRelease: (404, 'unknown_release'),
    UnknownFrame: (404, 'unknown_frame'),
    ReceiptNotFound: (404, 'receipt_not_found'),
    PieceNotFound: (404, 'piece_not_found'),
    RouteNotFound: (404, 'route_not_found'),
    ClaimConflict: (409, 'claim_conflict'),
    WrongDesk: (409, 'wrong_desk'),
    ReceiptConflict: (409, 'receipt_conflict'),
    OccupiedHole: (409, 'occupied_hole'),
}


def open_desk_database(database: str) -> sqlite3.Connection:
    db = sqlite3.connect(database, timeout=10, isolation_level=None)
    db.row_factory = sqlite3.Row
    try:
        db.execute('PRAGMA foreign_keys = ON')
    except sqlite3.Error:
        db.close()
        raise
    return db


def initialize_desk_database(database: str) -> None:
    with closing(open_desk_database(database)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        initialize_template_store(db)
        initialize_bench_store(db)
        initialize_mark_store(db)
        initialize_finish_store(db)
        initialize_review_store(db)


def _text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InvalidRequest(f'{name} must be a nonempty string')
    try:
        value.encode('utf-8')
    except UnicodeError as error:
        raise InvalidRequest(f'{name} is not valid Unicode') from error
    return value


class DeskRequestHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self._handle('GET')

    def do_POST(self) -> None:
        self._handle('POST')

    def _handle(self, method: str) -> None:
        try:
            with closing(open_desk_database(self.server.database)) as db:
                result = self._dispatch(db, method)
        except IncompletePiece as error:
            result = (409, {
                'error': 'missing_holes',
                'message': str(error),
                'missing': [cell.pair() for cell in error.missing],
            })
        except tuple(ERRORS) as error:
            status, code = ERRORS[type(error)]
            result = (status, {'error': code, 'message': str(error)})
        if result is None:
            self.close_connection = True
            return
        status, body = result
        self._send(status, body)

    def _send(self, status: int, body: dict) -> None:
        data = json.dumps(body, separators=(',', ':')).encode('utf-8')
        try:
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def _payload(self, *required: str) -> dict:
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if length < 1:
                raise ValueError('expected a body')
            body = json.loads(self.rfile.read(length).decode('utf-8'))
        except (UnicodeError, ValueError) as error:
            raise InvalidRequest('body must be a UTF-8 JSON object') from error
        if not isinstance(body, dict):
            raise InvalidRequest('body must be a JSON object')
        missing = [name for name in required if name not in body]
        if missing:
            raise InvalidRequest('missing fields: ' + ', '.join(missing))
        return body

    def _dispatch(self, db: sqlite3.Connection, method: str) -> tuple[int, dict] | None:
        try:
            url = urlsplit(self.path)
            path = tuple(unquote(part, errors='strict') for part in url.path.split('/')[1:])
        except (ValueError, UnicodeError) as error:
            raise InvalidRequest('invalid URL') from error

        if method == 'POST' and path == ('releases',):
            fields = self._payload('course_id', 'width', 'height', 'required', 'suggested')
            pattern = publish_release(
                db, fields['course_id'], fields['width'], fields['height'],
                fields['required'], fields['suggested'],
            )
            return 201, pattern.response()

        if method == 'POST' and path == ('frames',):
            fields = self._payload('release_id', 'desk_id', 'claim_id', 'face')
            desk_id = _text(fields['desk_id'], 'desk_id')
            require_own_desk(self.server.desk_id, desk_id)
            claim = claim_frame(
                db, _text(fields['release_id'], 'release_id'), desk_id,
                _text(fields['claim_id'], 'claim_id'), _text(fields['face'], 'face'),
            )
            return 201, claim.response()

        if len(path) == 3 and path[0] == 'frames' and method == 'POST':
            if path[2] == 'marks':
                return self._mark(db, path[1])
            if path[2] == 'finish':
                fields = self._payload('request_id')
                piece = issue_piece(db, path[1], _text(fields['request_id'], 'request_id'))
                return 200, piece_response(piece)

        if method == 'GET':
            if len(path) == 4 and path[0] == 'frames' and path[2] == 'marks':
                return 200, get_original_receipt(db, path[1], path[3])
            if len(path) == 2 and path[0] == 'pieces':
                return 200, piece_response(get_finished_piece(db, path[1]))
            if len(path) == 2 and path[0] == 'reviews':
                return 200, review_response(get_piece_review(db, path[1]))
            if path == ('pieces',):
                course_ids = parse_qs(url.query, keep_blank_values=True).get('course_id', [])
                if len(course_ids) != 1:
                    raise InvalidRequest('supply one course_id')
                return 200, course_pieces_response(db, _text(course_ids[0], 'course_id'))
        raise RouteNotFound('route does not exist')

    def _mark(self, db: sqlite3.Connection, frame_id: str) -> tuple[int, dict] | None:
        fields = self._payload('request_id', 'desk_id', 'desk_cell')
        request_id = _text(fields['request_id'], 'request_id')
        desk_id = _text(fields['desk_id'], 'desk_id')
        if self.server.before_mark is not None:
            self.server.before_mark(frame_id, request_id)
        receipt = record_mark(db, frame_id, request_id, desk_id, fields['desk_cell'])
        if self.server.after_mark is not None and self.server.after_mark(frame_id, request_id):
            return None
        return 200, receipt


def serve_desk(
    database: str, desk_id: str, port: int, *, before_mark=None, after_mark=None
) -> None:
    desk_id = _text(desk_id, 'desk_id')
    initialize_desk_database(database)
    with ThreadingHTTPServer(('127.0.0.1', port), DeskRequestHandler) as server:
        server.database = database
        server.desk_id = desk_id
        server.before_mark = before_mark
        server.after_mark = after_mark
        print(json.dumps({'desk_id': desk_id, 'port': server.server_port}), flush=True)
        server.serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(description='Serve one woodworking practice desk')
    parser.add_argument('--database', required=True)
    parser.add_argument('--desk', required=True)
    parser.add_argument('--port', type=int, default=0)
    args = parser.parse_args()
    serve_desk(args.database, args.desk, args.port)


if __name__ == '__main__':
    main()

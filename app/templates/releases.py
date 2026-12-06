import sqlite3
from uuid import uuid4

from app.templates.drafts import validate_draft
from app.templates.store import IssuedPattern, fetch_release, insert_release


class UnknownRelease(LookupError):
    pass


def publish_release(
    db: sqlite3.Connection,
    course_id: object,
    width: object,
    height: object,
    required: object,
    suggested: object,
) -> IssuedPattern:
    draft = validate_draft(course_id, width, height, required, suggested)
    release = IssuedPattern(f'rel-{uuid4().hex}', draft.course_id, draft.grid, draft.holes)
    with db:
        db.execute('BEGIN IMMEDIATE')
        insert_release(db, release)
    return release


def get_release(db: sqlite3.Connection, release_id: str) -> IssuedPattern:
    release = fetch_release(db, release_id)
    if release is None:
        raise UnknownRelease('release does not exist on this desk')
    return release

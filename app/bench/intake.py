import sqlite3
from dataclasses import dataclass
from uuid import uuid4

from app.bench.guidance import GuidanceStep, build_guidance
from app.bench.mounts import Mount, validate_face
from app.bench.store import fetch_mount, find_claim, insert_mount
from app.templates.releases import get_release


class ClaimConflict(ValueError):
    pass


class UnknownFrame(LookupError):
    pass


@dataclass(frozen=True)
class FrameClaim:
    mount: Mount
    guidance: tuple[GuidanceStep, ...]

    def response(self) -> dict:
        return {
            'frame_id': self.mount.frame_id,
            'release_id': self.mount.release_id,
            'desk_id': self.mount.desk_id,
            'claim_id': self.mount.claim_id,
            'face': self.mount.face,
            'guidance': [step.response() for step in self.guidance],
        }


def claim_frame(
    db: sqlite3.Connection,
    release_id: str,
    desk_id: str,
    claim_id: str,
    face: str,
) -> FrameClaim:
    with db:
        db.execute('BEGIN IMMEDIATE')
        mount = find_claim(db, claim_id)
        if mount is not None:
            if (mount.release_id, mount.desk_id, mount.face) != (release_id, desk_id, face):
                raise ClaimConflict('claim_id already names a different claim')
            pattern = get_release(db, mount.release_id)
            return FrameClaim(mount, build_guidance(pattern, mount))

        validate_face(face)
        pattern = get_release(db, release_id)
        mount = Mount(f'frame-{uuid4().hex}', release_id, desk_id, claim_id, face)
        insert_mount(db, mount)
        return FrameClaim(mount, build_guidance(pattern, mount))


def get_mount(db: sqlite3.Connection, frame_id: str) -> Mount:
    mount = fetch_mount(db, frame_id)
    if mount is None:
        raise UnknownFrame('frame does not exist on this desk')
    return mount

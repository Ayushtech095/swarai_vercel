from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.api.deps import DB
from app.models import Melody
from app.schemas.melody import MelodyNote, MelodyOut
from app.services.melody import parse_spec

router = APIRouter(prefix="/melodies", tags=["melodies"])


def to_out(m: Melody) -> MelodyOut:
    notes = parse_spec(m.spec)
    return MelodyOut(
        slug=m.slug,
        title=m.title,
        category=m.category,
        bpm=m.bpm,
        sa_midi=m.sa_midi,
        spec=m.spec,
        note_count=len(notes),
        notes=[MelodyNote(midi=n.midi, beat=n.beat, beats=n.beats) for n in notes],
    )


@router.get("", response_model=list[MelodyOut])
def list_melodies(db: DB) -> list[MelodyOut]:
    return [to_out(m) for m in db.scalars(select(Melody).order_by(Melody.position, Melody.id))]


@router.get("/{slug}", response_model=MelodyOut)
def get_melody(slug: str, db: DB) -> MelodyOut:
    melody = db.scalar(select(Melody).where(Melody.slug == slug))
    if melody is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Melody not found")
    return to_out(melody)

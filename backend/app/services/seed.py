from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.melodies import MELODIES
from app.models import Melody
from app.services.melody import parse_spec


def seed_melodies(db: Session) -> int:
    """Insert or update the built-in melodies. Safe to run on every start."""
    existing = {m.slug: m for m in db.scalars(select(Melody))}
    for position, data in enumerate(MELODIES):
        parse_spec(data["spec"])  # fail fast on a typo
        melody = existing.get(data["slug"]) or Melody(slug=data["slug"])
        for key, value in data.items():
            setattr(melody, key, value)
        melody.position = position
        db.add(melody)
    db.commit()
    return len(MELODIES)

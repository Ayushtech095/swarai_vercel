from pydantic import BaseModel


class MelodyNote(BaseModel):
    midi: int
    beat: float
    beats: float


class MelodyOut(BaseModel):
    slug: str
    title: str
    category: str
    bpm: int
    sa_midi: int
    spec: str
    note_count: int
    notes: list[MelodyNote]

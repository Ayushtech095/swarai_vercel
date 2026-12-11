from datetime import datetime

from pydantic import BaseModel


class MelodyBest(BaseModel):
    melody_slug: str
    melody_title: str
    best_score: float
    takes: int


class SummaryOut(BaseModel):
    total_takes: int
    practice_days: int
    streak_days: int
    longest_streak: int
    average_last_10: float | None
    last_take_at: datetime | None
    personal_bests: list[MelodyBest]


class HistoryPoint(BaseModel):
    take_id: int
    score: float
    created_at: datetime


class WeakNote(BaseModel):
    degree: int  # semitones above Sa, 0-11
    sargam: str
    attempts: int
    misses: int  # not heard, or held over instead of re-struck
    flat: int
    sharp: int
    off_time: int
    problem_rate: float
    average_abs_cents: float | None


class WeakNotesOut(BaseModel):
    takes_analysed: int
    notes: list[WeakNote]

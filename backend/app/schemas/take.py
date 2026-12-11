from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Mode = Literal["voice", "instrument"]
Instrument = Literal["keyboard", "flute", "violin", "guitar"]
Level = Literal["beginner", "intermediate", "pro"]
PitchMode = Literal["relative", "absolute"]
NoteStatus = Literal["ok", "flat", "sharp", "late", "early", "held", "missed", "skipped"]


class NoteResultIn(BaseModel):
    index: int = Field(ge=0, le=999, description="Index of the note in the full melody")
    target_midi: int = Field(ge=0, le=127)
    status: NoteStatus
    cents: float | None = Field(default=None, ge=-1200, le=1200)
    ms: float | None = Field(default=None, ge=-3000, le=3000)


class TakeIn(BaseModel):
    melody_slug: str = Field(min_length=1, max_length=80)
    mode: Mode
    instrument: Instrument | None = None
    level: Level = "intermediate"
    pitch_mode: PitchMode
    bpm: int = Field(ge=30, le=240)
    range_start: int | None = Field(default=None, ge=0)
    range_end: int | None = Field(default=None, ge=0)
    score: float = Field(ge=0, le=100)
    pitch_error_cents: float = Field(ge=0, le=1200)
    in_tune_ratio: float = Field(ge=0, le=1)
    timing_error_ms: float | None = Field(default=None, ge=0, le=5000)
    notes: list[NoteResultIn] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def _consistent(self) -> "TakeIn":
        if self.mode == "instrument" and self.instrument is None:
            raise ValueError("instrument is required when mode is 'instrument'")
        if self.mode == "voice":
            self.instrument = None
        if (self.range_start is None) != (self.range_end is None):
            raise ValueError("range_start and range_end must be given together")
        if self.range_start is not None and self.range_end is not None and self.range_end < self.range_start:
            raise ValueError("range_end must be >= range_start")
        indexes = [n.index for n in self.notes]
        if len(set(indexes)) != len(indexes):
            raise ValueError("note indexes must be unique")
        return self


class NoteResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    index: int = Field(validation_alias="note_index")
    target_midi: int
    status: str
    cents: float | None
    ms: float | None


class TakeOut(BaseModel):
    id: int
    melody_slug: str
    melody_title: str
    mode: str
    instrument: str | None
    level: str
    pitch_mode: str
    bpm: int
    range_start: int | None
    range_end: int | None
    score: float
    pitch_error_cents: float
    in_tune_ratio: float
    timing_error_ms: float | None
    notes_heard: int
    notes_total: int
    created_at: datetime
    notes: list[NoteResultOut] | None = None


class TakeCreatedOut(BaseModel):
    take: TakeOut
    personal_best: bool
    previous_best: float | None
    streak_days: int
    first_take_today: bool

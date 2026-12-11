from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, utcnow

if TYPE_CHECKING:
    from app.models.melody import Melody
    from app.models.user import User


class Take(Base):
    """One scored performance. Scoring runs in the browser (real-time audio); the API stores and analyses it."""

    __tablename__ = "takes"
    __table_args__ = (Index("ix_takes_user_melody_created", "user_id", "melody_id", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    melody_id: Mapped[int] = mapped_column(ForeignKey("melodies.id", ondelete="RESTRICT"))

    mode: Mapped[str] = mapped_column(String(12))  # voice | instrument
    instrument: Mapped[str | None] = mapped_column(String(20))
    level: Mapped[str] = mapped_column(String(16))
    pitch_mode: Mapped[str] = mapped_column(String(12))
    bpm: Mapped[int] = mapped_column(Integer)
    range_start: Mapped[int | None] = mapped_column(Integer)  # set when practising a phrase
    range_end: Mapped[int | None] = mapped_column(Integer)

    score: Mapped[float] = mapped_column(Float)
    pitch_error_cents: Mapped[float] = mapped_column(Float)
    in_tune_ratio: Mapped[float] = mapped_column(Float)
    timing_error_ms: Mapped[float | None] = mapped_column(Float)
    notes_heard: Mapped[int] = mapped_column(Integer)
    notes_total: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    user: Mapped["User"] = relationship(back_populates="takes")
    melody: Mapped["Melody"] = relationship()
    notes: Mapped[list["TakeNote"]] = relationship(
        back_populates="take", cascade="all, delete-orphan", order_by="TakeNote.note_index"
    )


class TakeNote(Base):
    __tablename__ = "take_notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    take_id: Mapped[int] = mapped_column(ForeignKey("takes.id", ondelete="CASCADE"), index=True)
    note_index: Mapped[int] = mapped_column(Integer)
    target_midi: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10))  # ok flat sharp late early held missed skipped
    cents: Mapped[float | None] = mapped_column(Float)
    ms: Mapped[float | None] = mapped_column(Float)

    take: Mapped["Take"] = relationship(back_populates="notes")

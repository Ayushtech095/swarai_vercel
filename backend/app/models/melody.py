from sqlalchemy import Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Melody(Base):
    """A practice melody. `spec` is "NOTE:beats" tokens, e.g. "C4:1 D4:.5 R:1" (R = rest)."""

    __tablename__ = "melodies"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(20))  # song | sargam
    bpm: Mapped[int] = mapped_column(Integer)
    sa_midi: Mapped[int] = mapped_column(Integer)  # the note treated as Sa
    spec: Mapped[str] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer, default=0)

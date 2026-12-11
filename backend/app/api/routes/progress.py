from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select

from app.api.deps import DB, CurrentUser, UserTZ
from app.api.routes.takes import practice_timestamps, same_context
from app.core.database import utcnow
from app.models import Melody, Take, TakeNote
from app.schemas.progress import HistoryPoint, MelodyBest, SummaryOut, WeakNotesOut
from app.schemas.take import Instrument, Mode
from app.services.progress import current_streak, local_dates, longest_streak, weak_notes

router = APIRouter(prefix="/progress", tags=["progress"])


def _melody_or_404(db, slug: str) -> Melody:
    melody = db.scalar(select(Melody).where(Melody.slug == slug))
    if melody is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Melody not found")
    return melody


@router.get("/summary", response_model=SummaryOut)
def summary(user: CurrentUser, db: DB, tz: UserTZ) -> SummaryOut:
    days = local_dates(practice_timestamps(db, user.id), tz)
    recent = list(
        db.scalars(select(Take.score).where(Take.user_id == user.id).order_by(Take.created_at.desc()).limit(10))
    )
    bests = db.execute(
        select(Melody.slug, Melody.title, func.max(Take.score), func.count(Take.id))
        .join(Take, Take.melody_id == Melody.id)
        .where(Take.user_id == user.id, Take.range_start.is_(None))
        .group_by(Melody.id, Melody.slug, Melody.title)
        .order_by(Melody.position)
    ).all()
    return SummaryOut(
        total_takes=db.scalar(select(func.count(Take.id)).where(Take.user_id == user.id)) or 0,
        practice_days=len(days),
        streak_days=current_streak(days, utcnow().astimezone(tz).date()),
        longest_streak=longest_streak(days),
        average_last_10=round(sum(recent) / len(recent), 1) if recent else None,
        last_take_at=db.scalar(select(func.max(Take.created_at)).where(Take.user_id == user.id)),
        personal_bests=[MelodyBest(melody_slug=s, melody_title=t, best_score=b, takes=c) for s, t, b, c in bests],
    )


@router.get("/history", response_model=list[HistoryPoint])
def history(
    user: CurrentUser,
    db: DB,
    melody: Annotated[str, Query(description="Melody slug")],
    mode: Mode = "voice",
    instrument: Instrument | None = None,
    range_start: int | None = None,
    range_end: int | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 30,
) -> list[HistoryPoint]:
    """Scores for one melody in one context, oldest first (ready to chart)."""
    m = _melody_or_404(db, melody)
    rows = db.execute(
        select(Take.id, Take.score, Take.created_at)
        .where(*same_context(user.id, m.id, mode, instrument if mode == "instrument" else None, range_start, range_end))
        .order_by(Take.created_at.desc(), Take.id.desc())
        .limit(limit)
    ).all()
    return [HistoryPoint(take_id=i, score=s, created_at=c) for i, s, c in reversed(rows)]


@router.get("/weak-notes", response_model=WeakNotesOut)
def weak_notes_report(
    user: CurrentUser,
    db: DB,
    melody: Annotated[str | None, Query(description="Limit to one melody")] = None,
    takes: Annotated[int, Query(ge=1, le=200, description="How many recent takes to analyse")] = 20,
    limit: Annotated[int, Query(ge=1, le=12)] = 5,
) -> WeakNotesOut:
    """Which scale degrees (Sa, Re, Ga…) go wrong most often across recent takes."""
    take_ids = select(Take.id).where(Take.user_id == user.id)
    if melody:
        take_ids = take_ids.where(Take.melody_id == _melody_or_404(db, melody).id)
    recent_ids = list(db.scalars(take_ids.order_by(Take.created_at.desc(), Take.id.desc()).limit(takes)))
    rows = (
        db.execute(
            select(TakeNote.target_midi, Melody.sa_midi, TakeNote.status, TakeNote.cents)
            .join(Take, TakeNote.take_id == Take.id)
            .join(Melody, Take.melody_id == Melody.id)
            .where(TakeNote.take_id.in_(recent_ids))
        ).all()
        if recent_ids
        else []
    )
    return WeakNotesOut(takes_analysed=len(recent_ids), notes=weak_notes(rows, limit))

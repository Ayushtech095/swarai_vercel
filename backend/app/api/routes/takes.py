from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.sql.elements import ColumnElement

from app.api.deps import DB, CurrentUser, UserTZ
from app.core.database import utcnow
from app.models import Melody, Take, TakeNote, User
from app.schemas.take import NoteResultOut, TakeCreatedOut, TakeIn, TakeOut
from app.services.melody import parse_spec
from app.services.progress import current_streak, local_dates

router = APIRouter(prefix="/takes", tags=["takes"])


def take_out(take: Take, with_notes: bool = False) -> TakeOut:
    return TakeOut(
        id=take.id,
        melody_slug=take.melody.slug,
        melody_title=take.melody.title,
        mode=take.mode,
        instrument=take.instrument,
        level=take.level,
        pitch_mode=take.pitch_mode,
        bpm=take.bpm,
        range_start=take.range_start,
        range_end=take.range_end,
        score=take.score,
        pitch_error_cents=take.pitch_error_cents,
        in_tune_ratio=take.in_tune_ratio,
        timing_error_ms=take.timing_error_ms,
        notes_heard=take.notes_heard,
        notes_total=take.notes_total,
        created_at=take.created_at,
        notes=[NoteResultOut.model_validate(n) for n in take.notes] if with_notes else None,
    )


def _eq(column, value) -> ColumnElement[bool]:
    return column.is_(None) if value is None else column == value


def same_context(
    user_id: int, melody_id: int, mode: str, instrument: str | None, range_start: int | None, range_end: int | None
) -> list[ColumnElement[bool]]:
    """Takes are only comparable (for PBs and history) on the same melody, mode, instrument and phrase."""
    return [
        Take.user_id == user_id,
        Take.melody_id == melody_id,
        Take.mode == mode,
        _eq(Take.instrument, instrument),
        _eq(Take.range_start, range_start),
        _eq(Take.range_end, range_end),
    ]


def practice_timestamps(db: Session, user_id: int) -> list[datetime]:
    return list(db.scalars(select(Take.created_at).where(Take.user_id == user_id)))


def _owned_take(db: Session, user: User, take_id: int) -> Take:
    take = db.scalar(
        select(Take)
        .where(Take.id == take_id, Take.user_id == user.id)
        .options(selectinload(Take.notes), selectinload(Take.melody))
    )
    if take is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Take not found")
    return take


@router.post("", response_model=TakeCreatedOut, status_code=status.HTTP_201_CREATED)
def create_take(payload: TakeIn, user: CurrentUser, db: DB, tz: UserTZ) -> TakeCreatedOut:
    melody = db.scalar(select(Melody).where(Melody.slug == payload.melody_slug))
    if melody is None:
        raise HTTPException(422, "Unknown melody")
    note_count = len(parse_spec(melody.spec))
    if any(n.index >= note_count for n in payload.notes) or (payload.range_end or 0) >= note_count:
        raise HTTPException(422, "Note index is outside the melody")

    context = same_context(user.id, melody.id, payload.mode, payload.instrument, payload.range_start, payload.range_end)
    previous_best = db.scalar(select(func.max(Take.score)).where(*context))
    today = utcnow().astimezone(tz).date()
    first_take_today = today not in local_dates(practice_timestamps(db, user.id), tz)

    # Counts are derived from the per-note results rather than trusted from the client.
    counted = [n for n in payload.notes if n.status != "skipped"]
    take = Take(
        user_id=user.id,
        melody_id=melody.id,
        mode=payload.mode,
        instrument=payload.instrument,
        level=payload.level,
        pitch_mode=payload.pitch_mode,
        bpm=payload.bpm,
        range_start=payload.range_start,
        range_end=payload.range_end,
        score=round(payload.score, 1),
        pitch_error_cents=payload.pitch_error_cents,
        in_tune_ratio=payload.in_tune_ratio,
        timing_error_ms=payload.timing_error_ms,
        notes_heard=sum(n.status not in ("missed", "skipped") for n in counted),
        notes_total=len(counted),
        notes=[
            TakeNote(note_index=n.index, target_midi=n.target_midi, status=n.status, cents=n.cents, ms=n.ms)
            for n in sorted(payload.notes, key=lambda n: n.index)
        ],
    )
    db.add(take)
    db.commit()
    db.refresh(take)

    streak = current_streak(local_dates(practice_timestamps(db, user.id), tz), today)
    return TakeCreatedOut(
        take=take_out(take),
        personal_best=previous_best is not None and take.score > previous_best,
        previous_best=previous_best,
        streak_days=streak,
        first_take_today=first_take_today,
    )


@router.get("", response_model=list[TakeOut])
def list_takes(
    user: CurrentUser,
    db: DB,
    melody: Annotated[str | None, Query(description="Filter by melody slug")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[TakeOut]:
    stmt = (
        select(Take)
        .where(Take.user_id == user.id)
        .options(selectinload(Take.melody))
        .order_by(Take.created_at.desc(), Take.id.desc())
        .limit(limit)
        .offset(offset)
    )
    if melody:
        stmt = stmt.join(Take.melody).where(Melody.slug == melody)
    return [take_out(t) for t in db.scalars(stmt)]


@router.get("/{take_id}", response_model=TakeOut)
def get_take(take_id: int, user: CurrentUser, db: DB) -> TakeOut:
    return take_out(_owned_take(db, user, take_id), with_notes=True)


@router.delete("/{take_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_take(take_id: int, user: CurrentUser, db: DB) -> Response:
    db.delete(_owned_take(db, user, take_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

"""Practice analytics: streaks (in the user's own time zone) and weak notes across takes."""

from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.database import as_utc

SARGAM = ["Sa", "re", "Re", "ga", "Ga", "Ma", "Ma'", "Pa", "dha", "Dha", "ni", "Ni"]
MISS_STATUSES = {"missed", "held"}
TIMING_STATUSES = {"late", "early"}


def resolve_timezone(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(name) if name else ZoneInfo("UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def local_dates(timestamps: Iterable[datetime], tz: ZoneInfo) -> set[date]:
    return {as_utc(ts).astimezone(tz).date() for ts in timestamps}


def current_streak(days: set[date], today: date) -> int:
    """Consecutive practice days ending today, or yesterday (the streak survives until today ends)."""
    day = today if today in days else today - timedelta(days=1)
    streak = 0
    while day in days:
        streak += 1
        day -= timedelta(days=1)
    return streak


def longest_streak(days: set[date]) -> int:
    best = run = 0
    previous: date | None = None
    for day in sorted(days):
        run = run + 1 if previous and day - previous == timedelta(days=1) else 1
        best = max(best, run)
        previous = day
    return best


def weak_notes(rows: Iterable[tuple[int, int, str, float | None]], limit: int = 5) -> list[dict]:
    """rows: (target_midi, sa_midi, status, cents). Groups by scale degree so octave shifts don't split stats."""
    stats: dict[int, dict] = defaultdict(
        lambda: {"attempts": 0, "misses": 0, "flat": 0, "sharp": 0, "off_time": 0, "cents": []}
    )
    for target_midi, sa_midi, status, cents in rows:
        if status == "skipped":
            continue
        s = stats[(target_midi - sa_midi) % 12]
        s["attempts"] += 1
        if status in MISS_STATUSES:
            s["misses"] += 1
        elif status == "flat":
            s["flat"] += 1
        elif status == "sharp":
            s["sharp"] += 1
        elif status in TIMING_STATUSES:
            s["off_time"] += 1
        if cents is not None:
            s["cents"].append(abs(cents))

    result = []
    for degree, s in stats.items():
        problems = s["misses"] + s["flat"] + s["sharp"] + s["off_time"]
        result.append(
            {
                "degree": degree,
                "sargam": SARGAM[degree],
                "attempts": s["attempts"],
                "misses": s["misses"],
                "flat": s["flat"],
                "sharp": s["sharp"],
                "off_time": s["off_time"],
                "problem_rate": round(problems / s["attempts"], 3),
                "average_abs_cents": round(sum(s["cents"]) / len(s["cents"]), 1) if s["cents"] else None,
            }
        )
    result.sort(key=lambda r: (-r["problem_rate"], -(r["average_abs_cents"] or 0), r["degree"]))
    return result[:limit]

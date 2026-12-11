import re
from dataclasses import dataclass

_NOTE = re.compile(r"^([A-G])(#?)(\d)$")
_SEMITONE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


@dataclass(frozen=True)
class ParsedNote:
    midi: int
    beat: float
    beats: float


def note_to_midi(name: str) -> int:
    match = _NOTE.match(name)
    if not match:
        raise ValueError(f"bad note name: {name!r}")
    letter, sharp, octave = match.groups()
    return 12 * (int(octave) + 1) + _SEMITONE[letter] + (1 if sharp else 0)


def parse_spec(spec: str) -> list[ParsedNote]:
    """Same format and result as parseMelody() in the web app."""
    beat, notes = 0.0, []
    for token in spec.split():
        name, _, length = token.partition(":")
        beats = float(length)
        if beats <= 0:
            raise ValueError(f"note length must be positive: {token!r}")
        if name != "R":
            notes.append(ParsedNote(note_to_midi(name), beat, beats))
        beat += beats
    if not notes:
        raise ValueError("melody has no notes")
    return notes

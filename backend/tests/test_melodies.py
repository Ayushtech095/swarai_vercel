import pytest

from app.data.melodies import MELODIES
from app.services.melody import note_to_midi, parse_spec


def test_list_melodies_seeded_in_order(client):
    r = client.get("/api/melodies")
    assert r.status_code == 200
    assert [m["slug"] for m in r.json()] == [m["slug"] for m in MELODIES]
    twinkle = r.json()[0]
    assert twinkle["note_count"] == 14
    assert twinkle["notes"][2] == {"midi": 67, "beat": 2.0, "beats": 1.0}


def test_unknown_melody_404(client):
    assert client.get("/api/melodies/nope").status_code == 404


def test_parse_spec_handles_rests_and_sharps():
    notes = parse_spec("C4:1 R:1 F#4:.5")
    assert [(n.midi, n.beat) for n in notes] == [(60, 0.0), (66, 2.0)]
    assert note_to_midi("A4") == 69


@pytest.mark.parametrize("bad", ["H4:1", "C4:0", "R:1", ""])
def test_parse_spec_rejects_bad_input(bad):
    with pytest.raises(ValueError):
        parse_spec(bad)

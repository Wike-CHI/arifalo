from pathlib import Path

import pretty_midi
import pytest

from muse_melody.midi_io import write_midi
from muse_melody.segment import TranscribedNote


def test_written_midi_can_be_read_back(tmp_path: Path):
    notes = [
        TranscribedNote(0.2, 0.9, 60, 261.63, -2.0, 0.8, "pyin"),
        TranscribedNote(1.0, 1.6, 64, 329.63, 1.0, 0.7, "pyin"),
    ]
    destination = tmp_path / "hum.mid"
    write_midi(destination, notes)
    payload = destination.read_bytes()
    assert payload[:4] == b"MThd"
    restored = pretty_midi.PrettyMIDI(str(destination))
    restored_notes = restored.instruments[0].notes
    assert [note.pitch for note in restored_notes] == [60, 64]
    assert restored_notes[0].start == pytest.approx(0.2, abs=0.02)
    assert restored.instruments[0].program == 53

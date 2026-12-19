from pathlib import Path

import pretty_midi

from muse_audio.metrics import note_metrics
from muse_audio.synthesis import HumSpec, NoteSpec, render_hum, write_wav
from muse_melody.transcribe import transcribe_basic_pitch


def test_basic_pitch_writes_a_playable_note(tmp_path: Path):
    rendered = render_hum(HumSpec(notes=(NoteSpec(0.25, 1.3, 67),), seed=2))
    wav_path = tmp_path / "g4.wav"
    write_wav(wav_path, rendered)
    notes, midi = transcribe_basic_pitch(wav_path)
    midi_path = tmp_path / "g4.mid"
    midi.write(str(midi_path))
    assert midi_path.read_bytes()[:4] == b"MThd"
    restored = pretty_midi.PrettyMIDI(str(midi_path))
    assert restored.instruments[0].notes
    scores = note_metrics(
        rendered.reference_notes(),
        [note.as_tuple() for note in notes],
        onset_tolerance=0.08,
    )
    assert scores["onset_f1"] == 1
    assert scores["median_abs_onset_error_ms"] <= 80
    assert notes[0].pitch_midi == 67

import numpy as np

from muse_audio.metrics import melody_metrics, note_metrics
from muse_audio.pitch import track_pyin
from muse_audio.synthesis import HumSpec, NoteSpec, render_hum
from muse_melody.segment import segment_pitch_track


def test_pyin_tracks_a_single_hummed_note():
    rendered = render_hum(HumSpec(notes=(NoteSpec(0.2, 1.4, 60),), seed=1))
    track = track_pyin(rendered.samples, rendered.sr)
    reference = rendered.reference_hz(track.times)
    estimate = np.where(track.voiced, track.f0_hz, 0.0)
    scores = melody_metrics(track.times, reference, track.times, estimate)
    assert scores["raw_pitch_accuracy"] >= 0.9
    assert scores["median_abs_cents"] is not None
    assert scores["median_abs_cents"] <= 50
    notes = segment_pitch_track(track)
    guessed = [note.as_tuple() for note in notes]
    note_scores = note_metrics(rendered.reference_notes(), guessed, onset_tolerance=0.08)
    assert note_scores["onset_f1"] == 1
    assert note_scores["median_abs_onset_error_ms"] <= 80
    assert notes[0].pitch_midi == 60
    assert 0.0 <= notes[0].confidence <= 1.0

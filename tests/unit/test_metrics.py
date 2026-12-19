import numpy as np

from muse_audio.metrics import melody_metrics, note_metrics


def _series(frequencies):
    values = np.asarray(frequencies, dtype=np.float64)
    times = np.arange(values.shape[0], dtype=np.float64) * 0.01
    return times, values


def test_perfect_pitch_track_scores_one():
    times, hz = _series([0, 440, 440, 440, 0])
    scores = melody_metrics(times, hz, times, hz)
    assert scores["raw_pitch_accuracy"] == 1
    assert scores["overall_accuracy"] == 1
    assert scores["median_abs_cents"] == 0


def test_hundred_cent_error_fails_pitch_and_chroma():
    times, reference = _series([0, 440, 440, 440, 0])
    shifted = reference * (2.0 ** (100.0 / 1200.0))
    shifted[reference == 0] = 0
    scores = melody_metrics(times, reference, times, shifted)
    assert scores["raw_pitch_accuracy"] == 0
    assert scores["raw_chroma_accuracy"] == 0


def test_octave_error_keeps_chroma_only():
    times, reference = _series([0, 440, 440, 440, 0])
    octave = reference * 2
    octave[reference == 0] = 0
    scores = melody_metrics(times, reference, times, octave)
    assert scores["raw_pitch_accuracy"] == 0
    assert scores["raw_chroma_accuracy"] == 1


def test_silence_does_not_pretend_pitch_accuracy_is_zero():
    times, silence = _series([0, 0, 0, 0])
    scores = melody_metrics(times, silence, times, silence)
    assert scores["raw_pitch_accuracy"] is None
    assert scores["overall_accuracy"] == 1
    assert scores["voicing_false_alarm"] == 0


def test_note_match_and_miss():
    reference = [(0.2, 0.8, 440.0), (1.0, 1.5, 523.25)]
    perfect = note_metrics(reference, reference)
    assert perfect["onset_f1"] == 1
    assert perfect["onset_offset_f1"] == 1
    assert perfect["median_abs_onset_error_ms"] == 0
    late = [(1.2, 1.8, 440.0)]
    missed = note_metrics(reference, late)
    assert missed["onset_f1"] == 0
    extra = reference + [(2.0, 2.4, 659.25)]
    diluted = note_metrics(reference, extra)
    assert diluted["onset_precision"] < 1
    assert diluted["onset_recall"] == 1


def test_empty_notes_are_a_perfect_match_and_false_notes_are_not():
    assert note_metrics([], [])["onset_f1"] == 1
    only_guess = note_metrics([], [(0.0, 0.4, 440.0)])
    assert only_guess["onset_precision"] == 0
    assert only_guess["onset_f1"] == 0


def test_offset_miss_keeps_onset_score():
    reference = [(0.2, 1.0, 440.0)]
    short = [(0.2, 0.35, 440.0)]
    scores = note_metrics(reference, short)
    assert scores["onset_f1"] == 1
    assert scores["onset_offset_f1"] == 0

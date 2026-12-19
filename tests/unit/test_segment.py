import numpy as np
import pytest

from muse_audio.pitch import PitchTrack
from muse_melody.segment import segment_pitch_track


def _track(times, hz):
    times = np.asarray(times, dtype=np.float64)
    hz = np.asarray(hz, dtype=np.float64)
    voiced = hz > 0
    return PitchTrack(
        times=times,
        f0_hz=np.where(voiced, hz, np.nan),
        voiced=voiced,
        voiced_probability=np.where(voiced, 0.9, 0.1),
        sr=22050,
        hop_length=512,
    )


def test_two_stable_pitches_become_two_notes():
    hop = 512 / 22050
    times = np.arange(0, 0.8, hop)
    hz = np.zeros_like(times)
    hz[(times >= 0.05) & (times < 0.3)] = 440
    hz[(times >= 0.45) & (times < 0.75)] = 523.25
    notes = segment_pitch_track(_track(times, hz))
    assert [note.pitch_midi for note in notes] == [69, 72]
    assert notes[0].start == pytest.approx(0.05, abs=hop)
    assert notes[1].cents_from_semitone == pytest.approx(0, abs=1)


def test_short_gap_and_mild_wobble_stay_one_note():
    hop = 512 / 22050
    times = np.arange(0, 0.6, hop)
    hz = np.zeros_like(times)
    region = (times >= 0.05) & (times < 0.55)
    hz[region] = 440 * (2.0 ** (30 / 1200 * np.sin(2 * np.pi * 5 * times[region])))
    gap = (times >= 0.25) & (times < 0.27)
    hz[gap] = 0
    notes = segment_pitch_track(_track(times, hz))
    assert len(notes) == 1
    assert notes[0].pitch_midi == 69


def test_large_pitch_jump_splits():
    hop = 512 / 22050
    times = np.arange(0, 0.7, hop)
    hz = np.full_like(times, 440.0)
    hz[times >= 0.35] = 880.0
    notes = segment_pitch_track(_track(times, hz), min_duration=0.05)
    assert [note.pitch_midi for note in notes] == [69, 81]


def test_silence_returns_no_notes():
    times = np.arange(0, 0.5, 512 / 22050)
    assert segment_pitch_track(_track(times, np.zeros_like(times))) == []

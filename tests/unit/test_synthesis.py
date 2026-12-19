import numpy as np

import pytest

from muse_audio.synthesis import GlideSpec, HumSpec, NoteSpec, midi_to_hz, render_hum


def test_middle_of_a_note_peaks_at_the_requested_pitch():
    rendered = render_hum(HumSpec(notes=(NoteSpec(0.2, 1.2, 60),)))
    sr = rendered.sr
    start = int(0.5 * sr)
    stop = int(0.9 * sr)
    window = rendered.samples[start:stop] * np.hanning(stop - start)
    spectrum = np.abs(np.fft.rfft(window))
    freqs = np.fft.rfftfreq(window.shape[0], d=1.0 / sr)
    peak = float(freqs[int(np.argmax(spectrum))])
    assert peak == pytest.approx(midi_to_hz(60), abs=4.0)


def test_reference_hz_includes_detune_and_rests():
    spec = HumSpec(notes=(NoteSpec(0.2, 0.8, 69, detune_cents=40),))
    rendered = render_hum(spec)
    hz = rendered.reference_hz(np.array([0.05, 0.5, 0.9]))
    assert hz[0] == 0
    assert hz[2] == 0
    expected = midi_to_hz(69 + 0.4)
    assert hz[1] == pytest.approx(expected, rel=1e-6)


def test_glide_moves_between_the_two_notes():
    spec = HumSpec(
        notes=(NoteSpec(0.1, 0.4, 60), NoteSpec(0.8, 1.2, 67)),
        glides=(GlideSpec(0.4, 0.8, 60, 67),),
    )
    rendered = render_hum(spec)
    middle = float(rendered.reference_hz(np.array([0.6]))[0])
    assert midi_to_hz(60) < middle < midi_to_hz(67)
    assert len(rendered.reference_notes()) == 2

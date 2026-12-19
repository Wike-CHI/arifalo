"""把音符写成可播放的 MIDI 文件。"""

from __future__ import annotations

from pathlib import Path

import pretty_midi

from muse_melody.segment import TranscribedNote

VOICE_OOHS = 53


def notes_to_pretty_midi(
    notes: list[TranscribedNote],
    *,
    tempo: float = 120.0,
    program: int = VOICE_OOHS,
) -> pretty_midi.PrettyMIDI:
    midi = pretty_midi.PrettyMIDI(initial_tempo=tempo)
    instrument = pretty_midi.Instrument(program=program, name="hum")
    for note in notes:
        if note.end <= note.start:
            continue
        velocity = int(np_clip(round(40 + 70 * note.confidence), 1, 127))
        instrument.notes.append(
            pretty_midi.Note(
                velocity=velocity,
                pitch=int(note.pitch_midi),
                start=float(note.start),
                end=float(note.end),
            )
        )
    midi.instruments.append(instrument)
    return midi


def write_midi(path: str | Path, notes: list[TranscribedNote], *, tempo: float = 120.0) -> pretty_midi.PrettyMIDI:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    midi = notes_to_pretty_midi(notes, tempo=tempo)
    midi.write(str(destination))
    return midi


def np_clip(value: float, low: int, high: int) -> int:
    return max(low, min(high, int(value)))

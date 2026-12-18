"""把 pYIN 音高轨迹切成音符。

一个音里的小颤音应留在同一个音符里。音高明显离开当前中位数时切开。
切出来的 MIDI 音高是四舍五入后的半音，同时保留相对十二平均律的音分偏差。
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from muse_audio.pitch import PitchTrack
from muse_audio.synthesis import hz_to_midi


@dataclass(frozen=True)
class TranscribedNote:
    start: float
    end: float
    pitch_midi: int
    pitch_hz: float
    cents_from_semitone: float
    confidence: float
    source: str

    def as_tuple(self) -> tuple[float, float, float]:
        return (self.start, self.end, self.pitch_hz)


def segment_pitch_track(
    track: PitchTrack,
    *,
    min_duration: float = 0.08,
    max_gap: float = 0.04,
    split_cents: float = 80.0,
    source: str = "pyin",
) -> list[TranscribedNote]:
    active = track.voiced & np.isfinite(track.f0_hz) & (track.f0_hz > 0)
    indices = np.flatnonzero(active)
    if indices.size == 0:
        return []
    groups: list[list[int]] = []
    current = [int(indices[0])]
    hop = track.hop_seconds
    for frame_index in indices[1:]:
        frame_index = int(frame_index)
        previous = current[-1]
        gap = float(track.times[frame_index] - track.times[previous])
        median_hz = float(np.median(track.f0_hz[current]))
        jump = abs(1200.0 * np.log2(float(track.f0_hz[frame_index]) / median_hz))
        if gap <= max_gap + hop and jump <= split_cents:
            current.append(frame_index)
        else:
            groups.append(current)
            current = [frame_index]
    groups.append(current)

    notes: list[TranscribedNote] = []
    for group in groups:
        start = max(0.0, float(track.times[group[0]]) - hop / 2.0)
        end = float(track.times[group[-1]]) + hop / 2.0
        if end - start < min_duration:
            continue
        pitch_hz = float(np.median(track.f0_hz[group]))
        midi_float = hz_to_midi(pitch_hz)
        pitch_midi = int(np.clip(int(np.rint(midi_float)), 0, 127))
        confidence = float(np.median(track.voiced_probability[group]))
        notes.append(
            TranscribedNote(
                start=start,
                end=end,
                pitch_midi=pitch_midi,
                pitch_hz=pitch_hz,
                cents_from_semitone=(midi_float - pitch_midi) * 100.0,
                confidence=confidence,
                source=source,
            )
        )
    return notes

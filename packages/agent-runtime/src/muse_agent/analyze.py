"""把保存的哼唱交给本地音频算法，得到音高曲线、音分和 MIDI。

语言模型不参与听音。纯静音允许结果为空。
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import librosa
import numpy as np
import soundfile as sf

from muse_audio.pitch import track_pyin
from muse_melody.midi_io import notes_to_pretty_midi
from muse_melody.segment import TranscribedNote, segment_pitch_track
from muse_melody.transcribe import transcribe_basic_pitch


def load_mono(path: str | Path) -> tuple[np.ndarray, int]:
    samples, sr = librosa.load(str(path), sr=22050, mono=True)
    return np.asarray(samples, dtype=np.float32), int(sr)


def note_to_dict(note: TranscribedNote) -> dict[str, Any]:
    return {
        "start": float(note.start),
        "end": float(note.end),
        "pitchMidi": int(note.pitch_midi),
        "pitchHz": float(note.pitch_hz),
        "centsFromSemitone": float(note.cents_from_semitone),
        "confidence": float(note.confidence),
        "source": note.source,
    }


def dict_to_note(payload: dict[str, Any]) -> TranscribedNote:
    return TranscribedNote(
        start=float(payload["start"]),
        end=float(payload["end"]),
        pitch_midi=int(payload["pitchMidi"]),
        pitch_hz=float(payload.get("pitchHz") or librosa.midi_to_hz(int(payload["pitchMidi"]))),
        cents_from_semitone=float(payload.get("centsFromSemitone") or 0.0),
        confidence=float(payload.get("confidence") or 0.5),
        source=str(payload.get("source") or "edit"),
    )


def midi_bytes_from_notes(notes: list[dict[str, Any]]) -> bytes:
    midi = notes_to_pretty_midi([dict_to_note(item) for item in notes])
    buffer = io.BytesIO()
    midi.write(buffer)
    return buffer.getvalue()


def analyze_audio_file(path: str | Path) -> dict[str, Any]:
    audio_path = Path(path)
    samples, sr = load_mono(audio_path)
    track = track_pyin(samples, sr)
    pyin_notes = segment_pitch_track(track)
    warnings: list[str] = []

    voiced_ratio = float(np.mean(track.voiced)) if track.voiced.size else 0.0
    if voiced_ratio < 0.05 or not pyin_notes:
        warnings.append("没有稳定音高，结果为空。没听清时不能编一段旋律。")
        notes: list[TranscribedNote] = []
    else:
        notes = list(pyin_notes)
        try:
            basic_notes, _midi = transcribe_basic_pitch(audio_path)
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"Basic Pitch 没有给出可用音符：{exc}")
            basic_notes = []
        if basic_notes and abs(len(basic_notes) - len(pyin_notes)) >= 3:
            warnings.append("两种算法切出的音符数量差得较多，颤音或滑音请以音高曲线为准。")
        if any(abs(note.cents_from_semitone) >= 30 for note in notes):
            warnings.append("有的音偏离十二平均律超过 30 音分，MIDI 音名不能单独代表实际音高。")

    curve = []
    for time, hz, voiced, probability in zip(
        track.times, track.f0_hz, track.voiced, track.voiced_probability, strict=False
    ):
        curve.append(
            {
                "time": float(time),
                "hz": None if not np.isfinite(hz) else float(hz),
                "voiced": bool(voiced),
                "voicedProbability": float(probability),
            }
        )

    note_dicts = [note_to_dict(note) for note in notes]
    peak = float(np.max(np.abs(samples))) if samples.size else 0.0
    if peak < 0.01:
        warnings.append("录音几乎是静音。")
        note_dicts = []

    return {
        "notes": note_dicts,
        "pitchCurve": curve,
        "warnings": warnings,
        "midiBytes": midi_bytes_from_notes(note_dicts),
        "sampleRate": sr,
        "durationSeconds": float(len(samples) / sr) if sr else 0.0,
        "voicedRatio": voiced_ratio,
    }


def write_wav_copy(source: Path, destination: Path) -> None:
    samples, sr = load_mono(source)
    destination.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(destination), samples, sr)

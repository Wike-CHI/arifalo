"""用 Spotify Basic Pitch 的 ICASSP 2022 模型把音频转成 MIDI。

Linux 上的 Python 3.12 装不了 basic-pitch 声明依赖的旧版 TensorFlow。
这里直接加载随包发布的 ONNX 权重，推理使用 onnxruntime，不调用付费接口。
"""

from __future__ import annotations

import contextlib
import io
import logging
from functools import lru_cache
from pathlib import Path

import librosa
import numpy as np

from muse_audio.synthesis import hz_to_midi
from muse_melody.segment import TranscribedNote

ONNX_RELATIVE = Path("saved_models/icassp_2022/nmp.onnx")
MIN_NOTE_MS = 80.0


class BasicPitchUnavailable(RuntimeError):
    """basic-pitch 没有装好，或 ONNX 权重不在包里。"""


@lru_cache(maxsize=1)
def load_model():
    logging.disable(logging.WARNING)
    try:
        import basic_pitch
        from basic_pitch.inference import Model
    except ImportError as exc:
        raise BasicPitchUnavailable("未安装 basic-pitch。请先执行 scripts/bootstrap.sh。") from exc
    model_path = Path(basic_pitch.__file__).resolve().parent / ONNX_RELATIVE
    if not model_path.is_file():
        raise BasicPitchUnavailable(f"找不到 ONNX 权重: {model_path}")
    return Model(model_path)


def transcribe_basic_pitch(
    audio_path: str | Path,
    *,
    minimum_note_length_ms: float = MIN_NOTE_MS,
    minimum_frequency: float | None = None,
    maximum_frequency: float | None = None,
) -> tuple[list[TranscribedNote], object]:
    """返回音符列表，以及 basic-pitch 自己的 PrettyMIDI 对象。"""

    model = load_model()
    from basic_pitch.inference import predict

    if minimum_frequency is None:
        minimum_frequency = float(librosa.note_to_hz("C2"))
    if maximum_frequency is None:
        maximum_frequency = float(librosa.note_to_hz("C6"))
    with contextlib.redirect_stdout(io.StringIO()):
        _model_output, midi_data, note_events = predict(
            str(audio_path),
            model,
            minimum_note_length=minimum_note_length_ms,
            minimum_frequency=minimum_frequency,
            maximum_frequency=maximum_frequency,
            melodia_trick=True,
        )
    notes: list[TranscribedNote] = []
    for event in note_events:
        start, end, pitch, amplitude = event[0], event[1], event[2], event[3]
        pitch_midi = int(pitch)
        pitch_hz = float(librosa.midi_to_hz(pitch_midi))
        midi_float = hz_to_midi(pitch_hz)
        confidence = float(np.clip(float(amplitude), 0.0, 1.0))
        notes.append(
            TranscribedNote(
                start=float(start),
                end=float(end),
                pitch_midi=pitch_midi,
                pitch_hz=pitch_hz,
                cents_from_semitone=(midi_float - pitch_midi) * 100.0,
                confidence=confidence,
                source="basic-pitch",
            )
        )
    return notes, midi_data

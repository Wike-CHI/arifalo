"""用 librosa 的 pYIN 估计基频。"""

from __future__ import annotations

from dataclasses import dataclass

import librosa
import numpy as np

FMIN_HZ = float(librosa.note_to_hz("C2"))
FMAX_HZ = float(librosa.note_to_hz("C6"))


@dataclass(frozen=True)
class PitchTrack:
    times: np.ndarray
    f0_hz: np.ndarray
    voiced: np.ndarray
    voiced_probability: np.ndarray
    sr: int
    hop_length: int

    @property
    def hop_seconds(self) -> float:
        return self.hop_length / self.sr


def track_pyin(
    samples: np.ndarray,
    sr: int,
    *,
    fmin_hz: float = FMIN_HZ,
    fmax_hz: float = FMAX_HZ,
    hop_length: int = 512,
    frame_length: int = 2048,
) -> PitchTrack:
    """返回逐帧基频、是否有声，以及 pYIN 给出的有声概率。

    无声帧的频率是 NaN。voiced_probability 来自算法，不是语言模型填写的。
    """

    f0, voiced, probability = librosa.pyin(
        np.asarray(samples, dtype=np.float32),
        fmin=float(fmin_hz),
        fmax=float(fmax_hz),
        sr=sr,
        frame_length=frame_length,
        hop_length=hop_length,
        fill_na=np.nan,
    )
    times = librosa.times_like(f0, sr=sr, hop_length=hop_length)
    return PitchTrack(
        times=np.asarray(times, dtype=np.float64),
        f0_hz=np.asarray(f0, dtype=np.float64),
        voiced=np.asarray(voiced, dtype=bool),
        voiced_probability=np.asarray(probability, dtype=np.float64),
        sr=sr,
        hop_length=hop_length,
    )

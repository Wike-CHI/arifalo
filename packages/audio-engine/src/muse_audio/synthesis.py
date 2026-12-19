"""合成带标准答案的哼唱状音频。

输出是谐波加简单包络，不是真人声带。标准答案的音高、起止时间在合成时就已经确定。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import lfilter

SR = 22050
HARMONICS = (1.0, 0.48, 0.25, 0.14, 0.08, 0.045, 0.025)


def midi_to_hz(midi: float) -> float:
    return float(440.0 * 2.0 ** ((float(midi) - 69.0) / 12.0))


def hz_to_midi(hz: float) -> float:
    if hz <= 0:
        raise ValueError("频率必须大于 0")
    return float(69.0 + 12.0 * np.log2(hz / 440.0))


@dataclass(frozen=True)
class NoteSpec:
    start: float
    end: float
    nominal_midi: int
    detune_cents: float = 0.0
    vibrato_hz: float = 0.0
    vibrato_cents: float = 0.0

    def __post_init__(self) -> None:
        if self.end <= self.start:
            raise ValueError("音符结束时间必须晚于开始时间")

    @property
    def center_midi(self) -> float:
        return self.nominal_midi + self.detune_cents / 100.0

    @property
    def center_hz(self) -> float:
        return midi_to_hz(self.center_midi)


@dataclass(frozen=True)
class GlideSpec:
    start: float
    end: float
    midi_start: float
    midi_end: float

    def __post_init__(self) -> None:
        if self.end <= self.start:
            raise ValueError("滑音结束时间必须晚于开始时间")


@dataclass(frozen=True)
class HumSpec:
    notes: tuple[NoteSpec, ...] = ()
    glides: tuple[GlideSpec, ...] = ()
    duration: float | None = None
    tail: float = 0.2
    noise_snr_db: float | None = None
    noise_color: str = "white"
    noise_only: bool = False
    seed: int = 0

    def end_time(self) -> float:
        if self.duration is not None:
            return self.duration
        ends = [note.end for note in self.notes] + [glide.end for glide in self.glides]
        body = max(ends) if ends else 0.5
        return body + self.tail


@dataclass(frozen=True)
class RenderedHum:
    samples: np.ndarray
    sr: int
    spec: HumSpec

    def reference_hz(self, times: np.ndarray) -> np.ndarray:
        """每个时刻的参考基频。无声处为 0。滑音和颤音都算进参考音高。"""

        midi = _midi_track(np.asarray(times, dtype=np.float64), self.spec)
        hz = np.zeros(midi.shape, dtype=np.float64)
        voiced = np.isfinite(midi)
        hz[voiced] = 440.0 * 2.0 ** ((midi[voiced] - 69.0) / 12.0)
        return hz

    def reference_notes(self) -> list[tuple[float, float, float]]:
        """稳定音符 (开始秒, 结束秒, 中心频率 Hz)。滑音不是音符。"""

        return [(note.start, note.end, note.center_hz) for note in self.spec.notes]


def render_hum(spec: HumSpec, sr: int = SR) -> RenderedHum:
    sample_count = max(1, int(round(spec.end_time() * sr)))
    if spec.noise_only:
        rng = np.random.default_rng(spec.seed)
        audio = np.clip(rng.normal(0.0, 0.05, sample_count), -1.0, 1.0).astype(np.float32)
        return RenderedHum(samples=audio, sr=sr, spec=spec)
    times = np.arange(sample_count, dtype=np.float64) / sr
    midi = _midi_track(times, spec)
    voiced = np.isfinite(midi)
    hz = np.zeros(sample_count, dtype=np.float64)
    hz[voiced] = 440.0 * 2.0 ** ((midi[voiced] - 69.0) / 12.0)
    phase = 2.0 * np.pi * np.cumsum(hz) / sr
    signal = np.zeros(sample_count, dtype=np.float64)
    for index, amplitude in enumerate(HARMONICS, start=1):
        signal += amplitude * np.sin(index * phase)
    cutoff = 1600.0
    alpha = (2.0 * np.pi * cutoff / sr) / (1.0 + 2.0 * np.pi * cutoff / sr)
    filtered = lfilter([alpha], [1.0, -(1.0 - alpha)], signal)
    audio = filtered * _envelope(voiced, sr)
    peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    if peak > 0:
        audio *= 0.6 / peak
    if spec.noise_snr_db is not None:
        audio = _add_noise(audio, voiced, spec.noise_snr_db, spec.noise_color, spec.seed, sr)
    audio = np.clip(audio, -1.0, 1.0).astype(np.float32)
    return RenderedHum(samples=audio, sr=sr, spec=spec)


def write_wav(path: str | Path, rendered: RenderedHum) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    pcm = np.clip(rendered.samples, -1.0, 1.0)
    wavfile.write(destination, rendered.sr, (pcm * 32767.0).astype(np.int16))


def _midi_track(times: np.ndarray, spec: HumSpec) -> np.ndarray:
    midi = np.full(times.shape, np.nan, dtype=np.float64)
    for note in spec.notes:
        mask = (times >= note.start) & (times < note.end)
        if note.vibrato_hz > 0 and note.vibrato_cents != 0:
            wobble = (note.vibrato_cents / 100.0) * np.sin(
                2.0 * np.pi * note.vibrato_hz * (times[mask] - note.start)
            )
            midi[mask] = note.center_midi + wobble
        else:
            midi[mask] = note.center_midi
    for glide in spec.glides:
        mask = (times >= glide.start) & (times < glide.end)
        span = max(glide.end - glide.start, 1e-9)
        unit = (times[mask] - glide.start) / span
        unit = unit * unit * (3.0 - 2.0 * unit)
        midi[mask] = glide.midi_start + (glide.midi_end - glide.midi_start) * unit
    return midi


def _envelope(voiced: np.ndarray, sr: int, attack: float = 0.02, release: float = 0.04) -> np.ndarray:
    envelope = np.zeros(voiced.shape[0], dtype=np.float64)
    attack_n = max(1, int(attack * sr))
    release_n = max(1, int(release * sr))
    index = 0
    total = voiced.shape[0]
    while index < total:
        if not voiced[index]:
            index += 1
            continue
        end = index
        while end < total and voiced[end]:
            end += 1
        length = end - index
        ramp = np.ones(length, dtype=np.float64)
        attack_len = min(attack_n, length)
        ramp[:attack_len] = np.linspace(0.0, 1.0, attack_len, endpoint=False)
        release_len = min(release_n, length)
        release_ramp = np.linspace(1.0, 0.0, release_len, endpoint=False)
        ramp[-release_len:] = np.minimum(ramp[-release_len:], release_ramp)
        envelope[index:end] = ramp
        index = end
    return envelope


def _add_noise(
    audio: np.ndarray,
    voiced: np.ndarray,
    snr_db: float,
    color: str,
    seed: int,
    sr: int,
) -> np.ndarray:
    rng = np.random.default_rng(seed)
    white = rng.normal(0.0, 1.0, audio.shape[0])
    if color == "white":
        noise = white
    elif color == "pink":
        spectrum = np.fft.rfft(white)
        freqs = np.fft.rfftfreq(audio.shape[0], d=1.0 / sr)
        spectrum[1:] /= np.sqrt(freqs[1:])
        noise = np.fft.irfft(spectrum, n=audio.shape[0])
    else:
        raise ValueError(f"未知噪声颜色: {color}")
    voiced_audio = audio[voiced] if np.any(voiced) else audio
    signal_rms = float(np.sqrt(np.mean(np.square(voiced_audio))) + 1e-12)
    noise_rms = float(np.sqrt(np.mean(np.square(noise))) + 1e-12)
    target_rms = signal_rms / (10.0 ** (snr_db / 20.0))
    return audio + noise * (target_rms / noise_rms)

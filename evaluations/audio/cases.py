"""可行性验证用的合成样本。

每条样本都有合成时写死的音高和起止时间。这里没有真实人声。
"""

from __future__ import annotations

from dataclasses import dataclass

from muse_audio.synthesis import GlideSpec, HumSpec, NoteSpec


@dataclass(frozen=True)
class AudioCase:
    case_id: str
    group: str
    title: str
    spec: HumSpec
    save_midi: bool = False


def _phrase(
    midis: list[int],
    durations: list[float],
    *,
    gap: float = 0.06,
    start: float = 0.2,
    detune_cents: float = 0.0,
    vibrato_hz: float = 0.0,
    vibrato_cents: float = 0.0,
    noise_snr_db: float | None = None,
    noise_color: str = "white",
    seed: int = 0,
) -> HumSpec:
    notes: list[NoteSpec] = []
    cursor = start
    for midi, duration in zip(midis, durations, strict=True):
        notes.append(
            NoteSpec(
                cursor,
                cursor + duration,
                midi,
                detune_cents=detune_cents,
                vibrato_hz=vibrato_hz,
                vibrato_cents=vibrato_cents,
            )
        )
        cursor += duration + gap
    return HumSpec(
        notes=tuple(notes),
        noise_snr_db=noise_snr_db,
        noise_color=noise_color,
        seed=seed,
    )


SCALE = [60, 62, 64, 65, 67]
SCALE_DURATIONS = [0.4, 0.4, 0.4, 0.4, 0.4]
RHYTHM_PITCHES = [67, 64, 60, 62, 64]
RHYTHM_DURATIONS = [0.28, 0.28, 0.52, 0.24, 0.7]
TWINKLE = [60, 60, 67, 67, 69, 69, 67]
TWINKLE_DURATIONS = [0.34, 0.34, 0.34, 0.34, 0.34, 0.34, 0.68]


def all_cases() -> list[AudioCase]:
    cases = [
        AudioCase("single-c3", "single", "单音 C3", HumSpec(notes=(NoteSpec(0.2, 1.3, 48),), seed=48), True),
        AudioCase("single-g3", "single", "单音 G3", HumSpec(notes=(NoteSpec(0.2, 1.3, 55),), seed=55)),
        AudioCase("single-c4", "single", "单音 C4", HumSpec(notes=(NoteSpec(0.2, 1.3, 60),), seed=60), True),
        AudioCase("single-g4", "single", "单音 G4", HumSpec(notes=(NoteSpec(0.2, 1.3, 67),), seed=67)),
        AudioCase("single-c5", "single", "单音 C5", HumSpec(notes=(NoteSpec(0.2, 1.3, 72),), seed=72)),
        AudioCase("melody-scale", "melody", "五声上行", _phrase(SCALE, SCALE_DURATIONS, seed=11), True),
        AudioCase(
            "melody-rhythm",
            "melody",
            "长短不一的五音旋律",
            _phrase(RHYTHM_PITCHES, RHYTHM_DURATIONS, seed=12),
            True,
        ),
        AudioCase(
            "melody-twinkle",
            "melody",
            "七音乐句",
            _phrase(TWINKLE, TWINKLE_DURATIONS, seed=13),
        ),
        AudioCase(
            "detune-plus35",
            "detune",
            "整段偏高 35 音分",
            _phrase(RHYTHM_PITCHES, RHYTHM_DURATIONS, detune_cents=35, seed=21),
        ),
        AudioCase(
            "detune-minus60",
            "detune",
            "整段偏低 60 音分",
            _phrase(RHYTHM_PITCHES, RHYTHM_DURATIONS, detune_cents=-60, seed=22),
            True,
        ),
        AudioCase(
            "detune-plus80",
            "detune",
            "单音偏高 80 音分",
            HumSpec(notes=(NoteSpec(0.2, 1.3, 60, detune_cents=80),), seed=23),
            True,
        ),
        AudioCase(
            "glide-fifth",
            "glide",
            "C4 滑到 G4",
            HumSpec(
                notes=(NoteSpec(0.2, 0.7, 60), NoteSpec(0.95, 1.55, 67)),
                glides=(GlideSpec(0.7, 0.95, 60, 67),),
                seed=31,
            ),
            True,
        ),
        AudioCase(
            "glide-octave",
            "glide",
            "C4 慢滑到 C5",
            HumSpec(
                notes=(NoteSpec(0.2, 0.6, 60), NoteSpec(1.35, 1.9, 72)),
                glides=(GlideSpec(0.6, 1.35, 60, 72),),
                seed=32,
            ),
        ),
        AudioCase(
            "vibrato-30",
            "vibrato",
            "颤音 5 Hz、深度 30 音分",
            HumSpec(notes=(NoteSpec(0.2, 1.6, 60, vibrato_hz=5.0, vibrato_cents=30),), seed=41),
        ),
        AudioCase(
            "vibrato-80",
            "vibrato",
            "颤音 5.5 Hz、深度 80 音分",
            HumSpec(notes=(NoteSpec(0.2, 1.6, 60, vibrato_hz=5.5, vibrato_cents=80),), seed=42),
        ),
        AudioCase(
            "vibrato-150",
            "vibrato",
            "颤音 6 Hz、深度 150 音分",
            HumSpec(notes=(NoteSpec(0.2, 1.6, 60, vibrato_hz=6.0, vibrato_cents=150),), seed=43),
            True,
        ),
        AudioCase(
            "noise-white-20",
            "noise",
            "白噪声，信噪比 20 dB",
            _phrase(RHYTHM_PITCHES, RHYTHM_DURATIONS, noise_snr_db=20, seed=51),
        ),
        AudioCase(
            "noise-white-10",
            "noise",
            "白噪声，信噪比 10 dB",
            _phrase(RHYTHM_PITCHES, RHYTHM_DURATIONS, noise_snr_db=10, seed=52),
            True,
        ),
        AudioCase(
            "noise-white-0",
            "noise",
            "白噪声，信噪比 0 dB",
            _phrase(RHYTHM_PITCHES, RHYTHM_DURATIONS, noise_snr_db=0, seed=53),
            True,
        ),
        AudioCase(
            "noise-pink-10",
            "noise",
            "粉红噪声，信噪比 10 dB",
            _phrase(RHYTHM_PITCHES, RHYTHM_DURATIONS, noise_snr_db=10, noise_color="pink", seed=54),
        ),
        AudioCase(
            "timing-short",
            "timing",
            "0.12 到 0.36 秒的短音",
            _phrase([60, 64, 67], [0.12, 0.18, 0.36], gap=0.1, seed=61),
            True,
        ),
        AudioCase("boundary-silence", "boundary", "纯静音", HumSpec(duration=1.0, seed=71)),
        AudioCase(
            "boundary-noise",
            "boundary",
            "只有噪声、没有音高",
            HumSpec(duration=1.0, noise_only=True, seed=72),
        ),
    ]
    return cases

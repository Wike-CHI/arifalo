"""跑合成哼唱的可行性验证，写出 MIDI、JSON 和中文报告。"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from cases import all_cases  # noqa: E402
from report_zh import render_report  # noqa: E402

from muse_audio.metrics import melody_metrics, note_metrics  # noqa: E402
from muse_audio.pitch import track_pyin  # noqa: E402
from muse_audio.synthesis import render_hum, write_wav  # noqa: E402
from muse_melody.midi_io import write_midi  # noqa: E402
from muse_melody.segment import TranscribedNote, segment_pitch_track  # noqa: E402
from muse_melody.transcribe import transcribe_basic_pitch  # noqa: E402

REPORT_PATH = ROOT / "evaluations" / "reports" / "MUSE-004-哼唱转音符可行性验证.md"
JSON_PATH = ROOT / "evaluations" / "reports" / "muse-004-results.json"
EXAMPLE_DIR = ROOT / "evaluations" / "audio" / "examples"
GENERATED_DIR = ROOT / "evaluations" / "audio" / "generated"

MEAN_KEYS = (
    "raw_pitch_accuracy",
    "onset_f1",
    "onset_offset_f1",
    "note_count_ratio",
    "median_abs_cents",
    "voicing_false_alarm",
    "overall_accuracy",
)


def main() -> None:
    GENERATED_DIR.mkdir(parents=True, exist_ok=True)
    EXAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    for old in EXAMPLE_DIR.glob("*.mid"):
        old.unlink()
    case_results = [evaluate_case(case) for case in all_cases()]
    payload = {
        "audio_source": "synthetic-hum",
        "human_voice_verified": False,
        "paid_service_used": False,
        "case_count": len(case_results),
        "cases": case_results,
        "groups": summarize_groups(case_results),
        "example_midis": sorted(path.name for path in EXAMPLE_DIR.glob("*.mid")),
    }
    payload["judgment"] = judge(case_results)
    JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    JSON_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    REPORT_PATH.write_text(render_report(payload), encoding="utf-8")
    print(payload["judgment"]["summary"])
    print(f"报告: {REPORT_PATH}")
    print(f"数据: {JSON_PATH}")


def evaluate_case(case) -> dict:
    rendered = render_hum(case.spec)
    wav_path = GENERATED_DIR / f"{case.case_id}.wav"
    write_wav(wav_path, rendered)
    track = track_pyin(rendered.samples, rendered.sr)
    reference_hz = rendered.reference_hz(track.times)
    estimate_hz = np.where(track.voiced & np.isfinite(track.f0_hz), track.f0_hz, 0.0)
    pyin_notes = segment_pitch_track(track)
    basic_notes, basic_midi = transcribe_basic_pitch(wav_path)
    reference_notes = rendered.reference_notes()
    pyin_metrics = {
        **melody_metrics(track.times, reference_hz, track.times, estimate_hz),
        **note_metrics(reference_notes, [note.as_tuple() for note in pyin_notes]),
        **midi_name_metrics(case.spec, pyin_notes),
    }
    basic_metrics = {
        **note_metrics(reference_notes, [note.as_tuple() for note in basic_notes]),
        **midi_name_metrics(case.spec, basic_notes),
    }
    basic_metrics["raw_pitch_accuracy"] = None
    basic_metrics["median_abs_cents"] = None
    if case.save_midi:
        write_midi(EXAMPLE_DIR / f"{case.case_id}-pyin.mid", pyin_notes)
        basic_midi.write(str(EXAMPLE_DIR / f"{case.case_id}-basic-pitch.mid"))
    return {
        "case_id": case.case_id,
        "group": case.group,
        "title": case.title,
        "methods": {
            "pyin": clean(pyin_metrics),
            "basic_pitch": clean(basic_metrics),
        },
    }


def midi_name_metrics(spec, notes: list[TranscribedNote]) -> dict[str, float | int | None]:
    if not spec.notes:
        return {
            "nominal_midi_accuracy": None,
            "sounded_midi_accuracy": None,
            "median_cents_from_semitone": None,
            "estimate_note_count": len(notes),
            "reference_note_count": 0,
        }
    unused = set(range(len(notes)))
    nominal_hits = 0
    sounded_hits = 0
    cents: list[float] = []
    for reference in spec.notes:
        best = None
        best_distance = None
        for index in unused:
            distance = abs(notes[index].start - reference.start)
            if distance > 0.08:
                continue
            if best_distance is None or distance < best_distance:
                best = index
                best_distance = distance
        if best is None:
            continue
        unused.remove(best)
        estimate = notes[best]
        sounded_midi = int(np.rint(reference.center_midi))
        if estimate.pitch_midi == reference.nominal_midi:
            nominal_hits += 1
        if estimate.pitch_midi == int(np.clip(sounded_midi, 0, 127)):
            sounded_hits += 1
        cents.append(estimate.cents_from_semitone)
    total = len(spec.notes)
    return {
        "nominal_midi_accuracy": nominal_hits / total,
        "sounded_midi_accuracy": sounded_hits / total,
        "median_cents_from_semitone": float(np.median(cents)) if cents else None,
        "estimate_note_count": len(notes),
        "reference_note_count": total,
    }


def summarize_groups(cases: list[dict]) -> dict:
    groups: dict[str, dict] = {}
    for case in cases:
        groups.setdefault(case["group"], []).append(case)
    summary = {}
    for name, members in groups.items():
        summary[name] = {
            "count": len(members),
            "pyin": mean_metrics(members, "pyin"),
            "basic_pitch": mean_metrics(members, "basic_pitch"),
        }
    return summary


def mean_metrics(cases: list[dict], method: str) -> dict[str, float | None]:
    output: dict[str, float | None] = {}
    for key in MEAN_KEYS:
        values = [case["methods"][method].get(key) for case in cases]
        numbers = [value for value in values if isinstance(value, (int, float))]
        output[key] = round(sum(numbers) / len(numbers), 6) if numbers else None
    return output


def judge(cases: list[dict]) -> dict:
    by_id = {case["case_id"]: case for case in cases}

    def metric(case_id: str, method: str, key: str) -> float:
        value = by_id[case_id]["methods"][method].get(key)
        if value is None:
            return float("nan")
        return float(value)

    single_ids = [case_id for case_id in by_id if case_id.startswith("single-")]
    melody_ids = [case_id for case_id in by_id if case_id.startswith("melody-")]
    single_ok = all(
        metric(case_id, "pyin", "raw_pitch_accuracy") >= 0.9
        and metric(case_id, "pyin", "median_abs_cents") <= 30
        for case_id in single_ids
    )
    melody_pitch_ok = all(metric(case_id, "pyin", "raw_pitch_accuracy") >= 0.85 for case_id in melody_ids)
    melody_note_ok = all(
        max(metric(case_id, "pyin", "onset_f1"), metric(case_id, "basic_pitch", "onset_f1")) >= 0.8
        for case_id in melody_ids
    )
    detune_ids = [case_id for case_id in by_id if case_id.startswith("detune-")]
    detune_track_ok = all(metric(case_id, "pyin", "median_abs_cents") <= 25 for case_id in detune_ids)
    plus80_nominal = metric("detune-plus80", "pyin", "nominal_midi_accuracy")
    plus80_sounded = metric("detune-plus80", "pyin", "sounded_midi_accuracy")
    mild_vibrato_ok = (
        metric("vibrato-30", "pyin", "onset_f1") >= 0.8
        and metric("vibrato-30", "pyin", "note_count_ratio") <= 1.5
    )
    deep_vibrato_breaks = (
        metric("vibrato-150", "pyin", "note_count_ratio") > 2
        or metric("vibrato-150", "pyin", "onset_f1") < 0.5
        or metric("vibrato-150", "basic_pitch", "note_count_ratio") > 2
        or metric("vibrato-150", "basic_pitch", "onset_f1") < 0.5
    )
    glide_ids = [case_id for case_id in by_id if case_id.startswith("glide-")]
    glide_track_ok = all(metric(case_id, "pyin", "raw_pitch_accuracy") >= 0.7 for case_id in glide_ids)
    noise20 = metric("noise-white-20", "pyin", "raw_pitch_accuracy")
    noise0 = metric("noise-white-0", "pyin", "raw_pitch_accuracy")
    silence_false_alarm = metric("boundary-silence", "pyin", "voicing_false_alarm")
    silence_pyin_notes = metric("boundary-silence", "pyin", "estimate_note_count")
    silence_basic_notes = metric("boundary-silence", "basic_pitch", "estimate_note_count")
    noise_only_pyin = metric("boundary-noise", "pyin", "estimate_note_count")
    noise_only_basic = metric("boundary-noise", "basic_pitch", "estimate_note_count")
    worth_continuing = bool(single_ok and melody_pitch_ok and melody_note_ok)

    twinkle_pyin = metric("melody-twinkle", "pyin", "onset_f1")
    twinkle_basic = metric("melody-twinkle", "basic_pitch", "onset_f1")
    vib30_basic_notes = metric("vibrato-30", "basic_pitch", "estimate_note_count")
    noise0_basic = metric("noise-white-0", "basic_pitch", "onset_f1")
    division = ""
    if twinkle_pyin < 0.8 <= twinkle_basic:
        division += "同音之间只停约 60 毫秒时，pYIN 会把它们并成一个音，Basic Pitch 能分开。"
    if vib30_basic_notes >= 4:
        division += "Basic Pitch 从 30 音分的浅颤音开始就会把一个音切成很多段，颤音要看 pYIN 的音高轨迹。"
    if noise0 < 0.7 <= noise0_basic:
        division += "噪声和旋律一样响时 pYIN 会失效，Basic Pitch 仍能找回大部分音符起音。"
    if worth_continuing:
        summary = (
            "值得继续做哼唱转音符，但现在只能说合成音频过关，不能说真实人声过关。"
            "干净单音和分开的连续旋律达到了事先写定的门槛。"
            "pYIN 用来看音高和跑调音分，Basic Pitch 用来切音符；两边都不能单独覆盖滑音、深颤音和纯噪声。"
            + division
            + "下一步必须用用户授权的真实哼唱再测一遍。在那之前，不要把这个结果写进产品承诺。"
        )
    else:
        summary = (
            "先不要继续做产品闭环。连合成的干净单音或连续旋律都没有达到事先写定的门槛，"
            "说明当前这条音高到 MIDI 的链路还不稳定。真实人声只会更难，而且本轮本来就没有真实人声。"
        )

    items = [
        {
            "title": "单音",
            "text": _yes_no(
                single_ok,
                "五条合成单音的 pYIN 原始音高准确率都不低于 90%，中位误差不超过 30 音分。",
                "至少有一条合成单音没有达到 90% 音高准确率或 30 音分误差。",
            ),
        },
        {
            "title": "连续旋律",
            "text": (
                _yes_no(
                    melody_pitch_ok and melody_note_ok,
                    "三条合成旋律的 pYIN 音高准确率都不低于 85%，而且每条都至少有一种方法的起音 F1 不低于 80%。",
                    "合成旋律的音高准确率或起音 F1 没有同时达到 85% 和 80%。",
                )
                + (
                    f"七个音的乐句里有三对同音。pYIN 的起音 F1 是 {twinkle_pyin:.0%}，"
                    f"音符数只有答案的 {metric('melody-twinkle', 'pyin', 'note_count_ratio'):.2f} 倍；"
                    f"Basic Pitch 的起音 F1 是 {twinkle_basic:.0%}。"
                    "pYIN 的分析窗大约 93 毫秒，短停顿仍被看成同一个音。"
                )
            ),
        },
        {
            "title": "节奏",
            "text": (
                f"五声上行的起音绝对误差，pYIN 是 {metric('melody-scale', 'pyin', 'median_abs_onset_error_ms'):.0f} 毫秒，"
                f"Basic Pitch 是 {metric('melody-scale', 'basic_pitch', 'median_abs_onset_error_ms'):.0f} 毫秒。"
                f"长短旋律的音间隔误差，pYIN 是 {metric('melody-rhythm', 'pyin', 'median_abs_ioi_error_ms'):.0f} 毫秒，"
                f"Basic Pitch 是 {metric('melody-rhythm', 'basic_pitch', 'median_abs_ioi_error_ms'):.0f} 毫秒。"
                f"0.12 到 0.36 秒的短音，pYIN 起音 F1 是 {metric('timing-short', 'pyin', 'onset_f1'):.0%}，"
                f"Basic Pitch 起音 F1 是 {metric('timing-short', 'basic_pitch', 'onset_f1'):.0%}，"
                f"Basic Pitch 的起止 F1 是 {metric('timing-short', 'basic_pitch', 'onset_offset_f1'):.0%}。"
                "音与音的间隔比单个起音的绝对位置更稳。pYIN 的起音经常贴着 50 毫秒判定线。"
            ),
        },
        {
            "title": "跑调",
            "text": _yes_no(
                detune_track_ok,
                (
                    "pYIN 跟的是实际音高，不是名义音名。相对真实基频的中位误差不超过 25 音分。"
                    f"偏高 80 音分的单音，pYIN 对上名义音名的比例是 {plus80_nominal:.0%}，"
                    f"对上四舍五入后实际音名的比例是 {plus80_sounded:.0%}。"
                    "只保存 MIDI 会把这种偏差藏起来，产品必须把音分留给用户看。"
                ),
                "跑调样本的音高轨迹误差超过了 25 音分，当前跟踪还不能稳定描述“唱高了多少”。",
            ),
        },
        {
            "title": "滑音",
            "text": (
                (
                    "音高轨迹可靠。"
                    if glide_track_ok
                    else "音高轨迹不可靠。"
                )
                + f"pYIN 在两条滑音上的原始音高准确率分别是 {metric('glide-fifth', 'pyin', 'raw_pitch_accuracy'):.0%}"
                + f" 和 {metric('glide-octave', 'pyin', 'raw_pitch_accuracy'):.0%}。"
                + (
                    "音符也可靠。"
                    if metric("glide-fifth", "pyin", "onset_f1") >= 0.8
                    and metric("glide-fifth", "basic_pitch", "onset_f1") >= 0.8
                    and metric("glide-octave", "pyin", "note_count_ratio") <= 1.2
                    and metric("glide-octave", "basic_pitch", "note_count_ratio") <= 1.2
                    else "音符不可靠。"
                )
                + f"滑五度的起音 F1，pYIN 是 {metric('glide-fifth', 'pyin', 'onset_f1'):.0%}，"
                + f"Basic Pitch 是 {metric('glide-fifth', 'basic_pitch', 'onset_f1'):.0%}。"
                + f"慢滑八度的音符数，pYIN 是答案的 {metric('glide-octave', 'pyin', 'note_count_ratio'):.2f} 倍，"
                + f"Basic Pitch 是 {metric('glide-octave', 'basic_pitch', 'note_count_ratio'):.2f} 倍。"
                + "滑音要留下音高曲线，MIDI 只是近似。"
            ),
        },
        {
            "title": "颤音",
            "text": (
                f"30 音分：pYIN 得到 {metric('vibrato-30', 'pyin', 'estimate_note_count'):.0f} 个音，"
                f"起音 F1 {metric('vibrato-30', 'pyin', 'onset_f1'):.0%}；"
                f"Basic Pitch 得到 {metric('vibrato-30', 'basic_pitch', 'estimate_note_count'):.0f} 个音，"
                f"起音 F1 {metric('vibrato-30', 'basic_pitch', 'onset_f1'):.0%}。"
                f"80 音分：pYIN {metric('vibrato-80', 'pyin', 'estimate_note_count'):.0f} 个音，"
                f"Basic Pitch {metric('vibrato-80', 'basic_pitch', 'estimate_note_count'):.0f} 个音。"
                f"150 音分：pYIN {metric('vibrato-150', 'pyin', 'estimate_note_count'):.0f} 个音，"
                f"Basic Pitch {metric('vibrato-150', 'basic_pitch', 'estimate_note_count'):.0f} 个音，"
                f"起音 F1 分别是 {metric('vibrato-150', 'pyin', 'onset_f1'):.0%} 和 {metric('vibrato-150', 'basic_pitch', 'onset_f1'):.0%}。"
                + (
                    "浅颤音只能信任 pYIN 收成的一个音。"
                    if mild_vibrato_ok
                    else "浅颤音也没有被 pYIN 收成一个音。"
                )
                + (
                    "深颤音两种方法都不可靠。"
                    if deep_vibrato_breaks
                    else "这次合成里的深颤音没有被切碎，仍要等真实人声确认。"
                )
            ),
        },
        {
            "title": "背景噪声",
            "text": (
                f"信噪比 20 dB 和 10 dB 时，pYIN 音高准确率是 {noise20:.0%} 和 {metric('noise-white-10', 'pyin', 'raw_pitch_accuracy'):.0%}，"
                f"粉红噪声 10 dB 是 {metric('noise-pink-10', 'pyin', 'raw_pitch_accuracy'):.0%}。"
                f"信噪比 0 dB 时 pYIN 音高准确率是 {noise0:.0%}，"
                f"Basic Pitch 起音 F1 是 {metric('noise-white-0', 'basic_pitch', 'onset_f1'):.0%}。"
                + (
                    "小声噪声两边都能用。噪声和旋律一样响时，不能再用 pYIN 的音符，Basic Pitch 仍找回了大部分起音。"
                    if noise20 >= 0.8 and noise0 < 0.7 and noise0_basic >= 0.8
                    else "噪声下的表现要看逐条数字，不能概括成“有噪声也能转写”。"
                )
            ),
        },
        {
            "title": "静音和纯噪声",
            "text": (
                f"静音上 pYIN 的有声误报率是 {silence_false_alarm:.0%}，"
                f"切出 {silence_pyin_notes:.0f} 个音符，Basic Pitch 给出 {silence_basic_notes:.0f} 个音符。"
                f"纯噪声上 pYIN 切出 {noise_only_pyin:.0f} 个音符，Basic Pitch 给出 {noise_only_basic:.0f} 个音符。"
                "没有音高时必须允许结果为空，不能让 Agent 编一段旋律。"
            ),
        },
        {
            "title": "是否值得继续",
            "text": summary,
        },
    ]
    return {
        "worth_continuing_on_synthetic_audio": worth_continuing,
        "human_voice_verified": False,
        "summary": summary,
        "items": items,
    }


def _yes_no(flag: bool, yes: str, no: str) -> str:
    return ("可靠。" if flag else "不可靠。") + (yes if flag else no)


def clean(value):
    if isinstance(value, dict):
        return {key: clean(item) for key, item in value.items()}
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return round(value, 6)
    if isinstance(value, (np.floating, np.integer)):
        return clean(value.item())
    return value


if __name__ == "__main__":
    main()

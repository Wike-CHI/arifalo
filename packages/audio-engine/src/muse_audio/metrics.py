"""旋律与音符准确度。

旋律指标使用 mir_eval 的 MIREX 定义。音符匹配是一对一的：
起音差不超过给定秒数，音高差不超过给定音分。
"""

from __future__ import annotations

import warnings

import numpy as np
import mir_eval.melody
import mir_eval.transcription


def melody_metrics(ref_times: np.ndarray, ref_hz: np.ndarray, est_times: np.ndarray, est_hz: np.ndarray) -> dict[str, float | None]:
    reference = _unvoiced_as_zero(ref_hz)
    estimate = _unvoiced_as_zero(est_hz)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        scores = mir_eval.melody.evaluate(
            np.asarray(ref_times, dtype=np.float64),
            reference,
            np.asarray(est_times, dtype=np.float64),
            estimate,
        )
    has_reference_pitch = bool(np.any(reference > 0))
    both = (reference > 0) & (estimate > 0)
    median_cents: float | None
    if np.any(both):
        cents = np.abs(1200.0 * np.log2(estimate[both] / reference[both]))
        median_cents = float(np.median(cents))
    else:
        median_cents = None
    return {
        "voicing_recall": float(scores["Voicing Recall"]),
        "voicing_false_alarm": float(scores["Voicing False Alarm"]),
        "raw_pitch_accuracy": float(scores["Raw Pitch Accuracy"]) if has_reference_pitch else None,
        "raw_chroma_accuracy": float(scores["Raw Chroma Accuracy"]) if has_reference_pitch else None,
        "overall_accuracy": float(scores["Overall Accuracy"]),
        "median_abs_cents": median_cents,
    }


def note_metrics(
    reference: list[tuple[float, float, float]],
    estimate: list[tuple[float, float, float]],
    *,
    onset_tolerance: float = 0.05,
    pitch_tolerance_cents: float = 50.0,
    offset_ratio: float = 0.2,
    offset_min_tolerance: float = 0.05,
) -> dict[str, float | None]:
    """同时给出只看起音的 F1，和连同结束时间一起看的 F1。"""

    onset = _mir_note_f1(
        reference,
        estimate,
        onset_tolerance=onset_tolerance,
        pitch_tolerance_cents=pitch_tolerance_cents,
        offset_ratio=None,
        offset_min_tolerance=offset_min_tolerance,
    )
    full = _mir_note_f1(
        reference,
        estimate,
        onset_tolerance=onset_tolerance,
        pitch_tolerance_cents=pitch_tolerance_cents,
        offset_ratio=offset_ratio,
        offset_min_tolerance=offset_min_tolerance,
    )
    timing = _timing_errors(reference, estimate, onset_tolerance, pitch_tolerance_cents)
    return {
        "onset_precision": onset[0],
        "onset_recall": onset[1],
        "onset_f1": onset[2],
        "onset_offset_precision": full[0],
        "onset_offset_recall": full[1],
        "onset_offset_f1": full[2],
        "note_count_ratio": (len(estimate) / len(reference)) if reference else (0.0 if estimate else 1.0),
        **timing,
    }


def _mir_note_f1(
    reference: list[tuple[float, float, float]],
    estimate: list[tuple[float, float, float]],
    *,
    onset_tolerance: float,
    pitch_tolerance_cents: float,
    offset_ratio: float | None,
    offset_min_tolerance: float,
) -> tuple[float, float, float]:
    if not reference and not estimate:
        return (1.0, 1.0, 1.0)
    if not reference or not estimate:
        precision = 1.0 if not estimate else 0.0
        recall = 1.0 if not reference else 0.0
        return (precision, recall, 0.0)
    precision, recall, f_measure, _overlap = mir_eval.transcription.precision_recall_f1_overlap(
        _intervals(reference),
        _pitches(reference),
        _intervals(estimate),
        _pitches(estimate),
        onset_tolerance=onset_tolerance,
        pitch_tolerance=pitch_tolerance_cents,
        offset_ratio=offset_ratio,
        offset_min_tolerance=offset_min_tolerance,
    )
    return (float(precision), float(recall), float(f_measure))


def _timing_errors(
    reference: list[tuple[float, float, float]],
    estimate: list[tuple[float, float, float]],
    onset_tolerance: float,
    pitch_tolerance_cents: float,
) -> dict[str, float | None]:
    unused = set(range(len(estimate)))
    onset_errors: list[float] = []
    offset_errors: list[float] = []
    matched_ref: list[tuple[int, int]] = []
    for ref_index, ref_note in enumerate(reference):
        best_index = None
        best_onset = None
        for est_index in list(unused):
            est_note = estimate[est_index]
            onset_error = abs(est_note[0] - ref_note[0])
            if onset_error > onset_tolerance or ref_note[2] <= 0 or est_note[2] <= 0:
                continue
            cents = abs(1200.0 * np.log2(est_note[2] / ref_note[2]))
            if cents > pitch_tolerance_cents:
                continue
            if best_onset is None or onset_error < best_onset:
                best_index = est_index
                best_onset = onset_error
        if best_index is None or best_onset is None:
            continue
        unused.remove(best_index)
        est_note = estimate[best_index]
        onset_errors.append(est_note[0] - ref_note[0])
        offset_errors.append(est_note[1] - ref_note[1])
        matched_ref.append((ref_index, best_index))
    ioi_errors: list[float] = []
    matched_ref.sort()
    for (ref_a, est_a), (ref_b, est_b) in zip(matched_ref, matched_ref[1:]):
        if ref_b != ref_a + 1:
            continue
        ref_ioi = reference[ref_b][0] - reference[ref_a][0]
        est_ioi = estimate[est_b][0] - estimate[est_a][0]
        ioi_errors.append(est_ioi - ref_ioi)
    return {
        "median_onset_error_ms": _median_ms(onset_errors),
        "median_abs_onset_error_ms": _median_abs_ms(onset_errors),
        "median_abs_offset_error_ms": _median_abs_ms(offset_errors),
        "median_abs_ioi_error_ms": _median_abs_ms(ioi_errors),
    }


def _median_ms(values: list[float]) -> float | None:
    if not values:
        return None
    return float(np.median(values) * 1000.0)


def _median_abs_ms(values: list[float]) -> float | None:
    if not values:
        return None
    return float(np.median(np.abs(values)) * 1000.0)


def _intervals(notes: list[tuple[float, float, float]]) -> np.ndarray:
    return np.asarray([[note[0], note[1]] for note in notes], dtype=np.float64)


def _pitches(notes: list[tuple[float, float, float]]) -> np.ndarray:
    return np.asarray([note[2] for note in notes], dtype=np.float64)


def _unvoiced_as_zero(frequencies: np.ndarray) -> np.ndarray:
    values = np.asarray(frequencies, dtype=np.float64)
    return np.where(np.isfinite(values) & (values > 0), values, 0.0)

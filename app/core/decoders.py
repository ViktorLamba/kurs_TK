"""Метрики декодирования и преобразование Уолша — Адамара."""

import numpy as np


def fwht(signal, trace=False):
    data = np.array(signal, dtype=np.float64)
    stages = []
    step = 1
    while step < len(data):
        pairs = data.reshape(-1, 2 * step)
        left = pairs[:, :step].copy()
        right = pairs[:, step:].copy()
        pairs[:, :step] = left + right
        pairs[:, step:] = left - right
        if trace:
            stages.append(data.tolist())
        step *= 2
    return data, stages


def decode(code, signal, algorithm, trace=False):
    signal = np.asarray(signal, dtype=np.float64)
    if signal.shape != (code.length,) or not np.isfinite(signal).all():
        raise ValueError(f"Ожидается {code.length} конечных отсчётов")
    if np.max(np.abs(signal)) > 1e100:
        raise ValueError("Амплитуда отсчёта превышает допустимый предел")
    stages = []
    if algorithm == "fwht":
        if code.fwht_indices is None:
            raise ValueError("FWHT недоступно для выбранного кода")
        vector = np.r_[0, signal] if code.punctured else signal
        transformed, stages = fwht(vector, trace and len(vector) <= 32)
        scores = transformed[code.fwht_indices]
        if code.complements:
            scores = np.r_[scores, -scores]
    elif algorithm in {"correlation", "soft"}:
        scores = code.signs @ signal
    else:
        mask = signal != 0
        scores = -np.count_nonzero(code.words[:, mask] != (signal[mask] < 0), axis=1)
    best = np.flatnonzero(np.isclose(scores, scores.max(), atol=1e-10, rtol=0))
    return int(best[0]), best, scores, stages

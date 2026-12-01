"""Монте-Карло с независимыми сообщениями и явными знаменателями метрик."""

from math import sqrt
from time import perf_counter

import numpy as np

from .channels import transmit
from .codes import analyze, make
from .decoders import decode


def wilson(errors, n):
    z = 1.959963984540054
    p = errors / n
    scale = 1 + z * z / n
    center = (p + z * z / (2 * n)) / scale
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / scale
    return [max(0.0, center - half), min(1.0, center + half)]


def prepare(run):
    code = make(run.code)
    if not code.binary:
        raise ValueError("Для статистики BER нужна кодовая книга мощности 2ᵏ")
    if run.algorithm == "fwht" and code.fwht_indices is None:
        raise ValueError("FWHT неприменимо к выбранному коду")
    if run.start > run.stop:
        raise ValueError("Начало диапазона больше конца")
    model = run.channel.model
    values = np.linspace(run.start, run.stop, run.points)
    if model in {"manual"}:
        values = np.array([0.0])
    elif model in {"fixed", "burst"}:
        if run.stop > code.length or run.start < 0:
            raise ValueError("Границы числа ошибок должны лежать между 0 и n")
        values = np.unique(np.rint(values))
    elif model == "awgn":
        if run.stop > 40:
            raise ValueError("Eb/N0 должен лежать в диапазоне от −20 до 40 дБ")
    elif not 0 <= run.start <= run.stop <= 1:
        raise ValueError("Вероятность должна лежать в диапазоне [0, 1]")
    if run.algorithm == "fwht":
        factor = code.length * max(1, code.length.bit_length() - 1)
    else:
        factor = code.length * code.size
    if len(values) * run.trials * run.blocks_per_message * factor > 250_000_000:
        raise ValueError("Сократите число испытаний, точек или порядок матрицы")
    transmit(
        code.words[:1],
        run.channel.model_copy(update={"count": 0}) if model in {"fixed", "burst"} else run.channel,
        np.random.default_rng(0),
        code.rate,
    )
    return code, values


def simulate(run, code, values, stop, update):
    params = analyze(code)
    rng = np.random.default_rng(run.seed)
    baseline_rng = np.random.default_rng(run.seed ^ 0xA5A5)
    results = []
    model = run.channel.model
    baseline = model in {"bsc", "bec", "awgn", "gilbert"}
    for point, value in enumerate(values):
        field = {"awgn": "ebn0", "fixed": "count", "burst": "count"}.get(model, "p")
        channel = run.channel.model_copy(update={field: int(value) if field == "count" else float(value)})
        hard_errors = erased = info_errors = frame_errors = ties = silent = 0
        message_errors = baseline_errors = baseline_frames = 0
        encoding = decoding = 0.0
        for done in range(0, run.trials, 32):
            if stop.is_set():
                return
            batch = min(32, run.trials - done)
            blocks = batch * run.blocks_per_message
            sent = rng.integers(code.size, size=blocks)
            start = perf_counter()
            words = code.words[sent]
            encoding += perf_counter() - start
            rx = transmit(words, channel, rng, code.rate)
            erased += int(np.count_nonzero(rx == 0)) if model == "bec" else 0
            hard_errors += int(np.count_nonzero(((rx < 0) != words) & (rx != 0)))
            if model == "awgn" and run.algorithm != "soft":
                rx = np.where(rx < 0, -1, 1)
            received = []
            start = perf_counter()
            for signal in rx:
                index, tied, _, _ = decode(code, signal, run.algorithm)
                received.append((index, len(tied) > 1))
            decoding += perf_counter() - start
            guessed, ambiguous = np.asarray(received).T
            wrong = sent != guessed
            frame_errors += int(wrong.sum())
            ties += int(ambiguous.sum())
            silent += int(np.count_nonzero(wrong & ~ambiguous.astype(bool)))
            message_errors += int(wrong.reshape(batch, -1).any(axis=1).sum())
            info_errors += sum(int(x).bit_count() for x in sent ^ guessed)
            if baseline:
                payload = (sent[:, None] >> np.arange(code.width - 1, -1, -1)) & 1
                plain = transmit(payload, channel, baseline_rng, 1.0)
                errors = (plain < 0) != payload
                if model == "bec":
                    mask = plain == 0
                    errors[mask] = baseline_rng.integers(0, 2, mask.sum())
                baseline_errors += int(errors.sum())
                baseline_frames += int(errors.any(axis=1).sum())
            messages = done + batch
            total = messages * run.blocks_per_message
            row = dict(
                x=float(value),
                trials=messages,
                blocks=total,
                ber_before=hard_errors / (total * code.length - erased)
                if total * code.length > erased
                else None,
                erasure_rate=erased / (total * code.length),
                ber_after=info_errors / (total * code.width),
                fer=frame_errors / total,
                success=1 - message_errors / messages,
                ambiguous=ties / total,
                wrong=silent / total,
                encode_us=encoding / total * 1e6,
                decode_us=decoding / total * 1e6,
                throughput=total * code.width / decoding,
                fer_ci=wilson(frame_errors, total),
                success_ci=wilson(messages - message_errors, messages),
                uncoded_ber=baseline_errors / (total * code.width) if baseline else None,
                uncoded_fer=baseline_frames / total if baseline else None,
            )
            update((point + messages / run.trials) / len(values), params, [*results, row])
        results.append(row)

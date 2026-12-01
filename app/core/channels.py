"""Передача матрицы блоков через дискретный канал или BPSK + AWGN."""

import numpy as np


def transmit(words, channel, rng, rate):
    tx = 1.0 - 2 * words
    rx = tx.copy()
    shape = tx.shape
    n = shape[-1]
    model = channel.model
    if model == "awgn":
        sigma = (2 * rate * 10 ** (channel.ebn0 / 10)) ** -0.5
        return tx + rng.normal(0, sigma, shape)
    if model in {"bsc", "bec"}:
        mask = rng.random(shape) < channel.p
        rx[mask] *= 0 if model == "bec" else -1
    elif model == "manual":
        if len(set(channel.positions)) != len(channel.positions) or any(
            pos >= n for pos in channel.positions
        ):
            raise ValueError("Позиции ошибок должны быть уникальны и входить в блок")
        rx[..., channel.positions] *= -1
    elif model in {"fixed", "burst"}:
        count = channel.count
        if count > n:
            raise ValueError("Количество ошибок превышает длину блока")
        for row in rx.reshape(-1, n):
            if model == "fixed":
                row[rng.choice(n, count, replace=False)] *= -1
            else:
                start = rng.integers(n - count + 1)
                row[start : start + count] *= -1
    elif model == "gilbert":
        flat = rx.reshape(-1, n)
        total = channel.good_to_bad + channel.bad_to_good
        bad = rng.random(len(flat)) < (channel.good_to_bad / total if total else 0)
        flips, switches = rng.random(flat.shape), rng.random(flat.shape)
        for col in range(n):
            mask = flips[:, col] < np.where(bad, channel.bad_error, channel.p)
            flat[mask, col] *= -1
            bad ^= switches[:, col] < np.where(bad, channel.bad_to_good, channel.good_to_bad)
    return rx

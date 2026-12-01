"""Преобразование пользовательских форматов и трассировка конвейера."""

import re

import numpy as np

from .channels import transmit
from .codes import bitstring, make
from .decoders import decode


def encode(spec, code):
    fmt = spec.format
    data = spec.message
    original = None
    if fmt == "indices":
        indices = [int(x) for x in re.split(r"[,\s]+", data.strip()) if x]
        if any(not 0 <= i < code.size for i in indices):
            raise ValueError(f"Допустимые индексы: 0–{code.size - 1}")
        blocks = [str(i) for i in indices]
        padding = 0
    else:
        if not code.binary:
            raise ValueError("Для этой мощности кодовой книги выберите формат «Индексы»")
        if fmt == "text":
            original = "".join(f"{x:08b}" for x in data.encode("utf-8"))
        elif fmt == "hex":
            original = "".join(f"{int(x, 16):04b}" for x in "".join(data.split()))
        elif fmt == "random":
            original = bitstring(np.random.default_rng(spec.seed).integers(0, 2, spec.length))
        else:
            original = "".join(data.split())
            if set(original) - {"0", "1"}:
                raise ValueError("Двоичное сообщение должно содержать 0 и 1")
        padding = -len(original) % code.width
        padded = original + "0" * padding
        blocks = [padded[i : i + code.width] for i in range(0, len(padded), code.width)]
        indices = [int(block, 2) for block in blocks]
    if not 1 <= len(indices) <= min(1024, 65536 // code.length):
        raise ValueError("Сообщение пустое или превышает ограничение длины")
    return dict(
        original=data,
        bits=original,
        original_length=len(original) if original is not None else len(indices),
        padding=padding,
        blocks=[
            dict(block=block, index=index, word=bitstring(code.words[index]))
            for block, index in zip(blocks, indices)
        ],
    )


def decode_detail(code, signal, algorithm):
    index, ties, scores, stages = decode(code, signal, algorithm, trace=True)
    return dict(
        index=index,
        word=bitstring(code.words[index]),
        ties=ties.tolist(),
        ambiguous=len(ties) > 1,
        scores=scores.tolist(),
        stages=stages,
        information=f"{index:0{code.width}b}" if code.binary else str(index),
    )


def pipeline(spec):
    code = make(spec.code)
    encoded = encode(spec, code)
    tx = code.words[[block["index"] for block in encoded["blocks"]]]
    rx = transmit(tx, spec.channel, np.random.default_rng(spec.channel.seed), code.rate)
    results = []
    for row, signal in zip(tx, rx):
        metric = (
            signal
            if spec.channel.model != "awgn" or spec.algorithm == "soft"
            else np.where(signal < 0, -1, 1)
        )
        result = decode_detail(code, metric, spec.algorithm)
        erased = (signal == 0) if spec.channel.model == "bec" else np.zeros(len(row), dtype=bool)
        hard = signal < 0
        result.update(
            transmitted=bitstring(row),
            received="".join("?" if e else str(int(x)) for x, e in zip(hard, erased)),
            signal=signal.tolist(),
            errors=np.flatnonzero((hard != row) & ~erased).tolist(),
            erasures=np.flatnonzero(erased).tolist(),
            changed=[
                i for i, (x, y) in enumerate(zip(hard, result["word"])) if erased[i] or int(x) != int(y)
            ],
        )
        results.append(result)
    if spec.format == "indices":
        restored = " ".join(str(r["index"]) for r in results)
    else:
        restored = "".join(r["information"] for r in results)[: encoded["original_length"]]
    matched = all(r["index"] == block["index"] for r, block in zip(results, encoded["blocks"]))
    display = restored
    if spec.format == "text":
        display = bytes(int(restored[i : i + 8], 2) for i in range(0, len(restored), 8)).decode(
            "utf-8", errors="replace"
        )
    if spec.format == "hex":
        display = "".join(f"{int(restored[i : i + 4], 2):x}" for i in range(0, len(restored), 4))
    return dict(
        encoded=encoded,
        transmitted="".join(b["word"] for b in encoded["blocks"]),
        decoded=results,
        restored=display,
        match=matched,
        ambiguous=any(r["ambiguous"] for r in results),
    )

"""Двоичные кодовые книги и их параметры."""

from collections import Counter
from dataclasses import dataclass
from math import log2

import numpy as np

from .matrices import build, sylvester, walsh_order


def bits(index, width):
    return np.array([(index >> shift) & 1 for shift in range(width - 1, -1, -1)], dtype=np.int8)


def bitstring(values):
    return "".join(str(int(x)) for x in values)


@dataclass
class Code:
    words: np.ndarray
    fwht_indices: np.ndarray | None = None
    complements: bool = False
    punctured: bool = False
    expected_distance: int | None = None

    def __post_init__(self):
        self.signs = (1 - 2 * self.words).astype(np.float64)
        self.size, self.length = self.words.shape
        self.width = self.size.bit_length() - 1
        self.binary = self.size == 2**self.width
        self.rate = log2(self.size) / self.length


def make(spec):
    family = spec.family
    if family in {"hamming", "extended", "uncoded", "repetition"}:
        if family in {"hamming", "extended"}:
            words = []
            for index in range(16):
                a, b, c, d = bits(index, 4)
                word = [a ^ b ^ d, a ^ c ^ d, a, b ^ c ^ d, b, c, d]
                if family == "extended":
                    word.append(sum(word) % 2)
                words.append(word)
            return Code(np.array(words, dtype=np.int8), expected_distance=4 if family == "extended" else 3)
        n = spec.order if family == "repetition" else 1
        return Code(np.array([[0] * n, [1] * n], dtype=np.int8), expected_distance=n)
    canonical = family in {"simplex", "rm"}
    h = sylvester(spec.order) if canonical else build(spec.method, spec.order, spec.factors, spec.matrix)
    n = len(h)
    if n < 2 or not np.array_equal(h @ h.T, n * np.eye(n)):
        raise ValueError("Для построения кода нужна матрица Адамара порядка ≥ 2")
    compatible = canonical or spec.method in {"sylvester", "walsh"}
    indices = np.arange(n) if compatible else None
    if compatible and not canonical and spec.method == "walsh":
        indices = walsh_order(sylvester(n))
    words = ((1 - h) // 2).astype(np.int8)
    complements = family in {"biorthogonal", "rm"}
    punctured = family == "simplex"
    if complements:
        words = np.concatenate((words, 1 - words))
    if punctured:
        words = words[:, 1:]
    return Code(words, indices, complements, punctured, n // 2)


def analyze(code):
    distances = Counter()
    for i, word in enumerate(code.words[:-1]):
        distances.update(np.count_nonzero(code.words[i + 1 :] != word, axis=1).tolist())
    d = min(distances)
    basis = {}
    integers = [int(bitstring(word), 2) for word in code.words]
    for value in integers:
        while value:
            pivot = value.bit_length()
            if pivot not in basis:
                basis[pivot] = value
                break
            value ^= basis[pivot]
    linear = len(set(integers)) == 2 ** len(basis)
    return dict(
        n=code.length,
        M=code.size,
        k=len(basis) if linear else None,
        information_bits=code.width if code.binary else None,
        d=d,
        t=(d - 1) // 2,
        detectable=d - 1,
        rate=code.rate,
        redundancy=1 - code.rate,
        linear=linear,
        weights=dict(sorted(Counter(code.words.sum(axis=1).tolist()).items())),
        distances=dict(sorted(distances.items())),
        theory=dict(n=code.length, M=code.size, d=code.expected_distance),
        fwht=code.fwht_indices is not None,
    )

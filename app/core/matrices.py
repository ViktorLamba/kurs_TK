"""Конструкции и точные проверки над целыми числами."""

import csv
from math import isqrt

import numpy as np

MAX_ORDER = 256


def sylvester(n):
    if n & (n - 1):
        raise ValueError("Для метода Сильвестра порядок должен быть степенью двойки")
    h = np.ones((1, 1), dtype=np.int32)
    while len(h) < n:
        h = np.block([[h, h], [h, -h]])
    return h


def walsh_order(h):
    return np.argsort(np.count_nonzero(h[:, 1:] != h[:, :-1], axis=1))


def paley(n):
    q = n - 1
    if q % 4 != 3 or any(q % i == 0 for i in range(2, isqrt(q) + 1)):
        raise ValueError("Для Пэли I требуется простой q = n − 1 ≡ 3 mod 4")
    chi = -np.ones(q, dtype=np.int32)
    chi[0] = 0
    chi[np.arange(1, q) ** 2 % q] = 1
    h = np.ones((n, n), dtype=np.int32)
    x = np.arange(q)
    h[1:, 1:] = chi[(x[:, None] - x) % q] - np.eye(q, dtype=np.int32)
    return h


def parse_csv(content):
    try:
        return [[int(cell.strip()) for cell in row] for row in csv.reader(content.splitlines())]
    except (ValueError, csv.Error) as exc:
        raise ValueError("CSV должен содержать целые числа через запятую") from exc


def validate(rows):
    if not 1 <= len(rows) <= MAX_ORDER or any(len(row) != len(rows) for row in rows):
        raise ValueError(f"Ожидается квадратная матрица порядка до {MAX_ORDER}")
    h = np.asarray(rows)
    if np.isin(h, [-1, 1]).all():
        return h.astype(np.int32)
    if np.isin(h, [0, 1]).all():
        return 1 - 2 * h.astype(np.int32)
    raise ValueError("Элементы должны принадлежать алфавиту ±1 или {0, 1}")


def build(method, order, factors=(), rows=None):
    if method == "custom":
        return validate(rows or [])
    if not 1 <= order <= MAX_ORDER:
        raise ValueError(f"Допустимый порядок: 1–{MAX_ORDER}")
    if method == "paley":
        return paley(order)
    if method == "tensor":
        if len(factors) != 2 or any(f.method in {"custom", "tensor"} for f in factors):
            raise ValueError("Укажите две базовые конструкции")
        if factors[0].order * factors[1].order != order:
            raise ValueError("Порядок должен равняться произведению порядков множителей")
        return np.kron(*(build(f.method, f.order) for f in factors))
    h = sylvester(order)
    return h[walsh_order(h)] if method == "walsh" else h


def determinant(h):
    """Точное дробно-свободное исключение Барейса."""
    rows = h.tolist()
    n = len(rows)
    previous = sign = 1
    for i in range(n - 1):
        pivot_row = next((j for j in range(i, n) if rows[j][i]), None)
        if pivot_row is None:
            return 0
        if pivot_row != i:
            rows[i], rows[pivot_row] = rows[pivot_row], rows[i]
            sign = -sign
        pivot = rows[i][i]
        for j in range(i + 1, n):
            for k in range(i + 1, n):
                rows[j][k] = (pivot * rows[j][k] - rows[j][i] * rows[i][k]) // previous
            rows[j][i] = 0
        previous = pivot
    return sign * rows[-1][-1]


def inspect(h):
    n = len(h)
    gram = h @ h.T
    normal = h * h[0]
    normal *= normal[:, :1].copy()
    orthogonal = np.array_equal(gram, n * np.eye(n, dtype=np.int32))
    return dict(
        order=n,
        square=True,
        valid_elements=True,
        matrix=h.tolist(),
        binary=((1 - h) // 2).tolist(),
        transpose=h.T.tolist(),
        gram=gram.tolist(),
        normalized=normal.tolist(),
        orthogonal=orthogonal,
        rank=int(np.linalg.matrix_rank(h)) if n <= 32 else None,
        determinant=str(determinant(h)) if n <= 16 else None,
    )

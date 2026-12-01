from itertools import combinations
from threading import Event

import numpy as np
import pytest

from app.core.codes import analyze, make
from app.core.decoders import decode
from app.core.experiments import prepare, simulate
from app.core.matrices import build, inspect, validate
from app.core.messages import pipeline
from app.schemas import Channel, CodeSpec, Factor, Pipeline, Run


@pytest.mark.parametrize("n", [2, 4, 8, 16, 32, 64])
@pytest.mark.parametrize("method", ["sylvester", "walsh"])
def test_power_of_two(n, method):
    h = build(method, n)
    result = inspect(h)
    assert result["orthogonal"]
    assert np.array_equal(validate(result["binary"]), h)
    if method == "walsh":
        assert np.array_equal(np.count_nonzero(h[:, 1:] != h[:, :-1], axis=1), np.arange(n))


@pytest.mark.parametrize("n", [4, 8, 12, 20, 24, 32, 44, 60])
def test_paley(n):
    assert inspect(build("paley", n))["orthogonal"]


def test_tensor_and_invalid_matrices():
    assert inspect(build("tensor", 24, [Factor(method="paley", order=12), Factor(order=2)]))["orthogonal"]
    for method, n in [("paley", 16), ("paley", 28), ("sylvester", 12)]:
        with pytest.raises(ValueError):
            build(method, n)
    for rows in ([[1, 1]], [[2]], [[]]):
        with pytest.raises(ValueError):
            validate(rows)
    assert not inspect(validate([[1, 1], [1, 1]]))["orthogonal"]


@pytest.mark.parametrize(
    ("family", "n", "k", "d"),
    [
        ("rows", 16, 4, 8),
        ("rm", 16, 5, 8),
        ("biorthogonal", 16, 5, 8),
        ("simplex", 15, 4, 8),
        ("hamming", 7, 4, 3),
        ("extended", 8, 4, 4),
        ("repetition", 16, 1, 16),
        ("uncoded", 1, 1, 1),
    ],
)
def test_parameters(family, n, k, d):
    p = analyze(make(CodeSpec(order=16, family=family)))
    assert (p["n"], p["k"], p["d"], p["t"]) == (n, k, d, (d - 1) // 2)
    assert p["theory"]["d"] == d
    assert sum(p["distances"].values()) == p["M"] * (p["M"] - 1) // 2


@pytest.mark.parametrize(
    "family", ["rm", "simplex", "rows", "hamming", "extended", "repetition", "uncoded"]
)
def test_exhaustive(family):
    code = make(CodeSpec(order=8, family=family))
    algorithms = ["hamming", "correlation", "soft"]
    if code.fwht_indices is not None:
        algorithms.append("fwht")
    for idx, word in enumerate(code.words):
        for count in range(analyze(code)["t"] + 1):
            for positions in combinations(range(code.length), count):
                signal = 1 - 2 * word
                signal[list(positions)] *= -1
                for algorithm in algorithms:
                    output, ties, *_ = decode(code, signal, algorithm)
                    assert output == idx and ties.tolist() == [idx]


def test_beyond_radius_and_tie():
    code = make(CodeSpec(family="repetition", order=4))
    assert decode(code, [-1, -1, 1, 1], "hamming")[1].tolist() == [0, 1]
    assert decode(code, [-1, -1, -1, 1], "hamming")[0] == 1
    assert decode(code, [-1, 0, 0, 0], "hamming")[1].tolist() == [1]


@pytest.mark.parametrize("method", ["sylvester", "walsh"])
@pytest.mark.parametrize("family", ["rows", "biorthogonal", "simplex"])
def test_fwht_scores(method, family):
    code = make(CodeSpec(order=128, method=method, family=family))
    rng = np.random.default_rng(42)
    for signal in [rng.normal(size=code.length), rng.integers(-1, 2, code.length)]:
        a = decode(code, signal, "correlation")
        b = decode(code, signal, "fwht")
        assert a[0] == b[0]
        np.testing.assert_array_equal(a[1], b[1])
        np.testing.assert_allclose(a[2], b[2], atol=1e-10)


@pytest.mark.parametrize(
    ("fmt", "message", "code", "restored"),
    [
        ("text", "Проверка UTF-8 🧪", CodeSpec(), "Проверка UTF-8 🧪"),
        ("bits", "11011", CodeSpec(), "11011"),
        ("hex", "A6 f", CodeSpec(), "a6f"),
        ("indices", "0 11, 23", CodeSpec(method="paley", order=12, family="biorthogonal"), "0 11 23"),
    ],
)
def test_roundtrip(fmt, message, code, restored):
    run = pipeline(Pipeline(code=code, format=fmt, message=message, channel=Channel(p=0)))
    assert run["match"] and run["restored"] == restored


def get_results(run):
    result = []
    simulate(run, *prepare(run), Event(), lambda _, __, rows: result.append(rows))
    return [
        {k: v for k, v in row.items() if k not in {"decode_us", "encode_us", "throughput"}}
        for row in result[-1]
    ]


def test_experiment_extremes_and_reproducibility():
    run = Run(code=CodeSpec(family="uncoded"), points=3, trials=64, start=0, stop=1)
    results = get_results(run)
    assert results == get_results(run)
    assert [results[0][k] for k in ("ber_before", "ber_after", "fer", "success")] == [0, 0, 0, 1]
    assert [results[-1][k] for k in ("ber_before", "ber_after", "fer", "success")] == [1, 1, 1, 0]
    assert results[0]["fer_ci"][1] > 0
    erased = get_results(run.model_copy(update={"channel": Channel(model="bec")}))[-1]
    assert erased["ber_before"] is None and erased["ambiguous"] == erased["erasure_rate"] == 1


@pytest.mark.parametrize("model", ["manual", "fixed", "burst", "gilbert", "awgn", "bec", "bsc"])
def test_channels(model):
    channel = Channel(model=model, count=1, positions=[0], p=1, ebn0=3)
    spec = Pipeline(message="00", format="bits", channel=channel, algorithm="soft")
    res = pipeline(spec)
    assert res == pipeline(spec)
    block = res["decoded"][0]
    if model in {"manual", "fixed", "burst"}:
        assert len(block["errors"]) == 1 and res["match"]
    if model == "bec":
        assert len(block["erasures"]) == 8 and res["ambiguous"]

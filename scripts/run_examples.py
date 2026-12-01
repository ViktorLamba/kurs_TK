"""Сохраняет демонстрационные серии через API запущенной лаборатории."""

import argparse
import time
from pathlib import Path

import httpx

EXAMPLES = {
    "rm-bsc": dict(
        code=dict(family="rm", order=16),
        algorithm="fwht",
        channel=dict(model="bsc"),
        start=0,
        stop=0.25,
    ),
    "hamming-bsc": dict(
        code=dict(family="hamming"),
        algorithm="hamming",
        channel=dict(model="bsc"),
        start=0,
        stop=0.25,
    ),
    "rm-awgn": dict(
        code=dict(family="rm", order=16),
        algorithm="soft",
        channel=dict(model="awgn"),
        start=-2,
        stop=6,
    ),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--output", type=Path, default=Path("data/examples"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with httpx.Client(base_url=args.url, timeout=30, trust_env=False) as client:
        for name, spec in EXAMPLES.items():
            settings = dict(**spec, seed=42, points=6, trials=1000, blocks_per_message=4)
            response = client.post("/api/experiments", json=settings)
            response.raise_for_status()
            ident = response.json()["id"]
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline:
                response = client.get(f"/api/experiments/{ident}/status")
                response.raise_for_status()
                record = response.json()
                if record["status"] not in {"queued", "running"}:
                    break
                time.sleep(0.15)
            if record["status"] != "completed":
                raise RuntimeError(record)
            for fmt in ("csv", "json"):
                response = client.get(f"/api/export/{ident}", params={"format": fmt})
                response.raise_for_status()
                (args.output / f"{name}.{fmt}").write_bytes(response.content)
            print(f"{name}: #{ident}, {len(record['results'])} точек")


if __name__ == "__main__":
    main()

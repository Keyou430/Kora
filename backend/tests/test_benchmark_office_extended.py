from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "benchmark_office_extended.py"
SPEC = importlib.util.spec_from_file_location("benchmark_office_extended", SCRIPT)
bench = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(bench)


def test_parse_defaults_and_count_adjustment(monkeypatch):
    monkeypatch.setattr("sys.argv", [str(SCRIPT), "--count", "7"])
    args = bench.parse_args()
    assert args.count == 7
    assert args.concurrency == 60


def test_interleave_cycles_five_business_types():
    rows = bench.interleave({kind: list(range(3)) for kind in bench.KINDS})
    assert len(rows) == 15
    assert [kind for kind, _ in rows[:10]] == [
        "vacancy", "candidate", "training", "care", "purchase",
        "vacancy", "candidate", "training", "care", "purchase",
    ]


def test_percentile_and_summary():
    assert bench.percentile([1, 2, 3, 4], .95) == pytest.approx(3.85)
    result = bench.summarize([.01, .02, .03], [True, False, True])
    assert result["completed"] == 2
    assert result["errors"] == 1
    assert result["p95_ms"] == 29.0


def test_database_url_guard_requires_explicit_local_test_kora():
    bench.validate_database_target("postgresql+asyncpg://alice@127.0.0.1/test_kora")
    for url in (
        "postgresql+asyncpg://alice@example.com/test_kora",
        "postgresql+asyncpg://alice@127.0.0.1/production",
        "postgresql+asyncpg://alice@127.0.0.1/test_kora?host=example.com",
    ):
        try:
            bench.validate_database_target(url)
        except ValueError:
            pass
        else:
            raise AssertionError("unsafe target accepted")

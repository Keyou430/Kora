import sys

import pytest

from scripts.benchmark_office import (
    parse_args,
    percentile,
    request_timings,
    summarize,
    validate_database_target,
)


def test_timing_separates_checkout_sql_and_request_work():
    report = request_timings([(1.4, 0.3, 0.8), (1.4, 0.3, 0.8)])
    assert report == {"pre_checkout_p95_ms": 300, "sql_p95_ms": 800, "other_p95_ms": 300}


def test_template_backlog_requires_template(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["benchmark_office.py", "--template-backlog"])
    with pytest.raises(SystemExit):
        parse_args()
    monkeypatch.setattr(sys, "argv", [*sys.argv, "--template"])
    assert parse_args().template_backlog


def test_benchmark_rejects_non_dedicated_or_non_local_database(monkeypatch) -> None:
    for name in ("PGHOST", "PGPORT", "PGUSER", "KORA_BENCH_DB"):
        monkeypatch.delenv(name, raising=False)
    validate_database_target("postgresql+asyncpg://pilot@127.0.0.1:56347/kora_office_benchmark")

    for url in (
        "postgresql+asyncpg://pilot@127.0.0.1:56347/postgres",
        "postgresql+asyncpg://pilot@10.0.0.4:56347/kora_office_benchmark",
        "sqlite+aiosqlite:///./benchmark.db",
    ):
        try:
            validate_database_target(url)
        except ValueError:
            continue
        raise AssertionError("unsafe benchmark database target was accepted")


def test_benchmark_summary_reports_percentiles_and_error_rate() -> None:
    assert percentile([10, 20, 30, 40], 0.5) == 25
    assert summarize([0.01, 0.02, 0.03, 0.04], [True, True, False, True]) == {
        "requests": 4,
        "p50_ms": 25.0,
        "p95_ms": 38.5,
        "p99_ms": 39.7,
        "error_rate": 0.25,
    }

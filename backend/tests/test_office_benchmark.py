import sys

import pytest

from scripts.benchmark_office import (
    combine,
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


@pytest.mark.parametrize(
    "args",
    [
        ["--mixed-backlog", "--template"],
        ["--processes", "0"],
        ["--processes", "3", "--concurrencies", "2", "60"],
        ["--duration-seconds", "0"],
        ["--warmup-seconds", "-1"],
    ],
)
def test_invalid_load_profiles(monkeypatch, args):
    monkeypatch.setattr(sys, "argv", ["benchmark_office.py", *args])
    with pytest.raises(SystemExit):
        parse_args()


def test_combine_uses_individual_requests_and_one_database_monitor():
    def part(samples, monitor):
        return dict(
            stats={"inbox": [(x, True, 5, 200, x / 2) for x in samples]},
            timings={"inbox": [(x, x / 4, x / 2) for x in samples]},
            delays=[0.01],
            locks=[0, 1] if monitor else [],
            wall=2,
            cpu=1,
            connections=[(3, 1, 2), (4, 2, 1)] if monitor else [],
        )

    result = combine(2, [part([0.1, 0.2, 0.3], True), part([1.0], False)])
    assert result["app_cpu_seconds"] == result["wall_seconds"] == 2
    assert result["samples_waiting"] == 1 and result["pool_peak"] == 4
    assert result["mean_idle_in_transaction"] == 1.5
    metric = result["metrics"]["inbox"]
    assert metric["p95_ms"] == 895 and metric["connection_hold_p95_ms"] == 447.5
    assert metric["observed_lock_waits"] is None
    assert metric["requests"] == metric["timing_samples"] == 4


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

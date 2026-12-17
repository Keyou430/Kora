from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "benchmark_office_extended.py"
SPEC = importlib.util.spec_from_file_location("benchmark_office_extended", SCRIPT)
assert SPEC is not None
assert SPEC.loader is not None
bench = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bench)


def test_parse_defaults_and_count_adjustment(monkeypatch):
    monkeypatch.setattr("sys.argv", [str(SCRIPT), "--count", "7"])
    args = bench.parse_args()
    assert args.count == 7
    assert args.concurrency == 60


def test_parse_accepts_100_concurrency_across_five_processes(monkeypatch):
    monkeypatch.setattr("sys.argv", [
        str(SCRIPT), "--count", "20", "--concurrency", "100", "--pool", "15", "--processes", "5",
    ])
    args = bench.parse_args()
    assert (args.concurrency, args.pool, args.processes) == (100, 15, 5)


def test_interleave_cycles_five_business_types():
    rows = bench.interleave({kind: list(range(3)) for kind in bench.KINDS})
    assert len(rows) == 15
    assert [kind for kind, _ in rows[:10]] == [
        "vacancy", "candidate", "training", "care", "purchase",
        "vacancy", "candidate", "training", "care", "purchase",
    ]


def test_interleave_preserves_nonzero_batch_offsets():
    rows = bench.interleave({kind: [10, 11] for kind in bench.KINDS})
    assert rows[:5] == [(kind, 10) for kind in bench.KINDS]
    assert rows[5:] == [(kind, 11) for kind in bench.KINDS]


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


def test_processes_merge_raw_samples_and_check_accounting():
    samples = dict(request=[0.2, 0.4], queue=[0.03], hold=[0.05], loop_lag=[0.01])
    timings = {k: [0.4] for k in bench.KINDS}
    fragment = {
        "seconds": 1.2, "connections_peak": 3, "samples": samples, "timings": timings,
        "successes": {k: [True] for k in bench.KINDS}, "failures": {},
        "completed_runs": {k: 1 for k in (*bench.KINDS, "onboard")}, "unsettled_active_tasks": 0,
    }
    result = bench.combine([fragment, fragment], 12, 3)
    assert result["concurrency"] == 24
    assert result["requests"] == 4
    assert result["p95_ms"]["request"] == 400
    assert result["completed_runs"]["candidate"] == 2
    assert result["connections_peak"] == 6
    assert result["p95_ms"]["queue"] == 30
    assert result["p95_ms"]["loop_lag"] == 10


@pytest.mark.parametrize("option", ["--pool", "--concurrency"])
def test_processes_require_even_resource_shares(monkeypatch, option):
    monkeypatch.setattr("sys.argv", [str(SCRIPT), "--processes", "5", option, "7"])
    with pytest.raises(SystemExit) as error:
        bench.parse_args()
    assert error.value.code == 2


@pytest.mark.skipif(not os.getenv("OFFICE_TEST_POSTGRES_URL"), reason="需要独立 PostgreSQL 测试库")
def test_five_business_types_finish_and_release_all_tasks(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", [str(SCRIPT), "--count", "1", "--concurrency", "5", "--pool", "2"])
    bench.main()
    result = json.loads(capsys.readouterr().out)
    assert result["completed_runs"] == {kind: 1 for kind in (*bench.KINDS, "onboard")}
    assert result["failures"] == {}
    assert result["unsettled_active_tasks"] == 0
    assert result["connections_peak"] <= 2
    assert result["requests"] > 0
    assert result["p95_ms"]["hold"] > 0

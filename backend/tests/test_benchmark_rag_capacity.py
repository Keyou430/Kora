from __future__ import annotations

import pytest

from scripts.benchmark_rag_capacity import create_fixture, parse_targets


def test_parse_targets_requires_unique_increasing_positive_values() -> None:
    assert parse_targets("100000,1000000") == [100000, 1000000]
    for invalid in ("0", "100,10", "100,100"):
        with pytest.raises(ValueError, match="capacity targets"):
            parse_targets(invalid)


async def test_capacity_accounts_use_independent_hashes():
    from unittest.mock import AsyncMock

    db = AsyncMock()
    db.scalar.side_effect = range(1, 7)
    fixture = await create_fixture(db)
    hashes = [
        call.args[1]["password_hash"]
        for call in db.scalar.await_args_list
        if "password_hash" in call.args[1]
    ]
    assert len(set(hashes)) == 2
    assert all(value.startswith("$2") for value in hashes)
    assert not set(hashes).intersection(fixture.values())

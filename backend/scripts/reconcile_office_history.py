"""从 JSON 输入生成只读历史业务预演报告。"""

import argparse
import json
import sqlite3
from pathlib import Path

from app.services.office_history import reconcile_history


def _rows(db, table):
    return [row[0] for row in db.execute(f"SELECT record_json FROM {table} ORDER BY id")]


def _counts(db):
    return {
        "archive": db.execute("SELECT count(*) FROM archive_records").fetchone()[0],
        "retained": db.execute("SELECT count(*) FROM retained_records").fetchone()[0],
        "exceptions": db.execute("SELECT count(*) FROM migration_exceptions").fetchone()[0],
    }


def _snapshot(db):
    return {
        "archive": _rows(db, "archive_records"),
        "retained": _rows(db, "retained_records"),
        "exceptions": _rows(db, "migration_exceptions"),
        "budget": db.execute(
            "SELECT organization_id, amount_cents FROM budget_snapshot ORDER BY organization_id"
        ).fetchall(),
        "notifications": db.execute("SELECT count(*) FROM notification_snapshot").fetchone()[0],
    }


def _run_once(path):
    with sqlite3.connect(path) as db:
        sources = [
            (i, json.loads(body))
            for i, body in db.execute(
                "SELECT source_index, record_json FROM source_snapshot ORDER BY source_index"
            )
        ]
        mappings = {
            (org, member): current
            for org, member, current in db.execute(
                "SELECT organization_id, source_membership_id, current_membership_id FROM identity_map"
            )
        }
        all_records = [record for _, record in sources]
        report = reconcile_history(all_records, mappings)
        inserted = 0
        seen = set()
        for source_index, record in sources:
            key = (
                record.get("source_system"),
                record.get("organization_id"),
                record.get("source_number"),
            )
            if not all(key) or key in seen:
                target, reason = "migration_exceptions", "duplicate_or_missing_source_key"
            else:
                seen.add(key)
                one = reconcile_history([record], mappings)
                if one["archive"]:
                    target, reason = "archive_records", None
                elif one["retain_in_source"]:
                    target, reason = "retained_records", None
                else:
                    target, reason = "migration_exceptions", one["exceptions"][0]["reason"]
            body = json.dumps(
                {**record, **({"reason": reason} if reason else {})},
                ensure_ascii=False,
                sort_keys=True,
            )
            if target == "archive_records":
                cursor = db.execute(
                    "INSERT OR IGNORE INTO archive_records(source_system, organization_id, source_number, record_json) VALUES (?, ?, ?, ?)",
                    (*key, body),
                )
            elif target == "retained_records":
                cursor = db.execute(
                    "INSERT OR IGNORE INTO retained_records(source_system, organization_id, source_number, record_json) VALUES (?, ?, ?, ?)",
                    (*key, body),
                )
            else:
                cursor = db.execute(
                    "INSERT OR IGNORE INTO migration_exceptions(source_index, record_json) VALUES (?, ?)",
                    (source_index, body),
                )
            inserted += cursor.rowcount
        db.commit()
        result = {
            "source_count": len(sources),
            "counts": _counts(db),
            "new_rows": inserted,
            "approval_time_null_count": db.execute(
                "SELECT count(*) FROM archive_records WHERE json_extract(record_json, '$.approval_time') IS NULL"
            ).fetchone()[0],
            "notification_count": db.execute(
                "SELECT count(*) FROM notification_snapshot"
            ).fetchone()[0],
            "budget_cents": db.execute(
                "SELECT coalesce(sum(amount_cents), 0) FROM budget_snapshot"
            ).fetchone()[0],
            "report": report,
        }
        return result


def rehearse_history(records, mapped_memberships, database_path, backup_path, restored_path):
    """演练只使用新建的 SQLite 文件，存在目标时拒绝覆盖。"""
    paths = [Path(database_path), Path(backup_path), Path(restored_path)]
    if any(path.exists() for path in paths):
        raise FileExistsError("演练数据库、备份和恢复目标都必须是新路径")
    for path in paths:
        path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(paths[0]) as db:
        db.executescript("""
        CREATE TABLE source_snapshot(source_index INTEGER PRIMARY KEY, record_json TEXT NOT NULL);
        CREATE TRIGGER source_read_only_update BEFORE UPDATE ON source_snapshot BEGIN SELECT RAISE(ABORT, 'source is read only'); END;
        CREATE TRIGGER source_read_only_delete BEFORE DELETE ON source_snapshot BEGIN SELECT RAISE(ABORT, 'source is read only'); END;
        CREATE TABLE identity_map(organization_id INTEGER, source_membership_id INTEGER, current_membership_id INTEGER,
          PRIMARY KEY(organization_id, source_membership_id));
        CREATE TABLE archive_records(id INTEGER PRIMARY KEY, source_system TEXT, organization_id INTEGER, source_number TEXT,
          record_json TEXT NOT NULL, UNIQUE(source_system, organization_id, source_number));
        CREATE TRIGGER archive_read_only_update BEFORE UPDATE ON archive_records BEGIN SELECT RAISE(ABORT, 'archive is read only'); END;
        CREATE TRIGGER archive_read_only_delete BEFORE DELETE ON archive_records BEGIN SELECT RAISE(ABORT, 'archive is read only'); END;
        CREATE TABLE retained_records(id INTEGER PRIMARY KEY, source_system TEXT, organization_id INTEGER, source_number TEXT,
          record_json TEXT NOT NULL, UNIQUE(source_system, organization_id, source_number));
        CREATE TABLE migration_exceptions(id INTEGER PRIMARY KEY, source_index INTEGER UNIQUE, record_json TEXT NOT NULL);
        CREATE TABLE notification_snapshot(id INTEGER PRIMARY KEY);
        CREATE TABLE budget_snapshot(organization_id INTEGER PRIMARY KEY, amount_cents INTEGER NOT NULL);
        """)
        for i, record in enumerate(records):
            db.execute(
                "INSERT INTO source_snapshot VALUES (?, ?)",
                (i, json.dumps(record, ensure_ascii=False)),
            )
        db.executemany(
            "INSERT INTO identity_map VALUES (?, ?, ?)",
            [(org, member, current) for (org, member), current in mapped_memberships.items()],
        )
        orgs = {
            record.get("organization_id") for record in records if record.get("organization_id")
        }
        db.executemany("INSERT INTO budget_snapshot VALUES (?, ?)", [(org, 12000) for org in orgs])
        db.commit()

    first = _run_once(paths[0])
    with sqlite3.connect(paths[0]) as source, sqlite3.connect(paths[1]) as backup:
        source.backup(backup)
    second = _run_once(paths[0])
    second["notifications_delta"] = second["notification_count"] - first["notification_count"]
    second["budget_delta_cents"] = second["budget_cents"] - first["budget_cents"]
    with sqlite3.connect(paths[1]) as backup, sqlite3.connect(paths[2]) as restored:
        backup.backup(restored)
    with sqlite3.connect(paths[1]) as backup, sqlite3.connect(paths[2]) as restored:
        restore_verified = _snapshot(backup) == _snapshot(restored)
    return {
        "first_run": first,
        "second_run": second,
        "backup_path": str(paths[1]),
        "restored_path": str(paths[2]),
        "restore_verified": restore_verified,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="合成或授权导出的 JSON 文件")
    parser.add_argument("--output", type=Path, required=True, help="报告 JSON 路径")
    parser.add_argument("--database", type=Path, help="新建的隔离 SQLite 演练库路径")
    parser.add_argument("--backup", type=Path, help="第一次预演后的 SQLite 备份路径")
    parser.add_argument("--restore", type=Path, help="从备份恢复的校验库路径")
    args = parser.parse_args()
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    mapping = {
        (int(org), int(member)): int(mapped) for org, member, mapped in payload["membership_map"]
    }
    if args.database or args.backup or args.restore:
        if not all((args.database, args.backup, args.restore)):
            parser.error("--database、--backup、--restore 必须一起提供")
        result = rehearse_history(
            payload["records"], mapping, args.database, args.backup, args.restore
        )
    else:
        result = reconcile_history(payload["records"], mapping)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

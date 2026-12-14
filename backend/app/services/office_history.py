"""旧办公数据迁移的只读对账预演。"""


def reconcile_history(records: list[dict], mapped_memberships: dict[tuple[int, int], int]) -> dict:
    seen = set()
    archive, retain, exceptions = [], [], []
    for source in records:
        item = dict(source)
        key = (item.get("source_system"), item.get("organization_id"), item.get("source_number"))
        if not all(key) or key in seen:
            exceptions.append({**item, "reason": "duplicate_or_missing_source_key"})
            continue
        seen.add(key)
        if not mapped_memberships.get((item["organization_id"], item.get("source_membership_id"))):
            exceptions.append({**item, "reason": "identity_unmapped"})
            continue
        if item.get("attachment_missing") or item.get("attachment_digest_changed"):
            exceptions.append(
                {
                    **item,
                    "reason": "attachment_missing"
                    if item.get("attachment_missing")
                    else "attachment_digest_changed",
                }
            )
            continue
        if item.get("status") == "in_progress":
            retain.append(item)
        elif item.get("status") in {"approved", "rejected"}:
            item["approval_time"] = item.get("approval_time") or None
            archive.append(item)
        else:
            exceptions.append({**item, "reason": "unsupported_status"})
    return {
        "source_count": len(records),
        "archive": archive,
        "retain_in_source": retain,
        "exceptions": exceptions,
        "summary": _summary(archive, retain, exceptions),
    }


def _summary(archive, retain, exceptions):
    result = {}
    for category, items in (
        ("archive", archive),
        ("retain_in_source", retain),
        ("exceptions", exceptions),
    ):
        for item in items:
            key = (item.get("organization_id"), item.get("type", "unknown"))
            row = result.setdefault(
                key,
                {
                    "organization_id": key[0],
                    "type": key[1],
                    "archive": 0,
                    "retain_in_source": 0,
                    "exceptions": 0,
                    "amount_cents": 0,
                    "attachments": 0,
                    "attachment_digests": [],
                },
            )
            row[category] += 1
            row["amount_cents"] += item.get("amount_cents", 0) if category == "archive" else 0
            row["attachments"] += 1 if item.get("attachment_digest") else 0
            if item.get("attachment_digest"):
                row["attachment_digests"].append(item["attachment_digest"])
    for row in result.values():
        row["attachment_digests"] = sorted(set(row["attachment_digests"]))
    return list(result.values())

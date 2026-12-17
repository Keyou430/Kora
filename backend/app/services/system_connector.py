"""标准推送连接器。每个组织、每个系统仅保存最新版全量快照。"""

from datetime import UTC, datetime
from hashlib import sha256
from typing import Annotated

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.data_scope import member_filter
from app.auth.dependencies import OrganizationContext
from app.models import ConnectorRecord, ConnectorState, OrganizationMembership, User
from app.services.audit import record_audit

ExternalKey = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}$")]
MAX_ROWS = 500


class ConnectorInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Identity(ConnectorInput):
    subject: ExternalKey
    membership_id: int = Field(gt=0, le=2147483647)


class SourceRecord(ConnectorInput):
    external_id: ExternalKey
    subject: ExternalKey
    title: str = Field(min_length=1, max_length=255, pattern=r"^[^\x00-\x1f]+$")
    status: str = Field(min_length=1, max_length=64, pattern=r"^[^\x00-\x1f]+$")


class Snapshot(ConnectorInput):
    version: int = Field(gt=0, le=2147483647)
    identities: list[Identity] = Field(max_length=MAX_ROWS)
    records: list[SourceRecord] = Field(max_length=MAX_ROWS)
    clear: bool = False

    @model_validator(mode="after")
    def check_mapping(self):
        mapping = {item.subject: item.membership_id for item in self.identities}
        if len(mapping) != len(self.identities) or len(set(mapping.values())) != len(mapping):
            raise ValueError("外部账号与组织成员必须一一对应")
        if self.clear != (not self.records) or (self.clear and self.identities):
            raise ValueError("清空同步记录必须显式确认且映射和记录均为空")
        if any(row.subject not in mapping for row in self.records):
            raise ValueError("记录缺少成员映射")
        if len({row.external_id for row in self.records}) != len(self.records):
            raise ValueError("外部记录编号重复")
        return self


def active_members(org):
    member = OrganizationMembership
    return select(member.id).join(User, User.id == member.user_id).where(
        member.organization_id == org,
        member.is_active, User.is_active, member.member_type == "internal",
        or_(member.expires_at.is_(None), member.expires_at > datetime.now(UTC)),
    )


def record_query(org, code):
    return select(ConnectorRecord).where(
        ConnectorRecord.organization_id == org, ConnectorRecord.code == code,
    )


async def visible_records(db: AsyncSession, context: OrganizationContext, code: str):
    row = ConnectorRecord
    statement = record_query(context.organization_id, code).where(
        member_filter(context, row.organization_id, row.membership_id),
        row.membership_id.in_(active_members(context.organization_id)),
    ).order_by(row.external_id)
    return [
        {"external_id": item.external_id, "title": item.title, "status": item.status}
        for item in await db.scalars(statement)
    ]


async def connector_status(db, org, code):
    state = await db.get(ConnectorState, (org, code))
    count = await db.scalar(select(func.count()).select_from(record_query(org, code).subquery()))
    return {"version": state.version if state else 0, "count": count}


def conflict():
    return HTTPException(409, "同步版本冲突，请读取当前版本后重新核对")


async def advance_version(db, key, version, digest):
    # 首次写入由复合主键裁决。之后比较旧版本再更新，防止并发覆盖新快照。
    state = await db.get(ConnectorState, key)
    if state is None:
        db.add(ConnectorState(**key, version=version, digest=digest))
        await db.flush()
        return True
    if version == state.version and digest == state.digest:
        return False
    if version <= state.version:
        raise conflict()
    result = await db.execute(
        update(ConnectorState).filter_by(**key, version=state.version)
        .values(version=version, digest=digest)
    )
    if result.rowcount != 1:
        raise conflict()
    return True


async def sync_snapshot(db: AsyncSession, ctx: OrganizationContext, code: str, body: Snapshot):
    mapping = {item.subject: item.membership_id for item in body.identities}
    expected = set(mapping.values())
    if expected:
        valid = await db.scalars(active_members(ctx.organization_id).where(
            OrganizationMembership.id.in_(expected)
        ))
        if set(valid) != expected:
            raise HTTPException(422, "映射必须指向当前组织内有效的内部成员")

    key = {"organization_id": ctx.organization_id, "code": code}
    digest = sha256(body.model_dump_json().encode()).hexdigest()
    summary = {"version": body.version, "count": len(body.records)}
    try:
        changed = await advance_version(db, key, body.version, digest)
        if changed:
            await db.execute(delete(ConnectorRecord).filter_by(**key))
            db.add_all(ConnectorRecord(
                **key, external_id=row.external_id, membership_id=mapping[row.subject],
                title=row.title, status=row.status,
            ) for row in body.records)
            await record_audit(
                db, ctx.membership, action="connector.sync", resource_type="system",
                resource_id=code, details=summary,
            )
            await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise conflict() from exc
    return {**summary, "replayed": not changed}

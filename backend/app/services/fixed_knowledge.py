from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FixedKnowledgeContext:
    id: str
    kind: str
    title: str
    summary: str
    content: str
    source_name: str
    source_sha256: str | None = None


def fixed_contexts_for_username(username: str) -> tuple[FixedKnowledgeContext, ...]:
    # 保留查询接口，不再按特定用户名注入虚构的企业资料和岗位。
    return ()


def fixed_context_by_id(username: str, context_id: str) -> FixedKnowledgeContext | None:
    return next((item for item in fixed_contexts_for_username(username) if item.id == context_id), None)

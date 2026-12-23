from __future__ import annotations

import asyncio
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from uuid import uuid4
from hashlib import sha256
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from typing import Any, Protocol

from sqlalchemy import case, delete, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import KnowledgeChunk, KnowledgeEntry, KnowledgeIngestionJob
from app.services.document_parser import chunk_text
from app.services.embedding_client import EmbeddingInvalidDimension, EmbeddingUnavailable
from app.services.object_storage import ObjectStorage


PARSER_VERSION = "docling-v1"
EMBEDDING_MODEL = "text-embedding-v4"
EMBEDDING_DIMENSION = 1024
MAX_ATTEMPTS = 3
LEASE_SECONDS = 900
_sqlite_claim_lock = asyncio.Lock()


class EmbeddingProvider(Protocol):
    async def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class EmptyDocument(RuntimeError):
    pass


def queued_job_claim_statement(dialect_name: str):
    statement = (
        select(KnowledgeIngestionJob)
        .where(
            KnowledgeIngestionJob.status == "queued",
            KnowledgeIngestionJob.attempts < MAX_ATTEMPTS,
        )
        .order_by(KnowledgeIngestionJob.created_at, KnowledgeIngestionJob.id)
        .limit(1)
    )
    if dialect_name == "postgresql":
        return statement.with_for_update(skip_locked=True)
    return statement


async def _claim_next_job_unlocked(db: AsyncSession) -> KnowledgeIngestionJob | None:
    dialect_name = db.get_bind().dialect.name
    now = datetime.now(UTC)
    # 进程意外退出或升级前遗留的任务由下一轮领取回收。旧令牌不能再发布结果。
    await db.execute(update(KnowledgeIngestionJob).where(
        KnowledgeIngestionJob.status.in_(("processing", "cancel_requested")),
        or_(KnowledgeIngestionJob.lease_until.is_(None), KnowledgeIngestionJob.lease_until <= now),
    ).values(status=case(
        (KnowledgeIngestionJob.status == "cancel_requested", "cancelled"),
        (KnowledgeIngestionJob.attempts >= MAX_ATTEMPTS, "failed"),
        else_="queued",
    ), claim_token=None, lease_until=None, last_error_code="lease_expired").execution_options(synchronize_session=False))
    job = await db.scalar(queued_job_claim_statement(dialect_name).execution_options(populate_existing=True))
    if job is None:
        await db.commit()
        return None
    job.claim_token = uuid4().hex
    job.lease_until = now + timedelta(seconds=LEASE_SECONDS)
    job.status = "processing"
    job.attempts += 1
    job.last_error_code = None
    await db.commit()
    return job


async def claim_next_job(db: AsyncSession) -> KnowledgeIngestionJob | None:
    if db.get_bind().dialect.name == "sqlite":
        async with _sqlite_claim_lock:
            return await _claim_next_job_unlocked(db)
    return await _claim_next_job_unlocked(db)


def active_ingestion_cancel_statement(dialect_name: str, entry_id: int):
    statement = select(KnowledgeIngestionJob).where(
        KnowledgeIngestionJob.knowledge_entry_id == entry_id,
        KnowledgeIngestionJob.status.in_(("queued", "processing")),
    )
    if dialect_name == "postgresql":
        return statement.with_for_update()
    return statement


async def cancel_active_ingestions(db: AsyncSession, entry_id: int) -> None:
    statement = active_ingestion_cancel_statement(db.get_bind().dialect.name, entry_id)
    jobs = list((await db.scalars(statement)).all())
    for job in jobs:
        job.status = "cancelled"
    await db.flush()


async def entry_content_sha256(entry: KnowledgeEntry, storage: ObjectStorage) -> str:
    if entry.type == "file" and entry.file_path:
        content = await storage.open_read(entry.file_path)
    else:
        content = (entry.content or "").encode("utf-8")
    return sha256(content).hexdigest()


async def enqueue_ingestion(
    db: AsyncSession,
    entry: KnowledgeEntry,
    storage: ObjectStorage,
) -> KnowledgeIngestionJob:
    entry_id = entry.id
    await db.refresh(entry, with_for_update=True)
    content_sha256 = await entry_content_sha256(entry, storage)
    existing = await db.scalar(
        select(KnowledgeIngestionJob).where(
            KnowledgeIngestionJob.knowledge_entry_id == entry_id,
            KnowledgeIngestionJob.content_sha256 == content_sha256,
        )
    )
    if existing is not None:
        # 相同正文可能来自历史版本，其分块已被新版本替换。
        if existing.status == "cancelled" or (existing.status == "ready" and not await db.scalar(
            select(KnowledgeChunk.id).filter_by(knowledge_entry_id=entry_id, content_sha256=content_sha256).limit(1)
        )):
            existing.status = "queued"
            existing.attempts = 0
            existing.claim_token = existing.lease_until = existing.last_error_code = None
            existing.created_at = datetime.now(UTC)
        await db.commit()
        return existing

    job = KnowledgeIngestionJob(
        organization_id=entry.organization_id,
        user_id=entry.user_id,
        knowledge_entry_id=entry.id,
        content_sha256=content_sha256,
        status="queued",
        attempts=0,
        parser_version=PARSER_VERSION,
        embedding_model=EMBEDDING_MODEL,
        embedding_dimension=EMBEDDING_DIMENSION,
    )
    db.add(job)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        existing = await db.scalar(
            select(KnowledgeIngestionJob).where(
                KnowledgeIngestionJob.knowledge_entry_id == entry_id,
                KnowledgeIngestionJob.content_sha256 == content_sha256,
            )
        )
        if existing is None:
            raise
        return existing
    await db.refresh(job)
    return job


class KnowledgeIngestionProcessor:
    def __init__(
        self,
        session_factory: Callable[[], Any],
        *,
        storage: ObjectStorage,
        parser: Any,
        embedding_client: EmbeddingProvider,
    ) -> None:
        self._session_factory = session_factory
        self._storage = storage
        self._parser = parser
        self._embedding_client = embedding_client

    async def process_next(self) -> bool:
        async with self._session_factory() as claim_db:
            claimed = await claim_next_job(claim_db)
        if claimed is None:
            return False

        try:
            # 处理超时早于租期，避免卡住的外部解析或向量服务占用工作进程。
            async with asyncio.timeout(LEASE_SECONDS - 10):
                await self._process_claimed(claimed.id, claimed.claim_token)
        except Exception as exc:
            await self._record_failure(claimed.id, claimed.claim_token, self._stable_error_code(exc))
        return True

    async def _process_claimed(self, job_id: int, token: str) -> None:
        async with self._session_factory() as db:
            job = await db.get(KnowledgeIngestionJob, job_id)
            if job is None or job.status != "processing" or job.claim_token != token:
                return
            entry = await db.get(KnowledgeEntry, job.knowledge_entry_id)
            if entry is None:
                return
            # 外部计算不占用数据库事务，回写时重新锁定条目并确认内容及领取身份。
            await db.commit()
            text = await self._load_entry_text(entry)
            chunks = chunk_text(text)
            if not chunks:
                raise EmptyDocument("empty_document")
            vectors = await self._embedding_client.embed([chunk.text for chunk in chunks])
            if len(vectors) != len(chunks):
                raise RuntimeError("embedding_unavailable")

            await db.refresh(entry, with_for_update=True)
            job = await db.scalar(
                select(KnowledgeIngestionJob)
                .execution_options(populate_existing=True)
                .where(KnowledgeIngestionJob.id == job_id)
                .with_for_update()
            )
            if job is None or job.claim_token != token:
                return
            if job.status == "cancel_requested":
                job.status = "cancelled"
                await db.commit()
                return
            if job.status != "processing":
                return
            if entry.archived_at is not None or (
                entry.type != "file" and await entry_content_sha256(entry, self._storage) != job.content_sha256
            ):
                job.status = "cancelled"
                await db.commit()
                return

            await db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.knowledge_entry_id == entry.id))
            await db.execute(update(KnowledgeIngestionJob).where(
                KnowledgeIngestionJob.knowledge_entry_id == entry.id,
                KnowledgeIngestionJob.status == "ready",
                KnowledgeIngestionJob.id != job.id,
            ).values(status="cancelled"))
            db.add_all(
                [
                    KnowledgeChunk(
                        organization_id=job.organization_id,
                        user_id=job.user_id,
                        knowledge_entry_id=job.knowledge_entry_id,
                        content_sha256=job.content_sha256,
                        ordinal=chunk.ordinal,
                        text=chunk.text,
                        text_sha256=sha256(chunk.text.encode("utf-8")).hexdigest(),
                        source_locator=f"chunk:{chunk.ordinal}",
                        embedding=vector,
                    )
                    for chunk, vector in zip(chunks, vectors, strict=True)
                ]
            )
            job.status = "ready"
            job.last_error_code = None
            await db.commit()

    async def _load_entry_text(self, entry: KnowledgeEntry) -> str:
        if entry.type != "file":
            return entry.content or ""
        if not entry.file_path:
            raise RuntimeError("source_unavailable")
        content = await self._storage.open_read(entry.file_path)
        suffix = PurePosixPath(entry.file_path.replace("\\", "/")).suffix.lower()
        with TemporaryDirectory(prefix="knowledge-ingestion-") as temporary_directory:
            source_path = Path(temporary_directory) / f"source{suffix}"
            await asyncio.to_thread(source_path.write_bytes, content)
            parsed = await asyncio.to_thread(self._parser.parse, source_path)
            return parsed.markdown

    async def _record_failure(self, job_id: int, token: str, error_code: str) -> None:
        async with self._session_factory() as db:
            job = await db.get(KnowledgeIngestionJob, job_id, with_for_update=True)
            if job is None or job.claim_token != token:
                return
            if job.status == "cancel_requested":
                job.status = "cancelled"
                job.last_error_code = None
                await db.commit()
                return
            if job.status != "processing":
                return
            job.status = "failed" if job.attempts >= MAX_ATTEMPTS else "queued"
            job.last_error_code = error_code
            await db.commit()

    @staticmethod
    def _stable_error_code(exc: Exception) -> str:
        if isinstance(exc, EmptyDocument):
            return "empty_document"
        if isinstance(exc, EmbeddingInvalidDimension):
            return "embedding_invalid_dimension"
        if isinstance(exc, EmbeddingUnavailable):
            return "embedding_unavailable"
        return "ingestion_failed"

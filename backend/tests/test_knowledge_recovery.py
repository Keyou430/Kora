"""知识更新、任务并发和上传的回归用例。"""
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.database import SessionLocal
from app.models import KnowledgeChunk, KnowledgeIngestionJob as Job
from app.routers import knowledge
from app.services import knowledge_ingestion as ingestion


async def source(client, headers):
    async with SessionLocal() as db:
        await db.execute(update(Job).where(Job.status.in_(["queued", "processing"])).values(status="cancelled"))
        await db.commit()
    response = await client.post("/api/knowledge", headers=headers, json={
        "title": "恢复测试", "type": "workflow_result", "content": "第一版",
    })
    return response.json()["id"]


class Embedding:
    async def embed(self, texts):
        return [[0.1] * 1024 for _ in texts]


def processor(provider):
    return ingestion.KnowledgeIngestionProcessor(
        SessionLocal, storage=None, parser=None, embedding_client=provider,
    )


@pytest.mark.asyncio
async def test_restore_old_version_rebuilds_removed_chunks(client, admin_headers):
    entry = await source(client, admin_headers)
    path = f"/api/knowledge/{entry}"
    for version in ("第一版", "第二版", "第一版"):
        assert (await client.put(path, headers=admin_headers, json={"content": version})).status_code == 200
        await client.post(path + "/ingest", headers=admin_headers)
        assert await processor(Embedding()).process_next()
        async with SessionLocal() as db:
            assert list(await db.scalars(select(KnowledgeChunk.text).filter_by(knowledge_entry_id=entry))) == [version]


@pytest.mark.asyncio
async def test_cancel_during_embedding(client, admin_headers):
    entry = await source(client, admin_headers)
    job = (await client.post(f"/api/knowledge/{entry}/ingest", headers=admin_headers)).json()["id"]

    class Cancel(Embedding):
        async def embed(self, texts):
            response = await client.post(f"/api/knowledge/operations/jobs/{job}/cancel", headers=admin_headers)
            assert response.json()["status"] == "cancel_requested"
            return await super().embed(texts)

    await processor(Cancel()).process_next()
    async with SessionLocal() as db:
        assert (await db.get(Job, job)).status == "cancelled"
        assert not await db.scalar(select(KnowledgeChunk.id).filter_by(knowledge_entry_id=entry))


@pytest.mark.asyncio
async def test_expired_claim_cannot_publish(client, admin_headers):
    entry = await source(client, admin_headers)
    await client.post(f"/api/knowledge/{entry}/ingest", headers=admin_headers)
    async with SessionLocal() as db:
        job = await ingestion.claim_next_job(db)
        original = job.claim_token
        job.lease_until = datetime.now(UTC) - timedelta(seconds=1)
        await db.commit()
    async with SessionLocal() as db:
        retry = await ingestion.claim_next_job(db)
        assert retry.id == job.id and retry.claim_token != original
    await processor(Embedding())._process_claimed(job.id, original)
    async with SessionLocal() as db:
        assert (await db.get(Job, job.id)).status == "processing"
    await processor(Embedding())._process_claimed(job.id, retry.claim_token)


@pytest.mark.asyncio
async def test_upload_rollback_retry_and_chinese_download(client, admin_headers, monkeypatch):
    collection = (await client.post("/api/knowledge/collections", headers=admin_headers,
                                    json={"name": "恢复测试目录"})).json()["id"]

    async def upload():
        return await client.post("/api/knowledge/upload", headers=admin_headers,
            data={"title": "员工手册.txt", "collection_id": collection,
                  "upload_id": "4fb1a7e7-91ad-40be-9965-e3aa433cb3e1"},
            files={"file": ("员工手册.txt", b"content", "text/plain")})

    async def fail(*args, **kwargs):
        raise RuntimeError("模拟入队失败")

    with monkeypatch.context() as patch:
        patch.setattr(knowledge, "enqueue_ingestion", fail)
        assert (await upload()).status_code == 500
    listing = await client.get("/api/knowledge", params={"collection_id": collection}, headers=admin_headers)
    assert listing.json()["total"] == 0
    entry = (await upload()).json()["id"]
    assert (await upload()).json()["id"] == entry
    result = await client.get(f"/api/knowledge/{entry}/download", headers=admin_headers)
    assert result.content == b"content"
    assert "filename*=UTF-8" in result.headers["content-disposition"]

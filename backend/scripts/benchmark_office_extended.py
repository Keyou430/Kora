"""五类办公业务真实进程内并发基准；仅用于隔离的本机 test_kora。"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import time
import sys
from pathlib import Path
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import multiprocessing
from contextlib import asynccontextmanager
from urllib.parse import urlparse
from uuid import uuid4
from types import SimpleNamespace

BACKEND = Path(__file__).resolve().parents[1]
KINDS = ("vacancy", "candidate", "training", "care", "purchase")


def validate_database_target(database_url: str) -> None:
    parsed = urlparse(database_url)
    if not (
        parsed.scheme in {"postgresql", "postgresql+asyncpg"}
        and parsed.hostname in {"127.0.0.1", "localhost"}
        and parsed.path.strip("/") == "test_kora"
        and not parsed.query
        and not parsed.fragment
        and parsed.username
        and re.fullmatch(r"/[a-zA-Z0-9_-]+", parsed.path)
    ):
        raise ValueError("拒绝连接：仅允许显式配置的本机 test_kora PostgreSQL 测试库")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=12, help="每个进程中每类业务的样本数")
    parser.add_argument("--concurrency", type=int, default=60, help="并发上限，默认 60")
    parser.add_argument("--pool", type=int, choices=range(1, 16), default=15, help="本机测试连接上限")
    parser.add_argument("--processes", type=int, choices=(1, 5), default=1, help="同步压测的独立进程数")
    args = parser.parse_args()
    if args.pool % args.processes or args.concurrency % args.processes:
        parser.error("连接与并发总数必须能被进程数整除")
    if args.count < 1 or args.count > 1000:
        parser.error("--count 必须在 1 到 1000 之间")
    if not 1 <= args.concurrency <= 100:
        parser.error("--concurrency 必须在 1 到 100 之间")
    return args


def percentile(values: list[float], quantile: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    at = (len(ordered) - 1) * quantile
    low = int(at)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (at - low)


def summarize(latencies: list[float], successes: list[bool]) -> dict[str, int | float]:
    return {
        "completed": sum(successes),
        "errors": len(successes) - sum(successes),
        "p95_ms": round(percentile(latencies, .95) * 1000, 2),
    }


def interleave(batches: dict[str, list[int]]) -> list[tuple[str, int]]:
    """轮流取五类工作，避免每一类形成单独的并发波次。"""
    return [(kind, batches[kind][index]) for index in range(max(map(len, batches.values()), default=0))
            for kind in KINDS if index < len(batches.get(kind, []))]


def _node(key: str = "manager", members=None, action: str = "approve", source=None):
    return {"key": key, "name": key, "action": action,
            "source": source or ("members" if members else "manager"), "members": members or []}


@asynccontextmanager
async def isolated_team(client, pool, *, keep_schema=False):
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from app.database import Base, get_db
    from app.main import app
    from office_support import build_team

    raw_url = os.getenv("OFFICE_TEST_POSTGRES_URL")
    if not raw_url:
        raise ValueError("必须显式配置 OFFICE_TEST_POSTGRES_URL")
    validate_database_target(raw_url)
    schema = "office_ext_" + uuid4().hex
    completed = False
    engine = create_async_engine(raw_url.replace("postgresql://", "postgresql+asyncpg://"),
                                 pool_size=pool, max_overflow=0, connect_args={"server_settings": {"search_path": schema + ",public"}})
    try:
        async with engine.begin() as conn:
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public"))
            await conn.execute(text('CREATE SCHEMA "' + schema + '"'))
            await conn.run_sync(Base.metadata.create_all, checkfirst=False)
        team = await build_team(async_sessionmaker(engine, expire_on_commit=False), client)
        yield team, engine, schema
        completed = True
    finally:
        app.dependency_overrides.pop(get_db, None)
        if not keep_schema or not completed:
            async with engine.begin() as conn:
                await conn.execute(text('DROP SCHEMA IF EXISTS "' + schema + '" CASCADE'))
        await engine.dispose()


@asynccontextmanager
async def shared_team(client, pool, config):
    """连接主进程预置的同一 schema、组织及合成候选人。"""
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from app.database import get_db
    from app.main import app
    from office_support import office_client

    raw_url = os.environ["OFFICE_TEST_POSTGRES_URL"]
    validate_database_target(raw_url)
    engine = create_async_engine(raw_url.replace("postgresql://", "postgresql+asyncpg://"),
        pool_size=pool, max_overflow=0,
        connect_args={"server_settings": {"search_path": config["schema"] + ",public"}})
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override():
        async with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override
    try:
        # 沿用主进程已与成员顺序对应的 token，避免子进程重新查询时打乱合成候选人的 actor 索引。
        headers = config["headers"]
        team = SimpleNamespace(api=office_client(client, headers), headers=headers,
            db=factory, org=config["org"], other=config["other"], ids=config["ids"],
            users=config["users"], candidates=config["candidates"],
            vacancy_id=config["vacancy_id"])
        yield team, engine
    finally:
        app.dependency_overrides.pop(get_db, None)
        await engine.dispose()


async def prepare_shared(args):
    from httpx import ASGITransport, AsyncClient
    from app.main import app

    schema = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as client:
            async with isolated_team(client, args.pool, keep_schema=True) as (team, _engine, schema):
                total = args.count * args.processes
                position, today = await _prepare(team, total)
                vacancy = (await team.api(0, "/vacancies"))["items"][0]
                vacancy_id = vacancy["id"]
                if f"余 {total} 人" not in vacancy["label"]:
                    raise RuntimeError("共享招聘需求名额与候选人样本数不一致")
                config = {"schema": schema, "org": team.org,
                    "other": team.other, "ids": team.ids, "users": team.users, "headers": team.headers,
                    "candidates": team.candidates, "position": position, "today": today,
                    "vacancy_id": vacancy_id}
        return config
    except BaseException:
        if schema:
            await drop_shared({"schema": schema})
        raise


@asynccontextmanager
async def team_for_run(client, args):
    if getattr(args, "shared_config", None):
        async with shared_team(client, args.pool, args.shared_config) as (team, engine):
            yield team, engine, args.shared_config["position"], args.shared_config["today"], args.worker_index * args.count
    else:
        async with isolated_team(client, args.pool) as (team, engine, _schema):
            position, today = await _prepare(team, args.count)
            team.vacancy_id = (await team.api(0, "/vacancies"))["items"][0]["id"]
            yield team, engine, position, today, 0


async def _publish(team, kind, nodes):
    from test_office_flow_rules import publish
    await publish(team, nodes, kind)


async def _start(team, actor, form):
    draft = await team.api(actor, "/requests", form, expect=201)
    path = f"/requests/{draft['id']}"
    route = await team.api(actor, path + "/route")
    return await team.api(actor, path + "/submit", {"version": 1, "route_token": route["route_token"]})


async def _vote(team, row, actor):
    path = f"/requests/{row['id']}"
    detail = await team.api(actor, path)
    return await team.api(actor, path + "/decisions", {
        "action": "approve", "version": detail["version"],
        "step_id": detail["current_step_id"], "node_task_id": detail["node_task_id"],
        "comment": "基准流程核验",
    })


async def _action(team, actor, path, comment, **extra):
    detail = await team.api(actor, path)
    body = {"node_task_id": detail["node_task_id"], "version": detail["version"],
            "action": "complete", "comment": comment, **extra}
    return await team.api(actor, path + "/actions", body)


async def _prepare(team, count):
    from datetime import UTC, datetime, timedelta
    from test_office_flow_rules import node
    from test_office_scale import add_departments

    position = (await team.api(0, "/personnel/positions"))["items"][0]["id"]
    today = (datetime.now(UTC) + timedelta(hours=8)).date().isoformat()
    await _publish(team, "vacancy", [node()])
    await _publish(team, "candidate", [node("interview"), node("offer", [team.ids[2]])])
    await _publish(team, "training", [node(), _node("checkin", action="checkin", source="applicant"),
                                     node("assess", [team.ids[2]], action="assess")])
    await _publish(team, "care", [node(), _node("feedback", action="feedback", source="applicant")])
    await _publish(team, "purchase", [node(), node("quote", [team.ids[2]], action="quote"),
                                     node("order", [team.ids[2]], action="order"),
                                     node("receive", [team.ids[3]], action="receive")])
    await _publish(team, "onboard", [node(), node("register", [team.ids[4]], action="register")])
    vacancy = await _start(team, 0, {"kind": "vacancy", "reason": "基准岗位", "fields": {"position_id": position, "slots": count}})
    await _vote(team, vacancy, 1)
    team.candidates = [actor for _, actor in await add_departments(team, count)]
    return position, today


async def _scenario(team, kind, index, position, today):
    if kind == "vacancy":
        row = await _start(team, 0, {"kind": kind, "reason": f"招聘岗位-{index}",
                                     "fields": {"position_id": position, "slots": 1}})
        await _vote(team, row, 1)
    elif kind == "candidate":
        actor = team.candidates[index]
        row = await _start(team, actor, {"kind": kind, "reason": f"候选人-{index}",
                                     "fields": {"vacancy_id": team.vacancy_id, "profile": f"合成履历-{index}"}})
        await _vote(team, row, 1)
        await _vote(team, row, 2)
        linked = await _start(team, actor, {"kind": "onboard", "reason": f"入职-{index}",
                                        "fields": {"position_id": position, "candidate_id": row["id"]}})
        await _vote(team, linked, 1)
        await _action(team, 4, f"/requests/{linked['id']}", "登记入职")
    elif kind == "training":
        row = await _start(team, 0, {"kind": kind, "reason": f"培训-{index}",
                                     "fields": {"title": "安全培训", "date": today}})
        await _vote(team, row, 1)
        path = f"/requests/{row['id']}"
        await _action(team, 0, path, "完成签到")
        await _action(team, 2, path, "考核通过", action="complete", score=90)
    elif kind == "care":
        row = await _start(team, 0, {"kind": kind, "reason": f"活动-{index}",
                                     "fields": {"title": "员工交流", "date": today}})
        await _vote(team, row, 1)
        await _action(team, 0, f"/requests/{row['id']}", "活动顺利完成")
    else:
        row = await _start(team, 0, {"kind": kind, "reason": f"采购-{index}",
                                     "fields": {"item": "测试耗材", "unit": "件", "quantity": 1}})
        await _vote(team, row, 1)
        path = f"/requests/{row['id']}"
        await _action(team, 2, path, "供应商甲", price_cents=1200)
        await _action(team, 2, path, "确认采购")
        await _action(team, 3, path, "收货无误")
    return True


def collect_pool(engine, team):
    from sqlalchemy import event

    samples = {"hold": [], "queue": [], "request": []}
    peak = [0]

    # 连接池获取耗时包含排队和首次物理建连，不含路由与业务 SQL 执行。
    original_do_get = engine.pool._do_get

    def measured_do_get():
        began = time.perf_counter()
        try:
            return original_do_get()
        finally:
            samples["queue"].append(time.perf_counter() - began)

    engine.pool._do_get = measured_do_get

    api = team.api

    async def measured_api(*args, **kwargs):
        # 连同请求编码、响应校验和出错请求一起计时，异常仍交给业务场景计数。
        began = time.perf_counter()
        try:
            return await api(*args, **kwargs)
        finally:
            samples["request"].append(time.perf_counter() - began)

    team.api = measured_api

    @event.listens_for(engine.sync_engine, "checkout")
    def checkout(_conn, record, _proxy):
        now = time.perf_counter()
        record.info["borrowed"] = now
        peak[0] = max(peak[0], engine.pool.checkedout())

    @event.listens_for(engine.sync_engine, "checkin")
    def checkin(_conn, record):
        samples["hold"].append(time.perf_counter() - record.info["borrowed"])

    return samples, peak


async def run(args: argparse.Namespace) -> dict:
    from httpx import ASGITransport, AsyncClient
    from app.main import app
    from app.models.office_flow import FlowTask
    from sqlalchemy import func, select

    batches = {}
    timings = defaultdict(list)
    successes = defaultdict(list)
    failures = defaultdict(int)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as client:
      async with team_for_run(client, args) as (team, engine, position, today, offset):
        batches = {kind: list(range(offset, offset + args.count)) for kind in KINDS}
        samples, peak = collect_pool(engine, team)
        semaphore = asyncio.Semaphore(args.concurrency)
        if args.processes > 1:
            start_barrier.wait()
        wall = time.perf_counter()
        loop_lag = []
        stop_observing = asyncio.Event()

        async def observe_loop():
            while not stop_observing.is_set():
                target = time.perf_counter() + 0.05
                try:
                    await asyncio.wait_for(stop_observing.wait(), timeout=0.05)
                except asyncio.TimeoutError:
                    loop_lag.append(max(0.0, time.perf_counter() - target))

        async def one(kind, index):
            ok = False
            try:
                async with semaphore:
                    started = time.perf_counter()
                    await _scenario(team, kind, index, position, today)
                ok = True
            except Exception as exc:
                # 仅保留异常类型和出错调用位置，禁止输出请求正文、凭据和连接串。
                import traceback
                frames = traceback.extract_tb(exc.__traceback__)
                step = next((f.lineno for f in reversed(frames)
                             if f.name in {"_start", "_vote", "_action", "_scenario"}), 0)
                failures[f"{kind}:{step}:{type(exc).__name__}"] += 1
            timings[kind].append(time.perf_counter() - started)
            successes[kind].append(ok)

        observer = asyncio.create_task(observe_loop())
        await asyncio.gather(*(one(kind, index) for kind, index in interleave(batches)))
        stop_observing.set()
        await observer
        samples["loop_lag"] = loop_lag
        seconds = time.perf_counter() - wall
        # 排除末尾对账查询，避免把验证阶段的连接占用混入性能样本。
        samples = {key: values.copy() for key, values in samples.items()}
        if getattr(args, "shared_config", None):
            completed, pending = {}, 0
        else:
            async with team.db() as db:
                from app.models.office_flow import FlowRun
                completed = dict((await db.execute(select(FlowRun.kind, func.count())
                                  .where(FlowRun.status == "completed").group_by(FlowRun.kind))).all())
                completed["vacancy"] -= 1
                pending = await db.scalar(select(func.count()).select_from(FlowTask).where(
                    FlowTask.state.in_(("pending", "claimed"))))
        return {
            "failures": dict(failures), "seconds": seconds, "connections_peak": peak[0],
            "completed_runs": completed, "samples": samples, "timings": dict(timings),
            "successes": dict(successes), "unsettled_active_tasks": int(pending or 0),
        }


def combine(fragments, concurrency, pool):
    # 不能取各进程分位数的平均值。各进程完成后的原始样本合并，再计算总体 P95。
    samples = defaultdict(list)
    timings = defaultdict(list)
    successes = defaultdict(list)
    failures, completed = Counter(), Counter()
    for fragment in fragments:
        for name, destination in (("samples", samples), ("timings", timings), ("successes", successes)):
            for key, values in fragment[name].items():
                destination[key].extend(values)
        failures.update(fragment["failures"])
        completed.update(fragment["completed_runs"])
    return {
        "processes": len(fragments), "pool": pool * len(fragments), "failures": dict(failures),
        "seconds": round(max(f["seconds"] for f in fragments), 3),
        "connections_peak": sum(f["connections_peak"] for f in fragments),
        "requests": len(samples["request"]), "completed_runs": dict(completed),
        "p95_ms": {k: round(percentile(v, .95) * 1000, 2) for k, v in samples.items()},
        "concurrency": concurrency * len(fragments), "requested_per_kind": len(timings["vacancy"]),
        "business": {kind: summarize(timings[kind], successes[kind]) for kind in KINDS},
        "unsettled_active_tasks": sum(f["unsettled_active_tasks"] for f in fragments),
    }


def init_process(barrier):
    global start_barrier
    start_barrier = barrier


def worker(args):
    return asyncio.run(run(args))


async def reconcile_shared(config):
    from sqlalchemy import func, select
    from sqlalchemy.ext.asyncio import create_async_engine
    from app.models.office_flow import FlowRun, FlowTask

    raw_url = os.environ["OFFICE_TEST_POSTGRES_URL"]
    validate_database_target(raw_url)
    engine = create_async_engine(raw_url.replace("postgresql://", "postgresql+asyncpg://"),
        pool_size=1, max_overflow=0,
        connect_args={"server_settings": {"search_path": config["schema"] + ",public"}})
    try:
        async with engine.connect() as db:
            completed = dict((await db.execute(select(FlowRun.kind, func.count())
                .where(FlowRun.status == "completed").group_by(FlowRun.kind))).all())
            completed["vacancy"] -= 1
            pending = await db.scalar(select(func.count()).select_from(FlowTask).where(
                FlowTask.state.in_(("pending", "claimed"))))
            await db.commit()
        return completed, int(pending or 0)
    finally:
        await engine.dispose()


async def drop_shared(config):
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    raw_url = os.environ["OFFICE_TEST_POSTGRES_URL"]
    validate_database_target(raw_url)
    engine = create_async_engine(raw_url.replace("postgresql://", "postgresql+asyncpg://"),
                                 pool_size=1, max_overflow=0)
    try:
        async with engine.begin() as conn:
            await conn.execute(text('DROP SCHEMA IF EXISTS "' + config["schema"] + '" CASCADE'))
    finally:
        await engine.dispose()


def main() -> None:
    sys.path[:0] = [str(BACKEND), str(BACKEND / "tests")]
    args = parse_args()
    args.pool //= args.processes
    args.concurrency //= args.processes
    config = None
    if args.processes == 1:
        fragments = [worker(args)]
    else:
        config = asyncio.run(prepare_shared(args))
        try:
            ctx = multiprocessing.get_context("spawn")
            # 五进程共享预置 schema、组织、招聘需求和候选人集，每个进程只操作自己的样本编号。
            with ProcessPoolExecutor(max_workers=args.processes, mp_context=ctx, initializer=init_process,
                                     initargs=(ctx.Barrier(args.processes, timeout=240),)) as pool:
                jobs = []
                for index in range(args.processes):
                    job_args = argparse.Namespace(**vars(args))
                    job_args.shared_config = config
                    job_args.worker_index = index
                    jobs.append(job_args)
                fragments = list(pool.map(worker, jobs))
            completed, pending = asyncio.run(reconcile_shared(config))
        finally:
            asyncio.run(drop_shared(config))
    result = combine(fragments, args.concurrency, args.pool)
    if config:
        result["completed_runs"] = completed
        result["unsettled_active_tasks"] = pending
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    print(rendered)
    if result["unsettled_active_tasks"] or any(
        result["completed_runs"].get(k) != args.count * args.processes for k in (*KINDS, "onboard")
    ) or any(v["errors"] for v in result["business"].values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

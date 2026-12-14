"""Local-only office performance benchmark for a newly created PostgreSQL database."""

from __future__ import annotations

import argparse
import asyncio
from contextvars import ContextVar
import re
import sys
import json
import os
import platform
import time
from pathlib import Path
from urllib.parse import urlparse


def validate_database_target(
    database_url: str,
    *,
    expected_host: str | None = None,
    expected_port: int | None = None,
    expected_user: str | None = None,
) -> None:
    parsed = urlparse(database_url)
    env_host, env_port, env_user = (os.getenv("PGHOST"), os.getenv("PGPORT"), os.getenv("PGUSER"))
    if not (
        parsed.scheme in {"postgresql", "postgresql+asyncpg"}
        and parsed.hostname in {"127.0.0.1", "localhost"}
        and parsed.path.strip("/") == os.getenv("KORA_BENCH_DB", "kora_office_benchmark")
        and re.fullmatch(r"/kora_office_benchmark(?:_[a-z0-9]+)?", parsed.path)
        and parsed.username
        and (expected_host is None or parsed.hostname == expected_host)
        and (expected_port is None or parsed.port == expected_port)
        and (expected_user is None or parsed.username == expected_user)
        and (not env_host or parsed.hostname == env_host)
        and (not env_port or parsed.port == int(env_port))
        and (not env_user or parsed.username == env_user)
    ):
        raise ValueError("拒绝连接：仅允许 PG 环境变量指定的本机专用 benchmark 空库")


def percentile(values: list[float], quantile: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    position = (len(ordered) - 1) * quantile
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def summarize(latencies: list[float], successes: list[bool]) -> dict[str, int | float]:
    return {
        "requests": len(latencies),
        "p50_ms": round(percentile(latencies, 0.50) * 1000, 2),
        "p95_ms": round(percentile(latencies, 0.95) * 1000, 2),
        "p99_ms": round(percentile(latencies, 0.99) * 1000, 2),
        "error_rate": round(1 - sum(successes) / len(successes), 6) if successes else 0.0,
    }


def request_timings(samples):
    # 逐请求拆分耗时后再计算分位数。SQL 包含异步驱动等待及事件循环恢复的时间。
    before = [start for _, start, _ in samples]
    sql = [elapsed for _, _, elapsed in samples]
    other = [max(0, total - start - elapsed) for total, start, elapsed in samples]
    return {
        key + "_p95_ms": round(percentile(values, 0.95) * 1000, 2)
        for key, values in (("pre_checkout", before), ("sql", sql), ("other", other))
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Local-only office performance benchmark")
    parser.add_argument("--profile", choices=("pilot",), default="pilot")
    parser.add_argument("--template", action="store_true", help="启用固定模板及路径预览")
    parser.add_argument("--template-backlog", action="store_true", help="存量待办也绑定固定模板")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--projects", type=int, default=100)
    parser.add_argument("--concurrencies", type=int, nargs="+", default=[10, 30, 60])
    parser.add_argument("--warmup-seconds", type=int, default=60)
    parser.add_argument("--duration-seconds", type=int, default=300)
    parser.add_argument("--report", type=Path, default=Path("office-perf.json"))
    args = parser.parse_args()
    if args.template_backlog and not args.template:
        parser.error("--template-backlog 需要同时启用 --template")
    return args


async def run(args: argparse.Namespace) -> dict:
    from sqlalchemy import text
    from sqlalchemy.engine import URL
    from sqlalchemy.ext.asyncio import create_async_engine

    host, port, user, password = (
        os.getenv("PGHOST", ""),
        os.getenv("PGPORT", ""),
        os.getenv("PGUSER", ""),
        os.getenv("PGPASSWORD", ""),
    )
    database = os.getenv("KORA_BENCH_DB", "kora_office_benchmark")
    if not host or not port or not user or not password:
        raise ValueError("需要 PGHOST、PGPORT、PGUSER、PGPASSWORD 环境变量")
    url = URL.create(
        "postgresql+asyncpg",
        username=user,
        password=password,
        host=host,
        port=int(port),
        database=database,
    )
    validate_database_target(
        url.render_as_string(hide_password=True),
        expected_host=host,
        expected_port=int(port),
        expected_user=user,
    )
    engine = create_async_engine(url)
    try:
        async with engine.connect() as conn:
            count = await conn.scalar(
                text(
                    "SELECT count(*) FROM information_schema.tables "
                    "WHERE table_schema='public' AND table_type='BASE TABLE'"
                )
            )
        if count:
            raise ValueError("目标隔离数据库不为空，停止运行")
        os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)
        sys.path[:0] = [str(Path(__file__).resolve().parents[1] / d) for d in ("", "tests")]
        from app.database import Base, SessionLocal, engine as db
        from app.main import app
        from httpx import ASGITransport, AsyncClient
        from office_support import build_team

        if db.url != url:
            raise ValueError("应用连接与测试库不同")
        try:
            async with db.begin() as c:
                await c.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
                await c.run_sync(Base.metadata.create_all)
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://localhost"
            ) as client:
                team = await build_team(SessionLocal, client)
                async with db.begin() as c:
                    sizes = await seed(c, team, args.seed)
                return await measure(args, db, engine, team, client, sizes)
        finally:
            await db.dispose()
    finally:
        await engine.dispose()


async def seed(c, t, seed):
    from sqlalchemy import text

    bind = dict(
        org=t.org, other=t.other, mid=t.ids[0], user=t.users[0], reviewer=t.ids[1], seed=seed
    )
    for sql in [
        """INSERT INTO users(username,email,normalized_email,password_hash,role_id,default_organization_id,is_active)
        SELECT 'bench'||i,'bench'||i||'@example.com','bench'||i||'@example.com','disabled',
        (SELECT id FROM roles WHERE name='user'),CASE WHEN i%2=1 THEN CAST(:org AS integer) ELSE CAST(:other AS integer) END,true FROM generate_series(1,993) i""",
        """INSERT INTO organization_memberships(organization_id,user_id,role_id,is_active,member_type)
        SELECT default_organization_id,id,role_id,true,'internal' FROM users WHERE username LIKE 'bench%'""",
        """INSERT INTO organization_placements(organization_id,membership_id,unit_id,position_id,manager_membership_id)
        SELECT m.organization_id,m.id,p.unit_id,p.position_id,p.manager_membership_id
        FROM organization_memberships m JOIN users u ON u.id=m.user_id
        JOIN organization_placements p ON p.membership_id=:mid AND p.organization_id=m.organization_id
        WHERE u.username LIKE 'bench%'""",
        """INSERT INTO office_requests(organization_id,number,applicant_id,kind,version,status,submitted_at,completed_at)
        SELECT m.organization_id,'BENCH-'||i,m.id,'leave',2,CASE WHEN i<=10000 THEN 'processing' ELSE 'approved' END,
        now()-(i+CAST(:seed AS integer))*interval '1 second',CASE WHEN i>10000 THEN now() END
        FROM generate_series(1,100000) i JOIN organization_memberships m ON m.user_id=:user
        AND m.organization_id=CASE WHEN i<=50000 THEN CAST(:org AS integer) ELSE CAST(:other AS integer) END""",
        """INSERT INTO office_leave_details(organization_id,request_id,leave_type,start_date,end_date,reason)
        SELECT organization_id,id,'annual',current_date,current_date,'benchmark' FROM office_requests""",
        """INSERT INTO office_approval_steps(organization_id,request_id,step_order,reviewer_id,status,activated_at)
        SELECT organization_id,id,1,:reviewer,'active',submitted_at FROM office_requests WHERE status='processing'""",
        "ANALYZE office_requests",
        "ANALYZE office_approval_steps",
    ]:
        await c.execute(text(sql), bind)
    counts = tuple(
        (
            await c.execute(
                text("""SELECT
        (SELECT count(*) FROM organization_memberships WHERE organization_id IN (:org,:other)),
        (SELECT count(*) FROM office_requests),(SELECT count(*) FROM office_approval_steps WHERE status='active')"""),
                bind,
            )
        ).one()
    )
    if counts != (1000, 100000, 10000):
        raise ValueError(f"样本错误 {counts}")
    return counts


async def seed_template_backlog(team):
    from sqlalchemy import text
    from app.services.office_flow import chosen

    # 所有合成员工沿用样本员工的岗位和主管，按编号轮流分摊积压单据。
    async with team.db() as session:
        route = await chosen(session, team.org, "leave", team.ids[0])
        node = route["nodes"][0]
        if len(route["nodes"]) != 1 or node["actors"] != [team.ids[1]]:
            raise ValueError("模板积压样本需要单一直属主管")
        await session.execute(
            text("""
            WITH staff AS (
                SELECT array_agg(p.membership_id ORDER BY p.membership_id) AS ids
                FROM organization_placements p
                JOIN organization_memberships m ON m.id=p.membership_id AND m.organization_id=p.organization_id
                JOIN users u ON u.id=m.user_id
                WHERE p.organization_id=:org AND p.manager_membership_id=:member AND u.username LIKE 'bench%'
            )
            UPDATE office_requests r
            SET applicant_id=staff.ids[1 + (r.id-1) % cardinality(staff.ids)]
            FROM staff WHERE r.organization_id=:org AND r.status='processing'
        """),
            dict(org=team.org, member=team.ids[1]),
        )
        # 复用真实模板解析出的节点与人员，保留已有审批步骤，避免待办重复计数。
        await session.execute(
            text("""
            WITH seeded AS (
                INSERT INTO flow_runs (organization_id,kind,resource_id,resource_version,
                    applicant_id,template_id,revision,nodes,cursor,cycle,version,status,created_at)
                SELECT organization_id,kind,id,1,applicant_id,:template_id,:revision,
                    CAST(:nodes AS json),0,1,1,'active',submitted_at
                FROM office_requests WHERE organization_id=:org AND status='processing'
                RETURNING id,organization_id,created_at
            )
            INSERT INTO flow_tasks (organization_id,run_id,position,cycle,member_id,action,
                name,state,comment,created_at,due_at)
            SELECT organization_id,id,0,1,:member,'approve',:name,'pending','',created_at,
                created_at + interval '1 hour' * CAST(:hours AS integer) FROM seeded
        """),
            dict(
                org=team.org,
                template_id=route["template_id"],
                revision=route["revision"],
                nodes=json.dumps(route["nodes"]),
                member=team.ids[1],
                name=node["name"],
                hours=node["hours"],
            ),
        )
        await session.execute(text("ANALYZE flow_runs"))
        await session.execute(text("ANALYZE flow_tasks"))
        applicants = await session.scalar(
            text("""
            SELECT count(DISTINCT applicant_id) FROM flow_runs WHERE status='active'
        """)
        )
        if applicants < 2:
            raise ValueError("模板积压样本未覆盖多个申请人")
        await session.commit()
        return applicants


async def measure(args, db, probe, t, client, sizes):
    from sqlalchemy import event, text
    from office_support import FORM
    from app.routers.auth import issue_token_pair

    first = len(t.headers)
    async with t.db() as session:
        employee_ids = list(
            await session.scalars(
                text("""SELECT id FROM users WHERE username LIKE 'bench%'
            AND default_organization_id=:org ORDER BY id LIMIT :workers"""),
                dict(org=t.org, workers=max(args.concurrencies)),
            )
        )
        if len(employee_ids) != max(args.concurrencies):
            raise ValueError("并发超过可用账号")
        for uid in employee_ids:
            token = await issue_token_pair(session, uid, t.org)
            t.headers.append({"Authorization": "Bearer " + token.access_token})
    report = dict(
        machine=platform.platform(),
        cpu=platform.processor(),
        cores=os.cpu_count(),
        python=platform.python_version(),
        pool_size=db.pool.size(),
        seed=args.seed,
        members_requests_pending=sizes,
        projects={},
        runs=[],
        duration=args.duration_seconds,
        warmup=args.warmup_seconds,
    )

    def save():
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
        print("完成", len(report["runs"]), flush=True)

    # 每次请求独享可变计数器，避免并发协程之间的 SQL 计数串扰。
    counter = ContextVar("queries", default=None)
    by_pid = {}

    @event.listens_for(db.sync_engine, "checkout")
    def checkout(*_):
        count = counter.get()
        if count is not None and len(count) > 1 and count[2] is None:
            count[2] = time.perf_counter()

    @event.listens_for(db.sync_engine, "after_cursor_execute")
    def sql_elapsed(conn, *_):
        count = counter.get()
        if count is not None and len(count) > 1:
            count[4] += time.perf_counter() - count[3]

    @event.listens_for(db.sync_engine, "before_cursor_execute")
    def sql_count(conn, *_):
        count = counter.get()
        if count is not None:
            count[0] += 1
            if len(count) > 1:
                count[3] = time.perf_counter()
                by_pid[conn.connection.driver_connection.get_server_pid()] = count[1]

    async def project(path, body=None):
        r = await client.request(
            "GET" if body is None else "POST",
            "/api/projects" + path,
            headers=t.headers[4],
            json=body,
        )
        r.raise_for_status()
        return r.json()

    for i in range(1, args.projects + 1):
        await project("", dict(name=f"benchmark-{i}"))
        if i not in (10, args.projects):
            continue
        result = {}
        for mode in ("legacy", "batch"):
            count = [0]
            token = counter.set(count)
            then = time.perf_counter()
            items = (await project("" if mode == "legacy" else "?include_progress=true"))["items"]
            assert len(items) == i
            if mode == "legacy":
                old = [await project(f"/{p['id']}/progress") for p in items]
            else:
                assert all(
                    all(x[k] == v for k, v in p["progress"].items())
                    for x, p in zip(old, items, strict=True)
                )
            result[mode] = dict(sql=count[0], ms=round((time.perf_counter() - then) * 1000, 2))
            counter.reset(token)
        report["projects"][i] = result
    if args.template:
        await t.api(
            4,
            "/settings/flows/publish",
            dict(
                kind="leave",
                nodes=[dict(key="manager", name="部门主管", source="manager")],
                expected_revision=0,
            ),
        )
    report["template"] = args.template
    report["template_backlog"] = args.template_backlog
    if args.template_backlog:
        report["backlog_applicants"] = await seed_template_backlog(t)
        inbox = await t.api(1, "/inbox")
        if inbox["total"] != sizes[2] or not all(
            item["title"] == "部门主管" for item in inbox["items"]
        ):
            raise RuntimeError("模板待办数量或来源不符")
    save()
    for n in args.concurrencies:
        for length, warm in [(args.warmup_seconds, True), (args.duration_seconds, False)]:
            if not length:
                continue
            stats = {name: [] for name in ("inbox", "draft", "submit", "approve")}
            if args.template:
                stats.update(preview=[], detail=[])
            waits = dict.fromkeys(stats, 0)
            deadline = time.monotonic() + length
            locks = []
            delays = []
            timings = {name: [] for name in stats}
            wall_start = time.monotonic()
            cpu_start = time.process_time()

            async def observe_loop():
                # 在相同事件循环上观察定时器唤醒推迟量，避免把调度等待误判为数据库锁。
                while time.monotonic() < deadline:
                    target = time.monotonic() + 0.05
                    await asyncio.sleep(0.05)
                    delays.append(max(0, time.monotonic() - target))

            async def watch():
                async with probe.connect() as conn:
                    while time.monotonic() < deadline:
                        pids = list(
                            await conn.scalars(
                                text(
                                    "SELECT pid FROM pg_stat_activity WHERE datname=current_database() AND wait_event_type='Lock'"
                                )
                            )
                        )
                        locks.append(len(pids))
                        for pid in pids:
                            if by_pid.get(pid) in waits:
                                waits[by_pid[pid]] += 1
                        await conn.commit()
                        await asyncio.sleep(0.25)

            async def request(name, *a, **kw):
                count = [0, name, None, 0.0, 0.0]
                token = counter.set(count)
                then = time.perf_counter()
                try:
                    r = await t.api(*a, expect=None, **kw)
                finally:
                    counter.reset(token)
                elapsed = time.perf_counter() - then
                stats[name].append((elapsed, r.is_success, count[0], r.status_code))
                if count[2] is not None:
                    timings[name].append((elapsed, count[2] - then, count[4]))
                return r.json() if r.is_success else None

            async def worker(actor):
                while time.monotonic() < deadline:
                    await request("inbox", 1, "/inbox")
                    d = await request("draft", actor, "/requests", FORM)
                    if not d:
                        continue
                    data = dict(version=1)
                    if args.template:
                        route = await request("preview", actor, f"/requests/{d['id']}/route")
                        if not route:
                            continue
                        data["route_token"] = route["route_token"]
                    row = await request("submit", actor, f"/requests/{d['id']}/submit", data)
                    if args.template and row:
                        row = await request("detail", 1, f"/requests/{d['id']}")
                    if row:
                        await request(
                            "approve",
                            1,
                            f"/requests/{row['id']}/decisions",
                            dict(
                                version=row["version"],
                                step_id=row["current_step_id"],
                                node_task_id=row["node_task_id"],
                                action="approve",
                            ),
                        )

            await asyncio.gather(watch(), observe_loop(), *(worker(first + i) for i in range(n)))
            if not warm:
                metrics = {}
                for name, rows in stats.items():
                    if not rows:
                        raise RuntimeError(f"{name} 无样本")
                    ms, ok, sql, codes = zip(*rows)
                    metrics[name] = dict(
                        **summarize(ms, ok),
                        **request_timings(timings[name]),
                        timing_samples=len(timings[name]),
                        mean_sql=round(sum(sql) / len(sql), 2),
                        observed_lock_waits=waits[name],
                        statuses={code: codes.count(code) for code in set(codes)},
                    )
                report["runs"].append(
                    dict(
                        workers=n,
                        wall_seconds=round(time.monotonic() - wall_start, 2),
                        app_cpu_seconds=round(time.process_time() - cpu_start, 2),
                        loop_lag_p95_ms=round(percentile(delays, 0.95) * 1000, 2),
                        loop_samples=len(delays),
                        metrics=metrics,
                        lock_samples=len(locks),
                        samples_waiting=sum(v > 0 for v in locks),
                        max_waiting=max(locks, default=0),
                    )
                )
                save()
    async with probe.connect() as conn:
        report["unfinished_new_requests"] = await conn.scalar(
            text("SELECT count(*) FROM office_requests WHERE id>100000 AND status!='approved'")
        )
        report["active_tasks"] = await conn.scalar(
            text("SELECT count(*) FROM flow_tasks WHERE state IN ('pending','claimed')")
        )
        if args.template_backlog:
            # 存量必须原样保留，同时单独排除新单残留，不能只比较总数。
            report["new_active_tasks"] = await conn.scalar(
                text("""
                SELECT count(*) FROM flow_tasks t JOIN flow_runs r ON r.id=t.run_id
                WHERE r.resource_id>100000 AND t.state IN ('pending','claimed')
            """)
            )
            report["remaining_inbox"] = (await t.api(1, "/inbox"))["total"]
        save()
        if (
            report["unfinished_new_requests"]
            or report.get("new_active_tasks", 0)
            or (
                report["active_tasks"] != (sizes[2] if args.template_backlog else 0)
                or report.get("remaining_inbox", sizes[2]) != sizes[2]
            )
        ):
            raise RuntimeError("新增申请未全部办结或存量待办发生变化")
    return report


def main() -> None:
    import asyncio

    try:
        asyncio.run(run(parse_args()))
    except (ValueError, RuntimeError) as exc:
        raise SystemExit(str(exc)) from None


if __name__ == "__main__":
    main()

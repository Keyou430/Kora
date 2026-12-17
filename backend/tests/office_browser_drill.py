"""本地 Chrome 联调。浏览器请求由进程内 FastAPI 接收，不启动监听端口。"""

import asyncio
import os
import mimetypes
import json
import subprocess
from time import perf_counter
from office_baseline import snapshot
from pathlib import Path
from urllib.parse import urlsplit
import httpx
from playwright.async_api import async_playwright
from app.main import app
from app.database import SessionLocal, engine
from app.config import get_settings
from office_support import build_team

shots = Path(os.environ["KORA_DRILL_OUTPUT"])
dist = Path(__file__).resolve().parents[2] / "web-platform" / "dist"
width = int(os.environ["TEST_WIDTH"])
base = "https://hengxu.test"


async def run():
    if (
        engine.url.host not in ("127.0.0.1", "localhost")
        or not (engine.url.database or "").startswith("pilot_drill")
        or get_settings().single_user_mode
        or get_settings().office_channels
        or get_settings().hermes_use_http
    ):
        raise RuntimeError("仅允许使用本地 pilot_drill 开头的空库，多人模式且禁用外部服务")
    from sqlalchemy import select
    from app.models import User

    async with SessionLocal() as db:
        if await db.scalar(select(User.id).limit(1)) is not None:
            raise RuntimeError("必须使用全新测试库")
    shots.mkdir(parents=True, exist_ok=True)
    errors = []
    async with (
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=base) as client,
        async_playwright() as pw,
    ):
        team = await build_team(SessionLocal, client)

        samples = []

        async def serve(route):
            req = route.request
            url = urlsplit(req.url)
            if url.netloc != "hengxu.test":
                errors.append("外部连接 " + url.netloc)
                return await route.abort()
            if url.path.startswith("/api/"):
                started = perf_counter()
                res = await client.request(
                    req.method,
                    req.url,
                    headers={
                        k: v
                        for k, v in req.headers.items()
                        if k in ("content-type", "authorization", "idempotency-key")
                    },
                    content=req.post_data_buffer,
                )
                samples.append(
                    [
                        req.method,
                        url.path,
                        res.status_code,
                        round((perf_counter() - started) * 1000, 1),
                    ]
                )
                if res.status_code >= 400:
                    print(req.method, url.path, res.status_code, flush=True)
                return await route.fulfill(
                    status=res.status_code,
                    body=res.content,
                    headers={
                        k: v
                        for k, v in res.headers.items()
                        if k in ("content-type", "x-office-conflict")
                    },
                )
            asset = current / url.path.lstrip("/")
            if not asset.is_file() or not asset.resolve().is_relative_to(current):
                asset = current / "index.html"
            await route.fulfill(
                path=asset,
                content_type={
                    ".js": "application/javascript",
                    ".css": "text/css",
                    ".html": "text/html; charset=utf-8",
                }.get(asset.suffix, mimetypes.guess_type(asset)[0]),
            )

        browser = await pw.chromium.launch(executable_path=os.environ["CHROME_PATH"], headless=True)
        current = dist

        async def enter(name):
            p = await browser.new_page(
                viewport=dict(width=width, height=900), locale="zh-CN", timezone_id="Asia/Shanghai"
            )
            p.set_default_timeout(6000)
            p.on("pageerror", lambda e: errors.append(str(e)[:120]))
            await p.route("**/*", serve)
            await p.goto(base + "/portal")
            await p.locator(".hx input[name=name]").fill(name)
            await p.locator(".hx input[name=pass]").fill(team.password)
            await p.locator(".hx-login button").click()
            await p.locator(".hx-hero").wait_for()
            return p

        async def snap(p, label):
            await p.wait_for_load_state("networkidle")
            print(label, (await p.locator(".hx").inner_text())[:160].replace("\n", " "), flush=True)
            assert await p.evaluate("document.documentElement.scrollWidth <= innerWidth")
            await p.screenshot(path=shots / f"联调-{width}-{label}.png", full_page=True)

        from app.models import OrganizationMembership

        async def go(p, route):
            await p.goto(base + route)
            await p.wait_for_load_state("networkidle")

        async def press(p, name):
            await p.locator(".hx").get_by_role("button", name=name, exact=True).click()

        async def msg(p, t):
            await p.get_by_text(t, exact=True).first.wait_for()

        async def fill(p, reason):
            await go(p, "/office?new=leave")
            await p.get_by_label("开始日期").fill("2026-12-15")
            await p.get_by_label("结束日期").fill("2026-12-15")
            await p.get_by_label("申请事由").fill(reason)

        async def log(p, title):
            await p.wait_for_load_state("networkidle")
            print(
                title,
                (await p.locator(".hx").inner_text()).replace("\n", " ")[:220],
                "overflow=",
                await p.evaluate("document.documentElement.scrollWidth-innerWidth"),
            )

        try:
            get_settings().office_approval_levels = {team.org: 2}
            from app.models import Reminder, WorkItem
            from datetime import datetime, UTC

            async with SessionLocal() as db:
                db.add(
                    WorkItem(
                        organization_id=team.org,
                        title="周报核对",
                        assignee_membership_id=team.ids[1],
                        created_by_membership_id=team.ids[1],
                    )
                )
                db.add(
                    Reminder(
                        organization_id=team.org,
                        user_id=team.users[1],
                        title="例会提醒",
                        due_date=datetime.now(UTC),
                    )
                )
                await db.commit()
            p = await enter("employee")
            m = await enter("manager")
            admin = await enter("operator")
            await go(admin, "/services?tab=asset")
            await admin.get_by_label("资产名称").fill("会议投影仪")
            await press(admin, "登记资产")
            await admin.get_by_text("会议投影仪", exact=False).first.wait_for()
            await go(admin, "/services?tab=expense")
            await admin.get_by_label("预算科目").fill("技术交流")
            await admin.get_by_label("预算总额").fill("5000")
            await press(admin, "设置预算")
            await admin.get_by_text("技术交流", exact=False).first.wait_for()
            await snap(admin, "费用预算")
            await go(p, "/services")
            await press(p, "上班打卡")
            await msg(p, "上班打卡成功")
            for route in ("office", "calendar", "library", "assistant", "projects"):
                await go(p, "/" + route)
                await snap(p, route)
                assert not await p.locator('[role="alert"]').count(), await p.locator(
                    '[role="alert"]'
                ).all_inner_texts()
            await p.get_by_label("项目名称").fill("年度内部协作")
            await press(p, "创建项目")
            await p.get_by_role("combobox", name="项目", exact=True).select_option(
                label="年度内部协作"
            )
            await p.get_by_label("任务名称").fill("确认交接清单")
            await press(p, "创建并指派")
            await press(p, "完成 确认交接清单")
            await p.get_by_text("1/1 已完成", exact=False).wait_for()
            await snap(p, "项目协作")
            await go(p, "/calendar")
            await p.get_by_label("提醒事项").fill("月度培训")
            await p.get_by_label("提醒时间").fill("2027-01-05T12:30")
            await press(p, "创建提醒")
            await msg(p, "月度培训")
            await go(p, "/assistant")
            await p.get_by_label("请假事由").fill("家庭事务")
            await press(p, "保存事由草稿")
            await p.get_by_text("手工填写申请").click()
            await p.get_by_label("申请事由").wait_for()
            assert await p.get_by_label("申请事由").input_value() == "家庭事务"
            get_settings().office_approval_levels = {team.org: 1}
            for kind, inputs in [
                ("expense", {"报销金额（元）": "361.57", "费用用途": "外出活动"}),
                ("asset", {}),
                ("repair", {"故障描述": "会议室空调故障"}),
                ("seal", {"文件名称": "合作协议", "用印用途": "归档"}),
                ("general", {"申请类别": "会议"}),
                ("certificate", {"证明名称": "在职证明"}),
                ("attendance", {"补签日期": "2026-10-15", "打卡时间": "08:20"}),
            ]:
                await go(p, "/office?new=" + kind)
                if kind in ("asset", "expense"):
                    await p.locator("form.hx-form select").select_option(index=1)
                for label, value in inputs.items():
                    await p.get_by_label(label, exact=True).fill(value)
                await p.get_by_label("申请事由").fill("内部业务核验" + kind)
                await press(p, "提交申请")
                await msg(p, "审批中")
                await go(m, p.url[len(base) :])
                await press(m, "通过")
                await msg(m, "已通过")
                print("approved", kind)
            await go(p, "/services?tab=asset")
            await press(p, "归还资产")
            await msg(p, "资产已归还")
            await go(admin, "/services?tab=repair")
            await admin.locator("select[name=member]").select_option(str(team.ids[1]))
            await press(admin, "派工")
            await admin.locator("select[name=member]").wait_for(state="detached")
            await go(m, "/services?tab=repair")
            await m.locator("input[name=resolution],textarea[name=resolution]").fill("已更换配件")
            await press(m, "完成维修")
            await m.locator("button", has_text="完成维修").wait_for(state="detached")
            await go(p, "/services?tab=repair")
            await press(p, "提交评价")
            await p.get_by_text("已评价", exact=False).first.wait_for()
            await snap(p, "工单评价")
            await go(admin, "/insights")
            await snap(admin, "数据概览")
            await go(admin, "/organization")
            await admin.get_by_label("部门名称").fill("平台研发")
            await admin.get_by_label("部门编码").fill("platform-rd")
            await press(admin, "新建部门")
            await admin.get_by_role("combobox", name="所属部门", exact=True).select_option(
                label="平台研发"
            )
            await admin.get_by_label("职位名称").fill("平台工程师")
            await press(admin, "新建职位")
            await admin.get_by_text("平台工程师", exact=True).first.wait_for()
            await snap(admin, "组织管理")
            await admin.get_by_role("combobox", name="审批层级").select_option("2")
            await press(admin, "保存审批配置")
            await msg(admin, "已保存")
            await go(admin, "/projects")
            await admin.get_by_label("项目名称").fill("跨部门协同")
            await press(admin, "创建项目")
            await admin.get_by_role("combobox", name="项目", exact=True).select_option(
                label="跨部门协同"
            )
            await admin.get_by_role("combobox", name="负责人").select_option(str(team.ids[0]))
            await admin.get_by_label("任务名称").fill("核对交接单")
            await press(admin, "创建并指派")
            await admin.get_by_text("核对交接单", exact=True).wait_for()
            await go(p, "/projects")
            await p.get_by_text("跨部门协同", exact=True).first.wait_for()
            await press(p, "完成 核对交接单")
            await p.get_by_text("1/1 已完成", exact=False).first.wait_for()
            await go(m, "/inbox")
            await log(m, "初始提醒和任务")
            for label in ("周报核对", "例会提醒"):
                row = m.locator(".hx-row", has_text=label)
                await row.get_by_role("button", name="完成").click()
                await row.wait_for(state="detached")
                await m.wait_for_load_state("networkidle")
                await log(m, "完成" + label)
            await go(m, "/portal")
            await fill(p, "审批排查")
            await press(p, "保存草稿")
            await p.wait_for_url("**/office?requestId=*")
            await p.get_by_label("申请事由").wait_for()
            assert await p.get_by_label("申请事由").input_value() == "审批排查"
            await press(p, "提交申请")
            await msg(p, "审批中")
            target = p.url[len(base) :]
            await m.bring_to_front()
            await m.evaluate("window.dispatchEvent(new Event('focus'))")
            await m.locator('a[href^="/office?requestId="]').first.wait_for()
            await log(m, "已登录主管首页重新聚焦后")
            await go(m, "/portal")
            await log(m, "主管刷新后")
            await snap(m, "主管首页")
            await go(m, "/messages")
            await m.get_by_role("button", name="标为已读", exact=True).first.click()
            await m.get_by_text("已读", exact=True).first.wait_for()
            await go(m, "/inbox")
            await log(m, "标已读后")
            await m.locator('.hx a[href^="/office?requestId="]').first.click()
            await m.locator(".hx").get_by_label("审批意见").wait_for()
            assert (
                await m.locator(".hx").get_by_role("button", name="驳回", exact=True).is_disabled()
            )
            await m.get_by_label("审批意见").fill("请补充材料")
            await press(m, "驳回")
            await msg(m, "已驳回")
            await p.bring_to_front()
            await p.evaluate("window.dispatchEvent(new Event('focus'))")
            await msg(p, "已驳回")
            await log(p, "驳回后员工页面重新聚焦")
            await go(p, target)
            await press(p, "修改后重提")
            await p.get_by_label("申请事由").fill("修改补充后的申请")
            await press(p, "提交申请")
            await p.wait_for_url(lambda url: url != base + target)
            await msg(p, "审批中")
            new = p.url[len(base) :]
            await log(p, "成功重提")
            async with SessionLocal() as db:
                (await db.get(OrganizationMembership, team.ids[2])).is_active = False
                await db.commit()
            await go(m, new)
            await press(m, "通过")
            await m.get_by_text("manager · 已通过", exact=False).wait_for()
            await log(m, "二级停用")
            await go(admin, "/organization")
            await log(admin, "管理员页面")
            await admin.get_by_label("新负责人").select_option(str(team.ids[3]))
            await admin.get_by_label("改派原因").fill("审批人调岗")
            await press(admin, "确认改派")
            await msg(admin, "暂无异常审批")
            sub = await enter("substitute")
            await go(sub, new)
            await press(sub, "通过")
            await msg(sub, "已通过")
            await go(p, new)
            await snap(p, "两级结果")
            await go(p, "/organization")
            await log(p, "员工组织页")
            print(
                "delete visible/enabled",
                await p.locator('button[aria-label^="删除"]:enabled:visible').count(),
            )
            assert await p.locator('.hx button[aria-label^="删除"]:visible:enabled').count() == 0
            await p.get_by_label("公司", exact=True).select_option(str(team.other))
            await p.wait_for_url(base + "/portal")
            await p.locator(".hx select option:checked", has_text="south").wait_for(
                state="attached"
            )
            await go(p, new)
            await log(p, "切公司后查看原单")
            assert "修改补充后的申请" not in await p.locator("body").inner_text()
            await go(p, "/portal")
            await p.locator(".hx-hero a").click()
            await p.get_by_label("开始日期").fill("2026-12-15")
            await p.get_by_label("结束日期").fill("2026-12-15")
            await p.get_by_label("申请事由").fill("主管缺失")
            await press(p, "提交申请")
            await p.locator(".hx [role=alert]").wait_for()
            await log(p, "提交失败后")
            print(
                "blocked save=",
                await p.get_by_role("button", name="保存草稿").is_disabled(),
                "blocked retry=",
                await p.get_by_role("button", name="提交申请").is_disabled(),
            )
            assert await p.get_by_role("button", name="保存草稿").is_enabled()
            assert await p.get_by_role("button", name="提交申请").is_enabled()
            await press(p, "保存草稿")
            await p.wait_for_url("**/office?requestId=*")
            await p.locator(".hx").get_by_label("申请事由").wait_for()
            assert await p.get_by_label("申请事由").input_value() == "主管缺失"
            print("草稿恢复成功", await p.get_by_role("button", name="保存草稿").is_enabled())
            assert not errors, errors
            stats = await snapshot(SessionLocal)
            assert stats["counts"] == {"approved": 8, "rejected": 1, "draft": 1}
            assert stats["budget"] == [500000, 0, 36157] and len(stats["kinds"]) == 8
            stats.update(
                width=width,
                requests_ms=samples,
                commit=subprocess.check_output(
                    ["git", "rev-parse", "--short", "HEAD"], cwd=dist.parents[1]
                )
                .decode()
                .strip(),
            )
            (shots / "baseline.json").write_text(
                json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf8"
            )
            # 先固定旧业务基线，再用同一批账号验证模板更新不会改写在途流程。
            await go(admin, "/organization")
            editor = admin.get_by_role("region", name="流程模板管理")
            await editor.get_by_label("节点 1 名称").fill("部门联合审核")
            await editor.get_by_label("节点 1 办理人来源").select_option("members")
            for name in ("manager", "substitute"):
                await editor.get_by_role("checkbox", name=name).check()
            await editor.get_by_label("试算申请人").select_option(str(team.ids[0]))
            await editor.get_by_role("button", name="试算路径").click()
            await editor.get_by_text("试算完成", exact=False).wait_for()
            await snap(admin, "流程试算")
            await editor.get_by_role("button", name="发布模板").click()
            await msg(admin, "已发布版本 1")
            employee = await enter("employee")
            employee.on("dialog", lambda dialog: dialog.accept())
            await fill(employee, "多人办理演练")
            await press(employee, "提交申请")
            await msg(employee, "审批中")
            old = employee.url[len(base) :]
            await editor.get_by_label("节点 1 名称").fill("新版本部门审核")
            await editor.get_by_role("button", name="发布模板").click()
            await msg(admin, "已发布版本 2")
            await go(m, old)
            await m.get_by_text("流程进度 · 版本 1").wait_for()
            assert "新版本部门审核" not in await m.locator("body").inner_text()
            await press(m, "通过")
            await m.get_by_text("本人 · 已完成", exact=False).wait_for()
            await go(sub, old)
            await snap(sub, "联合审核")
            await press(sub, "通过")
            await msg(sub, "已通过")
            await go(employee, old)
            await msg(employee, "已通过")
            await snap(employee, "会签结果")

            # 项目负责人只在验收通过后看到进度增加。参与者从统一待办打开交接。
            def assignment(key, name, actor, action):
                return dict(
                    key=key, name=name, action=action, source="members", members=[team.ids[actor]]
                )

            await team.api(
                4,
                "/settings/flows/publish",
                dict(
                    kind="project",
                    expected_revision=0,
                    nodes=[
                        assignment("deliver", "交付验收资料", 0, "handover"),
                        assignment("receive", "接收验收资料", 1, "confirm"),
                        assignment("accept", "项目负责人验收", 4, "accept"),
                    ],
                ),
            )
            await go(admin, "/projects")
            await admin.get_by_role("combobox", name="项目", exact=True).select_option(
                label="跨部门协同"
            )
            assert not await admin.get_by_role("combobox", name="负责人").count()
            await admin.get_by_label("任务名称").fill("联合验收资料")
            await press(admin, "发起项目交接")
            await admin.get_by_text("联合验收资料", exact=False).first.wait_for()
            for tab, stage, action in (
                (employee, "交付验收资料", "交付任务"),
                (m, "接收验收资料", "确认交接"),
                (admin, "项目负责人验收", "通过验收"),
            ):
                await go(tab, "/inbox")
                await tab.get_by_role("link", name=stage, exact=True).click()
                await tab.get_by_role("button", name=action, exact=True).wait_for()
                if tab == m:
                    await snap(tab, "项目交接")
                await press(tab, action)
                await tab.get_by_role("button", name=action, exact=True).wait_for(state="detached")
            await admin.get_by_text("2/2 已完成", exact=False).first.wait_for()

            # 用进程内模拟执行器产生真实版本记录，报告不写入外部存储。
            from pytest import MonkeyPatch
            from test_pipeline_flow_review import _generated_decision

            await team.api(
                4,
                "/settings/flows/publish",
                dict(
                    kind="report",
                    expected_revision=0,
                    nodes=[
                        assignment("review", "业务复核", 3, "approve"),
                        assignment("final", "报告终审", 4, "approve"),
                    ],
                ),
            )
            with MonkeyPatch.context() as patch:
                decision = await _generated_decision(team, client, patch)
            for tab, stage in ((sub, "业务复核"), (admin, "报告终审")):
                await go(tab, "/inbox")
                await tab.get_by_role("link", name=stage, exact=True).click()
                dialog = tab.get_by_role("main", name="报告复核")
                approve = dialog.get_by_role("button", name="通过", exact=True)
                await approve.wait_for()
                await dialog.get_by_text("Reviewable content.", exact=False).wait_for()
                assert tab.url.endswith(f"/pipeline?review={decision.id}")
                assert await tab.evaluate("document.documentElement.scrollWidth <= innerWidth")
                await dialog.get_by_role("link", name="返回待办").wait_for()
                assert await dialog.evaluate("el => !!el.closest('.hx-workspace')")
                # 固定抽屉即便能点击也可能遮住底层操作，报告详情应随正文自然滚动。
                assert await dialog.evaluate("el => getComputedStyle(el).position !== 'fixed'")
                if tab == admin:
                    await tab.screenshot(path=shots / f"联调-{width}-报告终审.png", full_page=True)
                await approve.click()
                await approve.wait_for(state="detached")
                await tab.wait_for_load_state("networkidle")
            reports = await client.get("/api/dashboard/decisions", headers=team.headers[1])
            assert reports.json()["items"][0]["status"] == "approved"
            assert not errors, errors
            print("PASS flow")
        finally:
            for ctx in browser.contexts:
                for tab in ctx.pages:
                    print(
                        tab.url, (await tab.locator("body").inner_text())[-215:].replace("\n", " ")
                    )
            await browser.close()
            await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())

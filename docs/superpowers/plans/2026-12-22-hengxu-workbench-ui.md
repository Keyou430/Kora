# 衡序工作台界面升级执行方案

> **执行结果**　按用户最新指示连续完成 M1–M4。基线为 `f1f5fb0` 及当时工作区已有变更，开发分支为 `ui/hengxu-workbench-m1-m4`。未提交或推送。
>
> **浏览器验收**　Playwright 驱动本机 Chrome，通过请求拦截加载正式构建和合成接口响应。已检查 1440、1280、390、360px 及布局临界宽度。四个目标宽度下首页无横向溢出，支持一次点击发起申请。已验证日期错误、审批重试、退回、驳回、焦点恢复、单据筛选和查看已办。
>
> **回归**　ESLint、生产构建和差异空白检查通过。Node 8 项、Vitest 278 项、Playwright 17 项共 303 项通过。离线报告位于项目外层目录的《衡序工作台-M1-M4-界面验收.html》，含 36 张截图。物理手机、真实后端与跨账号权限联调未覆盖。

**目标**　员工从首页找到事项并发起申请，主管就地核对和审批，财务能快速比较单据。优先减少找入口、重复跳页和返回后重新定位的成本。

**架构**　沿用 `OfficeShell`、现有路由、办公服务和原生对话框。先以首页定下视觉层级，再验证办理流程，把已复用的模式收进共享组件。保留现有鉴权、业务规则和数据结构。

**技术栈**　React 19、TypeScript、Vite、原生 CSS、Vitest、Testing Library、Playwright。下文路径及命令均相对 `web-platform/`，文档链接除外。

**依据**　[DESIGN.md](../../../DESIGN.md) · [设计资源库](../../design-resources.md) · [前端依赖和脚本](../../../web-platform/package.json)

## 里程碑计划

| 阶段 | 交付物 | 通过条件 |
| --- | --- | --- |
| M1 首页与导航 | 首页、导航、视觉基准及同数据前后对照 | 有待办时首屏看到第一项和操作，发起申请一次点击打开选择器 |
| M2 核心办理 | 待办、审批、申请、业务单据四条路径 | 关闭详情能继续原任务，失败可恢复，权限边界不变 |
| M3 共享组件 | 表单、状态、弹层、分页、统计统一 | 相同操作行为一致，键盘可达，图表与原始数据一致 |
| M4 双端验收 | 浏览器检查、缺陷修复与复测记录 | 四个目标宽度通过，关键路径无阻断，未覆盖设备明确记录 |

## 设计方向与边界

**首屏围绕“我现在要处理什么”组织。** 保留现有「待我处理 / 我发起的 / 已办理」。桌面左侧导航、中间事项、右侧常用服务与公告。手机按事项、服务、公告排列，保留底部导航。主管进入审批核对原单，员工发起新申请，两条路径不互相挤占。

| 真实参考 | 衡序采用的做法 | 业务边界 |
| --- | --- | --- |
| [Linear Inbox](https://linear.app/docs/inbox) | 优先展示需要行动的内容，弱化公告和日期 | 已读不等于已办，不隐藏仍需处理的任务 |
| [GitHub Projects](https://docs.github.com/en/issues/planning-and-tracking-with-projects/customizing-views-in-your-project/customizing-the-table-layout) | 对齐业务字段，按视口控制可见信息 | 不提供拖拽改审批状态，不对单页数据冒充全量排序 |
| [Notion 侧栏预览](https://www.notion.com/help/views-filters-and-sorts) | 详情贴近来源列表，关闭后回到原位置 | 审批期间保持模态，防止误操作背景单据 |

**接口限制**　[InboxRow 和 CenterRow](../../../web-platform/src/api/services/officeService.ts) 没有提供完整的节点、办理人、截止时间和金额。列表使用已有标题、类型、时间和可执行操作，禁止把 `at` 标成截止时间。流程依据在授权详情内展示。若要把这些信息前移，另评估接口、权限和性能，不逐行请求详情。

## 全局约束

- 以当前工作区为基线，记录 `git status --short` 和 `git rev-parse --short HEAD`。已有其他未提交改动，尤其是组织与用户页面，禁止整仓暂存、覆盖或重置。
- 复用 `.hx` 变量。背景 `#F6F8FB`、正文 `#182339`、辅助文字 `#5B687F`、主色 `#2458DA`，成功与危险配文字。正文 14px/1.55，事项 15px/600，区块标题 17px，页标题桌面 25px、手机 21px。
- 同组间距 8px，内边距 16–20px，区块间距 24px，常规控件圆角 8px。用对齐、留白和细线组织列表。禁用无意义蓝紫渐变、嵌套卡片和装饰动画。必要过渡 120–180ms，支持减弱动态效果。
- 开发前已获本轮授权，使用锁文件恢复了 `node_modules`。安装依赖、使用付费资源或新增权限前先征得同意。获准后按锁文件执行 `npm ci`，不新增 UI 库。禁止擅自启动前端服务或操作生产单据。
- M1–M3 每次交付使用同一个已获准的隔离环境，核对构建版本，手动走通本阶段的浏览器路径。M4 将稳定的检查写成自动化用例。缺少环境时只交付已验证部分，视觉验收保持待办。

## 五项重点复核

1. 切换公司时旧请求迟到，旧组织的待办和管理入口不能出现。归 M1。
2. 长标题、三位数计数、窄屏和字体放大同时出现，操作仍完整可见。归 M1 和 M4。
3. 筛选并翻页后审批，原行可能已消失。焦点必须有合理去处。归 M2。
4. 重复点击、网络失败、权限撤销或单据已变更，不能重复提交或误报成功。归 M2。
5. 无数据、零值、无权查看与请求失败必须能区分。归 M3。

## M1　先交付首页与全局框架

**文件**　`src/app/OfficeShell.tsx`、`src/pages/PortalPage.tsx`、`src/app/office.css`、`src/app/officeNavigation.css`、`src/app/officeTasks.css`。保留 `PilotHome` 的三种视图、首页最多 5 条预览以及现有权限判断。

- [x] 在同一组织、同一测试数据下记录改造前的四个视口。准备空队列、有 6 条待办、40 字标题、三位数总数及无管理权限场景。记录首条待办是否露出、打开申请选择器的点击数和页面横向溢出量。
- [x] 扩展 `src/pages/PortalPage.test.tsx`。用现有 `officeService()` 和 `createService()` 构造数据，断言默认选中「待我处理」、管理入口依权限显示、切换组织后忽略迟到响应。已有通过的用例保留为回归基线。
- [x] 运行下方 M1 测试，记录当前差异。仅对未满足的行为补实现，纯布局问题用浏览器对照。
- [x] 压缩标题区，保留「发起申请」为页头主按钮，「快速请假」为次级链接。个人事项用连续行，服务与公告降低边框权重，侧栏保留组织切换、搜索、折叠和当前页标记。
- [x] 从 1081px 起使用主栏与 `clamp(304px, 29%, 390px)` 辅栏。1080px 及以下按主次排列，800px 及以下用底部导航、16px 页边距。检查 800/801px、1080/1081px 的切换。
- [x] 复跑 M1 测试并对照同一数据。即使公告加载失败，仍能打开待办及申请选择器。交付四组前后图和差异清单，确认后再改业务页。

## M2　完成高频办理路径

**文件**　`src/pages/InboxPage.tsx`、`src/pages/OfficePage.tsx`、`src/pages/ApplicationPicker.tsx`、`src/pages/BusinessPage.tsx`、`src/pages/BusinessCenter.tsx`，以及 `src/app/officeTasks.css`。保留 `InboxPage({ service, compact })`、`RequestDetail({ service, requestId, onDecided })`、`CenterRows({ rows })` 的参数和现有跳转链接。

- [x] 在 M2 对应测试文件补用例。筛选后翻至第二页，打开并关闭审批，来源、页码与滚动位置不变。模拟双击、网络失败、403、409 和 `can_view=false`。先运行 M2 测试并定位未满足的断言。
- [x] 待办行按标题、类型与时间、办理动作排列。普通审批点击一次打开抽屉，桌面宽度上限 580px，手机全屏。保留组合键、新窗口、项目交接和报告复核原链接。
- [x] 详情依次展示单号与申请人、业务依据、流程记录、可执行操作。取消返回触发行，审批成功刷新列表和计数，原行消失时聚焦下一行，空列表聚焦筛选器或事项标题。
- [x] 发起申请按模板选择、填写、核对、提交组织。提交中禁用重复动作，网络错误保留输入，403 停止办理，409 提示重新核对。保留原有驳回理由、面试意见和审批权限校验。
- [x] 业务中心桌面对齐单据类型、编号、阶段、提交时间和操作。手机将次要信息换行。无权查看的单据不出现详情和关联入口，保留原分页及导出权限。
- [x] 复跑 M2 测试。用合成单据完成员工申请、主管审批、返回待办、查看已办，核对只产生一次决定。再测驳回、退回及失败重试。

## M3　统一共享组件和统计表达

**文件**　`src/pages/officeUi.tsx`、`src/pages/officeHooks.ts`、`src/pages/OfficeOverview.tsx`、`src/pages/OperationsMetrics.tsx`、`src/app/office.css`、`src/app/workspace.css`。优先调整已复用的 `OfficeDialog`、`Feedback`、`Pager`，保留调用接口。

- [x] 新建 `src/pages/officeUi.test.tsx` 和 `src/pages/OfficeOverview.test.tsx`。覆盖弹层关闭、输入法组合期间的 Esc、分页边界、错误重试、零值和无数据。先运行 M3 测试。
- [x] 统一主次按钮、危险操作、表单错误、焦点轮廓和弹层关闭行为。分页按已有每页 30 条执行，单页不展示翻页按钮。区分「暂无待办」「该分类暂无待办」「当前身份没有操作权限」和可重试错误。
- [x] 在统计页明确个人或组织范围、单位及已有的时间口径。排名用条形并直接显示数值。缺少连续时间数据时不绘制趋势，缺少基准时不显示涨跌。金额右对齐并使用等宽数字。
- [x] 复跑 M3 测试。抽查消息、组织管理、知识库、项目和报表入口，记录共享样式影响。独立业务页面仅修本轮引入的回归。

## M4　双端验证与交付

- [x] 新建 `tests/e2e/workbench-ui.spec.ts`，使用隔离测试账号或受控合成响应。记录各视口首屏、审批打开与返回、长表单错误和单据列表。保留原有 `production-artifact.spec.ts` 的验证范围。
- [x] 运行下面的 M4 检查。浏览器仅连接获准使用的隔离环境，确保服务对应本轮构建。[现有配置](../../../web-platform/playwright.config.ts) 未指定地址时会启动预览服务，故先检查环境变量。
- [x] 逐项修复发现的问题并复测受影响的路径。输出前后截图、操作步数、测试摘要、未覆盖设备和遗留问题。截图仅用脱敏数据，随交付提供，不长期堆放在源码目录。

| 环境 | 重点检查 | 验收标准 |
| --- | --- | --- |
| 1440×900、1280×800 | 首屏、导航折叠、表格、Tab 与 Esc | 焦点可见，关闭弹层后能继续操作，正文对比度至少 4.5∶1 |
| 390×844、360×800 | 长中文、金额、抽屉、底部导航 | 触控区至少 44×44px，主操作无遮挡，宽表只在自身滚动 |
| 全部视口 | 空态、错误、重试、快速重复操作 | 页面横向溢出为 0，重复写入为 0，越权入口为 0 |
| 可用真机 | 软键盘、安全区、系统返回 | 输入与提交可见，返回不丢失原位置。无真机则记录未测 |

### 关键自动化断言

沿用项目现有测试工具。下列断言分别放入对应阶段用例，在该用例准备好数据并完成操作后执行。

```tsx
// M1 · 首页首屏加载完成
expect(screen.getByRole("button", { name: "待我处理" })).toHaveAttribute("aria-pressed", "true");
expect(screen.getByRole("button", { name: "发起申请" })).toBeEnabled();

// M2 · 模拟审批连续点击，首次请求尚未结束
expect(service.decide).toHaveBeenCalledTimes(1);

// M3 · Pager 的 offset 为 0 且 total 为 30
expect(screen.queryByRole("button", { name: "下一页" })).toBeNull();

// M4 · Playwright 在四个视口下分别核对
expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBe(0);
```

### 执行命令

在 `web-platform` 下按当前阶段选用，直接调用本地工具，避免按需下载安装。

```powershell
# M1
.\node_modules\.bin\vitest.cmd run src/pages/PortalPage.test.tsx
# M2
.\node_modules\.bin\vitest.cmd run src/pages/InboxPage.test.tsx src/pages/OfficePage.test.tsx src/pages/BusinessCenter.test.tsx src/pages/BusinessPage.test.tsx src/pages/BusinessValidation.test.tsx
# M3
.\node_modules\.bin\vitest.cmd run src/pages/officeUi.test.tsx src/pages/OfficeOverview.test.tsx src/pages/OfficeRefresh.test.tsx
# M4
npm run lint
npm test
.\node_modules\.bin\vitest.cmd run
npm run build
if (-not $env:PLAYWRIGHT_BASE_URL) { throw '请先配置已获准的隔离测试地址' }
.\node_modules\.bin\playwright.cmd test tests/e2e/workbench-ui.spec.ts --project=chromium
```

各命令退出码须为 0。若缺少环境或已有基线失败，明确记录未执行项和原有失败，不能计为通过。

## 版本与回退

每阶段先查看变更清单，只选择本阶段文件及相关改动块。建议分别提交 `feat(ui): 调整首页与导航层级`、`feat(office): 优化申请与审批路径`、`refactor(ui): 统一办公组件与统计展示`、`test(ui): 补充工作台双端回归`。未经授权不提交或推送。若引入回归，按依赖逆序撤销相应独立提交，或仅还原本轮改动块，复验受影响路径。

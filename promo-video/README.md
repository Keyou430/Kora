# 衡序 · 一起把事办成

独立 Remotion 工程。合成 `MainVideo` 为 1920 × 1080、30 fps，共 24 幕、5,760 帧，时长 03:12。按静音可读设计，未加入配音或音乐。

画面以正式工作台为依据，用 React、SVG、Tailwind CSS 和 Lucide 重建。演示涵盖个人办公、项目协作、智能助手、人事行政、采购财务、组织权限、业务流程与运营分析。姓名、单号、制度文本和经营数字均为演示样例。画面不会读取生产数据、调用模型或提交业务单据。16 个子系统以可配置入口目录展示，其中 HR 人事演示同一身份下的工作台与会话摘要。

[下载 M4 完整视频（MP4，88.6 MB）](https://github.com/Keyou430/Kora/releases/download/promo-m4/product-intro-m4.mp4) · [章节导览](https://github.com/Keyou430/Kora/releases/tag/promo-m4) · [逐幕功能核查](docs/M4真实性修正记录.md)

[![衡序产品演示节选，点击下载完整视频](docs/kora-preview.gif)](https://github.com/Keyou430/Kora/releases/download/promo-m4/product-intro-m4.mp4)

完整视频作为 GitHub Release 附件发布。仓库包含 Remotion 源码与动态预览。原版视频、审阅图和解码日志保留在本地输出目录。

## 在 Windows 上准备环境

使用 Node.js 22.18 或以上版本，建议使用 Node.js 24。中文字体优先使用系统可用的苹方、微软雅黑或 Noto Sans CJK SC。从仓库根目录打开 PowerShell，以下命令将临时文件与 npm 缓存放在视频工程内。

```powershell
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [Console]::OutputEncoding
Set-Location -LiteralPath '.\promo-video'
New-Item -ItemType Directory -Force -Path .work | Out-Null
$env:TEMP = (Resolve-Path -LiteralPath .work).Path
$env:TMP = $env:TEMP
$env:npm_config_cache = Join-Path $env:TEMP 'npm-cache'
```

首次安装时执行 `npm ci`。依赖与锁文件独立维护，无需启动平台前后端或配置业务账号。Remotion 各包锁定为 4.0.550，使用 React 19 与 Tailwind CSS 4。

默认使用本机 `C:\Program Files\Google\Chrome\Application\chrome.exe`。Chrome 安装在其他位置时，可在当前 PowerShell 窗口将 `$env:REMOTION_BROWSER_EXECUTABLE` 设为有效的浏览器可执行文件完整路径。没有本地浏览器时，Remotion 首次获取浏览器可能需要联网。

## 验证与画面审阅

```powershell
npm test
npx tsc --noEmit
npm run proof
```

- `npm test` 运行 5 项测试，覆盖时间轴、交互范围与悬停、督办角色及培训步骤、顶栏与侧栏入口、导航和业务目录数量。测试针对演示脚本，平台业务依据见逐幕核查记录。
- 类型检查覆盖视频源文件、Remotion 配置和审阅合成。
- `npm run proof` 从正式时间轴为每幕抽取一帧，按左到右、上到下的顺序输出 `out/board-1.png` 至 `out/board-4.png`。每页 6 幕，再次运行会覆盖同名审阅图。抽帧可核对版面，连续动效需在 Studio 或成片中检查。

## 预览与导出

在同一目录运行预览命令。Studio 的合成列表中选择 `MainVideo`。

```powershell
npx remotion studio
```

关闭预览后执行导出，或在已准备好环境的另一个终端中执行。

```powershell
npx remotion render MainVideo out/product-intro-m4.mp4
```

输出目录 `out/`、临时目录 `.work/` 和依赖目录 `node_modules/` 均已排除在 Git 之外。

## 改文案、时间与动效

| 位置 | 调整内容 |
| --- | --- |
| `src/config.ts` | 品牌、主色、各幕标题、价值标签、角色、示例数据、导航和鼠标路径 |
| `src/MainVideo.tsx` | 幕次映射、章节横移和同章淡入淡出 |
| `src/motion.ts` | 根据当前帧计算页面状态、鼠标弧线、弹簧缓动和文字输入 |
| `src/components/` | `FakeCursor` 控制鼠标下压与涟漪，`CameraZoom` 控制推拉与暗角，`ValueCallout` 控制价值标签 |
| `src/scenes/` | 业务界面、字段和状态切换，以及首尾品牌画面 |
| `tests/boards.tsx` | 各幕审阅图在该幕内的取样帧 |

每幕的 `end` 是全片绝对结束秒数。各幕内的 `at(f, x, y, label, hoverOnly)` 使用相对帧号和 1280 × 640 内容区坐标。桌面顶栏位于内容区上方，切换公司和搜索申请使用负 Y 坐标。侧栏在内容区左侧，授权管理和会话使用负 X 坐标。按钮、鼠标与镜头共享坐标。点击下压后第 4 帧切换状态，最后一个参数为 `true` 时仅悬停。第 9 幕的请假确认和第 23 幕的明细导出审批均保留人工决定。

相邻幕重叠 12 帧，由前一幕额外保留的尾帧抵消。调整时长时，先改 `story` 中的结束时间和交互帧，再核对 `views`、角色和取样帧。若总时长有意变化，同步更新 `tests/timeline.test.mjs` 中的目标帧数。

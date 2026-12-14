# Kora 通知渠道配置与验证

本说明只覆盖办公通知。应用内站内消息始终可用；飞书、钉钉和邮件仅由独立的 `office_notifications` 命令触发，默认关闭。当前没有获得外部测试群或测试邮箱的实发授权，因此本地测试只使用模拟发送器，不代表渠道现场验收通过。

## 配置约定

- `OFFICE_CHANNELS` 使用 JSON 对象，结构为 `组织 ID → 成员 ID → 渠道数组`。渠道仅支持 `email`、`feishu`、`dingtalk`。未列出的成员和渠道不外发。
- `OFFICE_WEBHOOKS` 使用 `组织 ID → 成员 ID → 渠道 → webhook URL` 结构，仅给飞书、钉钉配置。Webhook 值属于密钥，应通过受控环境变量或密钥管理注入，不写入仓库、命令行记录或日志。
- 邮件复用 `SMTP_HOST`、`SMTP_PORT`、`SMTP_USERNAME`、`SMTP_PASSWORD`、可选 `SMTP_FROM_EMAIL` 与 `SMTP_TIMEOUT_SECONDS`。SMTP 密码只从运行环境读取。
- 配置只在取得渠道管理员授权、合成通知和测试目标后启用。组织与成员 ID 必须来自测试环境，不能复制生产收件人配置。

环境变量结构示例仅使用占位符：

```dotenv
OFFICE_CHANNELS={"<org_id>":{"<member_id>":["feishu","dingtalk","email"]}}
OFFICE_WEBHOOKS={"<org_id>":{"<member_id>":{"feishu":"<secret-from-secret-manager>","dingtalk":"<secret-from-secret-manager>"}}}
SMTP_HOST=<approved-test-smtp-host>
SMTP_PORT=465
SMTP_USERNAME=<approved-test-sender>
SMTP_PASSWORD=<secret-from-secret-manager>
SMTP_FROM_EMAIL=<approved-test-sender>
```

## 只读预览与重试

在后端环境执行 `python -m app.workers.office_notifications --dry-run` 可按组织与渠道汇总当前到期通知数和跳过原因。预览不发送、不生成催办消息、不改变发件箱状态或尝试次数，不输出地址、单号和凭据。

正式任务仍由运维按授权单独执行 `python -m app.workers.office_notifications`。同一通知由数据库行锁避免并发重复处理；失败后按 2、4、8、16 分钟退避，第五次失败标记为 `failed`。平台明确拒收记录为 `rejected`，无法确认平台是否已收到的异常记录为 `unknown`。对于 `unknown`，重试仍可能造成平台侧重复，须先人工核对渠道记录；系统不承诺外部恰好一次送达。重试不会回滚审批和站内消息。

## 本地验证状态

自动化使用模拟发送器和独立 PostgreSQL 测试 schema，覆盖重复执行、多个 worker 争抢、收件人失效或改派、退避时序、第五次失败及预览只读。真实飞书群、钉钉群和测试邮箱的授权、逐渠道实发及收件确认需另行完成，并按渠道分别留存证据。未完成这些步骤的渠道应保持关闭。

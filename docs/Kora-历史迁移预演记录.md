# Kora 历史迁移预演记录

- 日期：2026-12-14
- 输入：`backend/tests/fixtures/office_history_synthetic.json`，仅合成数据。
- 隔离文件：`.build/next/notify/office-history-verified/` 下的演练库、首轮备份、恢复库和 JSON 报告；不连接现有业务数据库。
- 复现：在仓库 `backend` 目录执行 `python scripts/reconcile_office_history.py tests/fixtures/office_history_synthetic.json --output ../.build/next/notify/office-history-verified/rehearsal.json --database ../.build/next/notify/office-history-verified/rehearsal.sqlite --backup ../.build/next/notify/office-history-verified/rehearsal-backup.sqlite --restore ../.build/next/notify/office-history-verified/rehearsal-restored.sqlite`。
- 验收：来源 7 条；首次归档 2、保留在来源系统 1、异常 4（重复原编号、身份缺失、附件缺失、摘要变化）；合计 7。归档记录中缺失的审批时间仍为 null。第二轮新增 0 行，历史通知数变化 0，预算金额变化 0 分。备份恢复后的归档、保留、异常、通知和预算快照一致。

SQLite 目标文件需不存在，脚本会拒绝覆盖。报告包含实际计数、备份/恢复路径及恢复一致性布尔值。测试结束后可以删除该隔离目录重新演练，不影响任何业务数据。

# Kora 业务离线适配预演

本文件说明 T11–T14 的离线适配边界。所有预演只读取隔离库中的合成样本，不调用签章机构、考勤设备或财务系统，不产生真实业务写入、签章或付款。

## 预演流程

1. 使用隔离测试数据库构造合成用印、设备考勤、报销和历史单据样本；禁止指向现有业务库。
2. 执行 `office_seal.prepare_seal` 核对已审批状态、组织归属及受控附件版本摘要。结果只表示待签，未收到并验证合法回执前不得标记已签。
3. 执行 `office_clock_import.preview_clock_batch` 输出匹配、重复、冲突和未知员工清单。重复键为组织、设备和来源事件编号；保留设备原始时间并附业务时区换算值。人工补签冲突需人工处理，不覆盖。
4. 执行 `office_ledger_export.preview_vouchers` 生成整数分的拟记账凭证与差额，确认审批状态和预算余额未变化；导出不会付款或记账。
5. 对历史记录准备 JSON 输入，使用 `python scripts/reconcile_office_history.py input.json --output preview.json --database rehearsal.sqlite --backup rehearsal-backup.sqlite --restore rehearsal-restored.sqlite` 新建独立 SQLite 演练库。脚本拒绝覆盖现存目标，在库中保存来源快照、身份映射、只读归档、保留记录和异常清单，第二次演练后比较新增数，并通过 SQLite backup API 恢复并核对表快照。
6. 将预演报告与备份一并保存在隔离目录，核对来源总数等于归档、留源和异常之和。复跑样本见 `backend/tests/fixtures/office_history_synthetic.json`；本轮验证报告写入 `.build/next/notify/office-history-verified/rehearsal.json`。

输入 JSON 结构为 `records` 与 `membership_map`；映射项为 `[organization_id, source_membership_id, current_membership_id]`。已终审的通过和驳回单只读归档，在途单保留来源系统；缺失映射、重复来源编号、附件缺失或摘要变化均进入异常清单。附件仅按组织、申请编号、版本及 SHA-256 摘要引用，不以文件名代替文件内容。

## 验收边界

自动化测试使用合成数据和独立 SQLite 文件。测试通过仅验证适配器的输入分类、确定性和只读预演行为，不代表供应商接口、正式迁移、财务过账或实际签章已联调通过。

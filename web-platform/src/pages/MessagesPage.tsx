import { useCallback, useState } from "react";
import type { OfficeService } from "../api/services/officeService";
import type { OfficeNotificationsService } from "../api/services/officeNotificationsService";
import { dateLabel, useCommand, useOfficeQuery } from "./officeHooks";
import { Feedback, Pager } from "./officeUi";
export function MessagesPage({ service, notifications, admin = false }: Readonly<{
  service: OfficeService;
  notifications?: OfficeNotificationsService;
  admin?: boolean;
}>) {
  const [offset, setOffset] = useState(0);
  const [templateName, setTemplateName] = useState("");
  const [templateTitle, setTemplateTitle] = useState("");
  const [templateBody, setTemplateBody] = useState("");
  const [templateId, setTemplateId] = useState("");
  const [requestId, setRequestId] = useState("");
  const [recipients, setRecipients] = useState("");
  const [formError, setFormError] = useState("");
  const [receiptId, setReceiptId] = useState<number | null>(null);
  const { value, error, reload } = useOfficeQuery(
    useCallback(() => service.messages(offset), [service, offset]),
  );
  const { value: templates, error: templatesError, reload: reloadTemplates } = useOfficeQuery(
    useCallback(() => admin && notifications ? notifications.templates() : Promise.resolve({ items: [] }), [admin, notifications]),
  );
  const { value: failed, error: failedError, reload: reloadFailed } = useOfficeQuery(
    useCallback(() => admin && notifications ? notifications.failedJobs() : Promise.resolve({ items: [] }), [admin, notifications]),
  );
  const { value: sent, error: sentError, reload: reloadSent } = useOfficeQuery(
    useCallback(() => notifications ? notifications.sent() : Promise.resolve({ items: [] }), [notifications]),
  );
  const { value: receipts, error: receiptsError, reload: reloadReceipts } = useOfficeQuery(
    useCallback(() => receiptId && notifications ? notifications.receipts(receiptId) : Promise.resolve({ items: [] }), [receiptId, notifications]),
  );
  const cmd = useCommand();
  return (
    <section className="hx-card">
      {value && error && <p role="alert">消息更新失败，显示上次加载的记录。<button onClick={reload}>重试</button></p>}
      {templatesError && <Feedback error={"模板加载失败。" + templatesError} reload={reloadTemplates} />}
      {sentError && <Feedback error={"发送记录加载失败。" + sentError} reload={reloadSent} />}
      {failedError && <Feedback error={"投递失败队列加载失败。" + failedError} reload={reloadFailed} />}
      {receiptsError && <Feedback error={"回执加载失败。" + receiptsError} reload={reloadReceipts} />}
      <div className="hx-title"><h2>消息中心 · {value?.unread ?? "—"} 条未读</h2>
      {!!value?.unread && <button disabled={cmd.pending} onClick={()=>cmd.run(async()=>{await service.readAll();setOffset(0);reload()})}>全部已读</button>}
      </div>
      {cmd.error && <p role="alert">{cmd.error}</p>}
      {admin && notifications && <details className="hx-row">
        <summary>管理员通知模板</summary>
        <form className="hx-form" onSubmit={(event) => {
          event.preventDefault();
          void cmd.run(async () => {
            const template = { name: templateName.trim(), title: templateTitle.trim(), body: templateBody.trim() };
            if (templateId) await notifications.updateTemplate(Number(templateId), template);
            else await notifications.createTemplate(template);
            reloadTemplates();
          });
        }}>
          <label>模板名称<input required maxLength={80} value={templateName} onChange={e => setTemplateName(e.target.value)} /></label>
          <label>标题<input required maxLength={120} value={templateTitle} onChange={e => setTemplateTitle(e.target.value)} /></label>
          <label>内容<textarea required maxLength={1000} value={templateBody} onChange={e => setTemplateBody(e.target.value)} /></label>
          <button type="submit" disabled={cmd.pending}>{templateId ? "更新模板" : "保存模板"}</button>
          {templateId && <button type="button" disabled={cmd.pending} onClick={() => {
            setTemplateId(""); setTemplateName(""); setTemplateTitle(""); setTemplateBody("");
          }}>新建模板</button>}
        </form>
        <div className="hx-form">
          <label>选择模板<select value={templateId} onChange={e => {
            const nextId = e.target.value;
            setTemplateId(nextId);
            const selected = templates?.items.find(t => String(t.id) === nextId);
            if (selected) {
              setTemplateName(selected.name); setTemplateTitle(selected.title); setTemplateBody(selected.body);
            }
          }}>
            <option value="">请选择</option>{templates?.items.map(t => <option key={t.id} value={t.id}>{t.name} · {t.title}</option>)}
          </select></label>
          <label>单据数字 ID（不是 HX 编号）<input type="number" min="1" value={requestId} onChange={e => setRequestId(e.target.value)} /></label>
          <label>收件成员 ID（逗号分隔）<input value={recipients} onChange={e => setRecipients(e.target.value)} /></label>
          <button disabled={cmd.pending || !templateId || !requestId || !recipients.trim()} onClick={() => {
            const parts = recipients.split(/[，,]/).map(x => x.trim());
            const ids = parts.map(Number);
            if (parts.some((part, index) => !/^\d+$/.test(part) || !Number.isSafeInteger(ids[index]) || ids[index] < 1)) {
              setFormError("成员 ID 列表含无效项，请修正后重试");
              return;
            }
            setFormError("");
            void cmd.run(async () => {
              await notifications.sendTemplate(Number(templateId), Number(requestId), ids);
              reload(); reloadSent();
            });
          }}>发送站内通知</button>
          {formError && <p role="alert">{formError}</p>}
        </div>
        <p>通知仅写入站内消息和待投递队列；成员 ID 可在组织成员管理中查看。</p>
      </details>}
      {notifications && <details className="hx-row">
        <summary>我发送的通知 · {sent?.items.length ?? "—"}</summary>
        {sent?.items.map(row => <div key={row.id} className="hx-row hx-sent-message">
          <span>{row.summary} · 单据 #{row.request_id} · {row.read_count}/{row.recipient_count} 人已读</span>
          <small>{dateLabel(row.sent_at)}</small>
          <button onClick={() => setReceiptId(row.id)}>查看回执</button>
          {row.read_count < row.recipient_count && <button disabled={cmd.pending} onClick={() => void cmd.run(async () => {
            await notifications.escalate(row.id); reloadSent();
          })}>催办升级未读成员</button>}
        </div>)}
        {sent && !sentError && !sent.items.length && <p>暂无发送记录</p>}
      </details>}
      {admin && notifications && <details className="hx-row">
        <summary>投递失败重试 · {failed?.items.length ?? "—"}</summary>
        {failed?.items.map(job => <div key={job.id}>任务 #{job.id} · {job.channel} · {job.attempts} 次失败</div>)}
        {!!failed?.items.length && <button disabled={cmd.pending} onClick={() => void cmd.run(async () => {
          await notifications.retry(failed.items.map(job => job.id)); reloadFailed();
        })}>重新排队全部失败任务</button>}
      </details>}
      {!value ? (
        <Feedback error={error} reload={reload} />
      ) : (
        <>
          {!value.items.length && <p>暂无消息</p>}
          {value.items.map((m) => (
            <div key={m.id} className="hx-row">
              {m.actionable === false ? <span>{m.summary}</span> : (
                <a href={m.href??"/office?requestId=" + m.request_id}>
                  {m.summary}{m.request_id!=null&&" · #"+m.request_id}
                </a>
              )}
              <small>{dateLabel(m.created_at)}</small>
              {m.read_at ? (
                <span>已读</span>
              ) : (
                <button
                  disabled={cmd.pending}
                  onClick={() =>
                    cmd.run(async () => {
                      await service.read(m.id);
                      reload();
                    })
                  }
                >
                  标为已读
                </button>
              )}
            </div>
          ))}
          {receiptId !== null && <section className="hx-card" aria-label="阅读回执">
            <h3>消息 #{receiptId} 回执</h3>
            {receipts?.items.map(row => <div key={row.recipient_id} className="hx-row">
              <span>成员 #{row.recipient_id}</span><span>{row.read_at ? `已读 · ${dateLabel(row.read_at)}` : "未读"}</span>
            </div>)}
            <button onClick={reloadReceipts}>刷新回执</button>
            <button onClick={() => setReceiptId(null)}>关闭</button>
          </section>}
          <Pager offset={offset} total={value.total} change={setOffset} />
        </>
      )}
    </section>
  );
}

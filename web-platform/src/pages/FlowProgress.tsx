import { useState } from "react";
import type { OfficeRequest, OfficeService, Workflow } from "../api/services/officeService";
import { useCommand } from "./officeHooks";

import { modeNames } from "./flowPreview";
const labels: Record<string, string> = {
  pending: "待办理",
  claimed: "已领取",
  approved: "已完成",
  rejected: "已驳回",
  returned: "已退回",
  reassigned: "已改派",
  skipped: "已结束",
};
const commentLabels: Record<string, string> = { repair: "维修结果", handover: "交付反馈" };
const actions: Record<string, string> = {
  repair: "完成维修",
  accept: "通过验收",
  rate: "提交评价",
  issue: "确认发放",
  sign: "签收资产",
  return: "提交归还",
  inspect: "确认归还",
  handover: "交付任务",
  register: "确认人事登记",
  confirm: "确认交接",
  approve: "通过",
};

export function FlowTimeline({ flow }: { flow: Workflow }) {
  return (
    <section aria-label="流程进度">
      <div className="hx-title">
        <h3>流程进度 · 版本 {flow.revision}</h3>
        <small>
          {flow.status === "active"
            ? "当前环节 · " + flow.nodes[flow.cursor]?.name
            : flow.status === "completed"
              ? "已办结"
              : "已结束"}
        </small>
      </div>
      {flow.nodes.map((node, index) => (
        <div className="hx-step" key={index}>
          <strong>
            {index + 1}　{node.name}
          </strong>{" "}
          <small>{node.action === "cc" ? "抄送" : modeNames[node.mode]}</small>
          {flow.tasks
            .filter((t) => t.position === index)
            .map((t) => (
              <p key={t.id}>
                {t.cycle > 1 && "第 " + t.cycle + " 轮 · "}
                {t.mine ? "本人" : (t.member_name ?? "成员 #" + t.member_id)} ·{" "}
                {labels[t.state] ?? t.state}
                {t.comment && "　" + t.comment}
              </p>
            ))}
        </div>
      ))}
    </section>
  );
}

export function FlowProgress({
  row,
  service,
  reload,
}: {
  row: OfficeRequest;
  service: OfficeService;
  reload: () => void;
}) {
  const flow = row.workflow!;
  return (
    <>
      <FlowTimeline flow={flow} />
      <TaskControls
        flow={flow}
        supervision={row.kind === "supervision"}
        reload={reload}
        execute={(verb, comment, rating) => service.execute(row, verb, comment, rating)}
        key={row.node_task_id}
      />
    </>
  );
}

export function TaskControls({
  flow,
  reload,
  execute,
  includeReview = false,
  supervision = false,
}: {
  flow: Workflow;
  reload: () => void;
  execute: (verb: string, comment: string, rating?: number) => Promise<unknown>;
  includeReview?: boolean;
  supervision?: boolean;
}) {
  const cmd = useCommand();
  const [comment, setComment] = useState("");
  const [rating, setRating] = useState(5);
  const node = flow.nodes[flow.cursor];
  const mine = flow.tasks.find((t) => t.mine && ["pending", "claimed"].includes(t.state));
  if (!mine || !node || (!includeReview && node.action === "approve")) return null;
  const feedback = supervision && node.action === "handover";
  const claim = node.mode === "any" && mine.state === "pending" && node.action !== "approve";
  function act(verb: string) {
    void cmd.run(async () => {
      await execute(verb, comment, node.action === "rate" ? rating : undefined);
      reload();
    }, reload);
  }
  return (
    <section className="hx-form">
      {cmd.error && <p role="alert">{cmd.error}</p>}
      {claim ? (
        <button className="hx-primary" disabled={cmd.pending} onClick={() => act("claim")}>
          领取任务
        </button>
      ) : (
        <>
          {node.action === "register" && <p>登记后将立即更新本组织的人事记录，请先核对申请内容。</p>}
          {node.action === "rate" && (
            <label>
              评分
              <select value={rating} onChange={(e) => setRating(Number(e.target.value))}>
                {[5, 4, 3, 2, 1].map((n) => (
                  <option key={n} value={n}>
                    {n} 星
                  </option>
                ))}
              </select>
            </label>
          )}
          <label>
            {commentLabels[node.action] ?? "办理意见"}
            <textarea
              required={feedback || node.action === "repair"}
              maxLength={500}
              value={comment}
              onChange={(e) => setComment(e.target.value)}
            />
          </label>
          <div className="hx-actions">
            {node.return_to && (
              <button disabled={cmd.pending || !comment.trim()} onClick={() => act("back")}>
                退回返工
              </button>
            )}
            {node.action === "approve" && (
              <button disabled={cmd.pending || !comment.trim()} onClick={() => act("reject")}>
                退回修改
              </button>
            )}
            <button
              className="hx-primary"
              disabled={cmd.pending || ((feedback || node.action === "repair") && !comment.trim())}
              onClick={() => act(node.action === "approve" ? "approve" : "complete")}
            >
              {feedback ? "提交督办反馈" : (actions[node.action] ?? "完成办理")}
            </button>
          </div>
        </>
      )}
    </section>
  );
}

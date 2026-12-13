import { useEffect, useRef, useState } from "react";
import { errorStatus } from "./pageUtils";

export function officeError(e: unknown) {
  switch (errorStatus(e)) {
    case 403:
      return "当前身份没有操作权限";
    case 404:
      return "记录不存在或当前不可见";
    case 409:
      return "申请状态已变更或审批条件不满足，请刷新核对。" + (e instanceof Error ? e.message : "");
    case 422:
      return "请核对输入内容和日期";
    default:
      return "请求失败，请检查网络后重试";
  }
}
export const dateLabel = (v: string | null) =>
  v
    ? new Date(v).toLocaleString("zh-CN", {
        month: "numeric",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "";
export const states: Record<string, string> = {
  draft: "草稿",
  processing: "审批中",
  approved: "已通过",
  rejected: "已驳回",
  waiting: "等待中",
  active: "待审批",
  skipped: "已跳过",
};

// 组件按组织和成员重新挂载。清理函数忽略已切换视图的迟到响应。
export function useOfficeQuery<T>(load: () => Promise<T>) {
  const [value, set] = useState<T>();
  const [error, fail] = useState("");
  const [version, refresh] = useState(0);
  useEffect(() => {
    let live = true;
    const timer = setTimeout(() => {
      set(undefined);
      fail("");
      load()
        .then((data) => {
          if (live) set(data);
        })
        .catch((e) => {
          if (live) fail(officeError(e));
        });
    }, 0);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [load, version]);
  return { value, error, reload: () => refresh((v) => v + 1) };
}
export function useCommand() {
  const [pending, set] = useState(false),
    [error, fail] = useState("");
  const busy = useRef(false);
  async function run(job: () => Promise<void>, conflict?: () => void) {
    if (busy.current) return;
    busy.current = true;
    set(true);
    fail("");
    try {
      await job();
    } catch (e) {
      fail(officeError(e));
      if ([403, 404, 409].includes(errorStatus(e) ?? 0)) conflict?.();
    } finally {
      busy.current = false;
      set(false);
    }
  }
  return { run, pending, error };
}

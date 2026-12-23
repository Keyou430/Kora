import { useEffect, useRef, useState } from "react";
import { errorStatus } from "./pageUtils";

export function formText(data: FormData, key: string) {
  const value = data.get(key);
  return typeof value === "string" ? value : "";
}

export const permissionDenied = "当前身份没有操作权限";

export function officeError(e: unknown) {
  if (isConfigurationError(e)) return e instanceof Error ? e.message : "请联系管理员配置审批人";
  switch (errorStatus(e)) {
    case 403:
      return permissionDenied;
    case 404:
      return "记录不存在或当前不可见";
    case 409:
      return "申请状态已变更或审批条件不满足，请刷新核对。" + (e instanceof Error ? e.message : "");
    case 422:
      return e instanceof Error && e.message !== "Request validation failed" ? e.message : "请核对输入内容和日期";
    default:
      return "请求失败，请检查网络后重试";
  }
}
function isConfigurationError(e: unknown) {
  return !!e && typeof e === "object" && "code" in e && e.code === "approval_configuration";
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
export function useOfficeQuery<T>(load: () => Promise<T>, autoRefresh = true, onResult?: (data: T) => void) {
  const [value, set] = useState<T>();
  const [error, fail] = useState("");
  const [version, refresh] = useState(0);
  useEffect(() => {
    let live = true;
    let sequence = 0;
    function fetchLatest(clear = false) {
      if (!clear && (!autoRefresh || document.hidden)) return;
      const request = ++sequence;
      if (clear) set(undefined);
      load()
        .then((data) => {
          if (live && request === sequence) {
            fail("");
            set(data);
            onResult?.(data);
          }
        })
        .catch((e) => {
          if (!live || request !== sequence) return;
          if ([401, 403, 404].includes(errorStatus(e) ?? 0)) set(undefined);
          fail(officeError(e));
        });
    }
    // 后台更新保留旧视图，防止重新挂载清空编辑中的表单。
    const timer = setTimeout(() => fetchLatest(true), 0);
    const refreshVisible = () => fetchLatest();
    const poll = autoRefresh ? window.setInterval(refreshVisible, 30000) : undefined;
    window.addEventListener("focus", refreshVisible);
    document.addEventListener("visibilitychange", refreshVisible);
    return () => {
      live = false;
      clearTimeout(timer);
      clearInterval(poll);
      window.removeEventListener("focus", refreshVisible);
      document.removeEventListener("visibilitychange", refreshVisible);
    };
  }, [load, version, autoRefresh, onResult]);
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
      if (!isConfigurationError(e) && [403, 404, 409].includes(errorStatus(e) ?? 0)) conflict?.();
    } finally {
      busy.current = false;
      set(false);
    }
  }
  return { run, pending, error };
}

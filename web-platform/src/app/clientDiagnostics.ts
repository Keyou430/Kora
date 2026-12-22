import type { AuthRuntime } from "../features/auth/authRuntime";

type Kind = "script" | "promise" | "network" | "api";

// 限制重复上报，不传递异常文本、查询串、业务数据或当前账号。上报本身不经过 API 拦截器。
export function installClientDiagnostics(auth: AuthRuntime) {
  const last = new Map<Kind, number>();
  let offline = false;
  function report(kind: Kind, relatedId?: unknown) {
    const token = auth.store.getState().session?.token.access_token;
    if (!token) return;
    if (!navigator.onLine) {
      offline = true;
      return;
    }
    const now = Date.now();
    if (now - (last.get(kind) ?? 0) < 30000) return;
    last.set(kind, now);
    const related_id = typeof relatedId === "string" && /^[0-9a-f]{32}$/.test(relatedId)
      ? relatedId : undefined;
    void fetch("/api/client-errors", {
      method: "POST",
      headers: {Authorization: "Bearer " + token, "Content-Type": "application/json"},
      body: JSON.stringify({kind, related_id}),
      keepalive: true,
      redirect: "error",
    }).catch(() => {});
  }
  window.addEventListener("error", () => report("script"));
  window.addEventListener("unhandledrejection", () => report("promise"));
  window.addEventListener("hx:network-error", () => report("network"));
  window.addEventListener("hx:api-error", (event) => report("api", (event as CustomEvent).detail));
  window.addEventListener("online", () => {
    if (offline) report("network");
    offline = false;
  });
}

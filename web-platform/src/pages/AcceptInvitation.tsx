import { useEffect, useState, type FormEvent } from "react";
import type { AppRuntime } from "../app/appRuntime";
import { Brand } from "./OfficeArt";
import { errorStatus } from "./pageUtils";

const errors: Record<number, string> = {
  403: "请使用收件邮箱对应的账号登录，再接受邀请。",
  404: "邀请已失效、已撤销或不存在，请联系邀请人。",
  409: "账号已存在或成员状态已更改，请核对账号。",
  422: "请核对账号及密码格式。",
  429: "操作过于频繁，请稍后再试。",
};

export function AcceptInvitation({runtime}: {runtime: AppRuntime}) {
  const {store} = runtime.auth;
  // 邮件片段仅保留在当前页面内存中，不写入会话存储、请求地址或导航历史。
  const [token] = useState(() => new URLSearchParams(location.hash.slice(1)).get("token") ?? "");
  const [account, setAccount] = useState(store.getState().user);
  const [existing, setExisting] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState("");
  const [target, setTarget] = useState<number>();
  useEffect(() => { history.replaceState(null, "", location.pathname); }, []);
  async function join(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    const form = new FormData(event.currentTarget);
    const credentials = {username: String(form.get("username") ?? "").trim(), password: String(form.get("password") ?? "")};
    setPending(true);
    setError("");
    try {
      if (!account && existing) {
        const session = await store.login(credentials);
        setAccount(session.user);
      }
      const response = await runtime.services.invitations.acceptInvitation(
        account || existing ? {token} : {token, ...credentials},
      );
      setResult(response.status === "already_accepted" ? "你已接受过这份邀请" : "已加入受邀组织");
      setTarget(Number(response.organization_id));
    } catch (reason) {
      const status = errorStatus(reason) ?? 0;
      if (status === 403) setExisting(true);
      setError(status === 401 ? "登录失败，请核对账号与密码。" : errors[status] ?? "暂时无法接受邀请，请稍后再试。");
    } finally { setPending(false); }
  }
  async function enter() {
    setPending(true);
    try {
      if (account && target && target !== store.getState().organizationId)
        await store.switchOrganization({organization_id:target});
      window.location.assign("/knowledge");
    } catch { setError("切换组织失败，请重新登录。"); }
    finally { setPending(false); }
  }
  return <main className="hx">
    <form className="hx-card hx-login hx-form" onSubmit={join}>
      <Brand />
      <h1>{result || "加入受邀组织"}</h1>
      {result ? <button disabled={pending} className="hx-primary" type="button" onClick={() => void enter()}>
        {account ? "查看共享知识" : "登录并查看共享知识"}
      </button> : token.length < 32 || token.length > 512 ? <p role="alert">邀请链接不完整，请重新打开邮件中的链接。</p> : <>
        {account ? <>
          <p>使用当前账号 {account.username} 加入</p>
          <button type="button" disabled={pending} onClick={async () => {
            setPending(true);
            try { await store.logout(); } catch { /* 本地会话在退出时始终清空 */ }
            setAccount(null); setExisting(true); setPending(false); setError("");
          }}>切换账号</button>
        </> : <>
          <p>{existing ? "请使用收件邮箱对应的账号登录。" : "为收件邮箱创建账号。账号需 3–80 位，可用英文、数字、点、下划线和短横线。"}</p>
          <label>账号<input name="username" required autoComplete="username" pattern={existing ? undefined : "[A-Za-z0-9._\-]{3,80}"} /></label>
          <label>密码<input name="password" type="password" required autoComplete={existing ? "current-password" : "new-password"}
            minLength={existing ? undefined : 8} maxLength={128} placeholder={existing ? "" : "至少 8 位"} /></label>
          <button type="button" disabled={pending} onClick={() => {setExisting(!existing); setError("");}}>
            {existing ? "创建新账号" : "已有账号，去登录"}
          </button>
        </>}
        <button className="hx-primary" disabled={pending} type="submit">{pending ? "处理中…" : "接受邀请"}</button>
      </>}
      {error && <p role="alert">{error}</p>}
    </form>
  </main>;
}

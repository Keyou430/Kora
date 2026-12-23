import { useState, type FormEvent } from "react";
import { OfficeDialog } from "./officeUi";
import { errorStatus } from "./pageUtils";
import type { AppRuntime } from "../app/appRuntime";

type Props = {
  runtime: AppRuntime;
  userId: number;
  username: string;
  own: boolean;
  close: () => void;
};

export function PasswordDialog({runtime, userId, username, own, close}: Props) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  const minimum = own ? 1 : 8;
  const title = own ? "修改我的密码" : "重置密码";

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    const form = event.currentTarget;
    const values = new FormData(form);
    const password = String(values.get("password"));
    if (password !== values.get("confirm")) {
      setError("两次输入的新密码不一致");
      return;
    }
    if (Array.from(password.trim()).length < minimum || new TextEncoder().encode(password).length > 72) {
      setError(own ? "密码不能为空，且不超过 72 个 UTF-8 字节" : "新密码需至少 8 个字符，且不超过 72 个 UTF-8 字节");
      return;
    }
    setPending(true);
    setError("");
    try {
      await runtime.services.users.resetPassword(userId, {
        admin_password: String(values.get("proof")), new_password: password,
      });
      form.reset();
      setDone(true);
    } catch (reason) {
      const status = errorStatus(reason);
      if (status === 401) setError("登录已过期，请重新登录");
      else if (status === 403) setError("请检查管理员密码和目标账号权限");
      else if (status === 404) setError("成员不存在或已停用");
      else if (status === 409) setError("该账号属于多个组织，不能在当前组织重置");
      else if (status === 422) setError("请使用符合长度要求且与原密码不同的新密码");
      else setError("未能确认重置结果，请检查网络后核实");
    } finally {
      setPending(false);
    }
  }

  function dismiss() {
    if (pending) return;
    if (done && own) void runtime.auth.store.logout().catch(() => {});
    close();
  }
  return (
    <OfficeDialog title={title} onDismiss={dismiss}>
      {done ? <div>
        <p role="status">{username} 的密码已更新，原有登录已失效。</p>
        <button type="button" className="hx-primary" onClick={dismiss}>{own ? "重新登录" : "完成"}</button>
      </div> : <form className="hx-form" onSubmit={submit}>
        <p>正在为 <strong>{username}</strong> 设置新密码。保存后，该账号在所有设备上都需重新登录。</p>
        <label>当前管理员密码<input type="password" name="proof" required autoComplete="current-password" /></label>
        <label>新密码<input type="password" name="password" minLength={minimum} required autoComplete="new-password" /></label>
        <small>{own ? "超级管理员密码不能为空" : "至少 8 个字符"}，UTF-8 编码不超过 72 字节。</small>
        <label>确认新密码<input type="password" name="confirm" minLength={minimum} required autoComplete="new-password" /></label>
        {error && <p role="alert">{error}</p>}
        <div className="hx-actions">
          <button type="button" disabled={pending} onClick={dismiss}>取消</button>
          <button className="hx-primary" type="submit" disabled={pending}>{pending ? "正在保存…" : "确认更新密码"}</button>
        </div>
      </form>}
    </OfficeDialog>
  );
}

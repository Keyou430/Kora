import { useState } from "react";
import type { ConnectorStatus, SystemsAccessService } from "../api/services/systemsAccessService";
import { errorStatus } from "./pageUtils";

type Props = {
  code: string;
  name: string;
  service: SystemsAccessService;
  onSynced: () => void;
};

function parseSnapshot(text: string, current: number) {
  const data = JSON.parse(text);
  if (!Number.isInteger(data?.version) || data.version <= current ||
      !Array.isArray(data.records) || !Array.isArray(data.identities) ||
      data.records.length > 500 || (!data.records.length && data.clear !== true)) {
    throw new Error("invalid snapshot");
  }
  return { data, version: data.version, count: data.records.length };
}

export function ConnectorPanel({ code, name, service, onSynced }: Readonly<Props>) {
  const [current, setCurrent] = useState<ConnectorStatus | null>(null);
  const [text, setText] = useState("");
  const [preview, setPreview] = useState<ReturnType<typeof parseSnapshot> | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function loadStatus() {
    setBusy(true);
    setPreview(null);
    setError("");
    try {
      setCurrent(await service.getConnector(code));
    } catch {
      setCurrent(null);
      setError("无法读取同步状态，请检查入口和管理权限。");
    } finally {
      setBusy(false);
    }
  }

  function check() {
    if (!current) return;
    try {
      setPreview(parseSnapshot(text, current.version));
      setError("");
    } catch {
      setError("请检查 JSON、成员映射、记录列表及版本。清空记录需要明确设置 clear。");
    }
  }

  async function submit() {
    if (!preview) return;
    setBusy(true);
    try {
      await service.syncConnector(code, preview.data);
      onSynced();
    } catch (error_) {
      setPreview(null);
      if (errorStatus(error_) === 409) {
        await loadStatus();
        setError("版本冲突，请核对当前版本并重新预览。");
      } else {
        setError("同步失败，请检查系统权限、成员映射和记录内容。");
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className="systems-connector" onToggle={(event) => {
      if (event.currentTarget.open && !busy) void loadStatus();
    }}>
      <summary>管理同步</summary>
      {current && (
        <>
          <p>{name} · 当前版本 {current.version} · 已同步 {current.count} 条</p>
          <label>
            <span>全量快照 JSON</span>
            <textarea value={text} disabled={busy} maxLength={600000}
              placeholder="粘贴包含 version、identities、records 的完整快照，最多 500 条。"
              onChange={(event) => {
                setText(event.target.value);
                setPreview(null);
                setError("");
              }} />
          </label>
          {preview ? (
            <>
              <p className="systems-scope-note">
                即将用版本 {preview.version} 的 {preview.count} 条记录替换本组织{name}的全部同步记录。未包含的记录将移除。
              </p>
              <button type="button" disabled={busy} onClick={() => void submit()}>确认替换</button>
            </>
          ) : (
            <button type="button" disabled={busy || !text.trim()} onClick={check}>预览快照</button>
          )}
        </>
      )}
      {busy && <output>处理中…</output>}
      {error && <p role="alert">{error}</p>}
    </details>
  );
}

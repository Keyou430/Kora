import { useLayoutEffect, useRef, type ReactNode } from "react";
import { OfficeIcon } from "./OfficeIcon";

export function OfficeDialog({ title, children, onDismiss, drawer = false }: Readonly<{
  title: string;
  children: ReactNode;
  onDismiss: () => void;
  drawer?: boolean;
}>) {
  const ref = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    dialog.querySelector<HTMLInputElement>('input[type="search"]')?.focus();
    return () => dialog.close();
  }, []);
  return (
    <dialog className={drawer ? "hx-dialog hx-drawer" : "hx-dialog"} ref={ref}
      aria-label={title}
      onKeyDown={event => {
        // search 输入框默认先清空关键词，统一让 Esc 一次退出当前弹层。
        if (event.key === "Escape" && !event.nativeEvent.isComposing) {
          event.preventDefault();
          onDismiss();
        }
      }}
      onCancel={event => { event.preventDefault(); onDismiss(); }}>
      <div className="hx-title">
        <h2>{title}</h2>
        <button type="button" className="hx-icon-btn" aria-label="关闭" onClick={onDismiss}>
          <OfficeIcon id="close"/>
        </button>
      </div>
      {children}
    </dialog>
  );
}

export function Feedback({ error, reload }: { error: string; reload: () => void }) {
  return error ? (
    <p role="alert">
      {error} <button onClick={reload}>重试</button>
    </p>
  ) : (
    <p>正在加载…</p>
  );
}
export function Pager({
  offset,
  total,
  change,
}: {
  offset: number;
  total: number;
  change: (n: number) => void;
}) {
  if (!offset && total <= 30) return null;
  return (
    <div className="hx-actions">
      <button disabled={!offset} onClick={() => change(offset - 30)}>
        上一页
      </button>
      <span>共 {total} 条</span>
      <button disabled={offset + 30 >= total} onClick={() => change(offset + 30)}>
        下一页
      </button>
    </div>
  );
}

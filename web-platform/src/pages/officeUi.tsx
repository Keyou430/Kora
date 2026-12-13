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

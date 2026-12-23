import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { saveCsv as saveFile } from "./businessTypes";
import type { KnowledgeService } from "../api/services/knowledgeService";
import { asObject, errorStatus, readArray, readNumber, readString, type PageCache } from "./pageUtils";

type KnowledgePageProps = { canWrite: boolean; cache: PageCache; organizationId: number | null; service: KnowledgeService };
type PageStatus = "loading" | "empty" | "error" | "forbidden" | "success";
type Entry = { isOwner: boolean; id: number; title: string; type: string; status: string; updatedAt: string };
type Collection = { id: number; name: string };
function mapEntry(value: unknown, index: number): Entry { const item = asObject(value); return { isOwner: item.access_source === "owner", id: readNumber(item.id, index + 1), title: readString(item.title, readString(item.name, `知识条目 ${index + 1}`)), type: readString(item.type, readString(item.resource_type, "document")), status: readString(item.status, item.archived ? "archived" : "active"), updatedAt: readString(item.updated_at, readString(item.updatedAt)) }; }
function mapCollection(value: unknown, index: number): Collection { const item = asObject(value); return { id: readNumber(item.id, index + 1), name: readString(item.name, `知识目录 ${index + 1}`) }; }
function items(value: unknown) { const item = asObject(value); return Array.isArray(value) ? value : readArray(item.items); }
function messageForError(error: unknown) { return errorStatus(error) === 403 ? "没有知识库访问权限" : "知识库加载失败"; }

export function KnowledgePage({ canWrite, cache, organizationId, service }: KnowledgePageProps) {
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [content, setContent] = useState("");
  const latest = useRef<symbol | null>(null);
  const uploadIntent = useRef<{signature:string;id:string} | null>(null);
  const [entries, setEntries] = useState<Entry[]>([]); const [collections, setCollections] = useState<Collection[]>([]); const [collectionId, setCollectionId] = useState<number | null>(null); const [status, setStatus] = useState<PageStatus>(organizationId === null ? "forbidden" : "loading"); const [errorMessage, setErrorMessage] = useState<string | null>(organizationId === null ? "没有知识库访问权限" : null); const [title, setTitle] = useState(""); const [pending, setPending] = useState<string | null>(null); const [progress, setProgress] = useState<number | null>(null); const fileRef = useRef<HTMLInputElement>(null); const cacheKey = useMemo(() => ["knowledge", "entries", String(page)], [page]);
  const loadEntries = useCallback(async (force = false) => {
    if (organizationId === null) return;
    const request = Symbol();
    latest.current = request;
    setStatus("loading");
    setErrorMessage(null);
    try {
      const cached = force ? undefined : cache.get<{entries:Entry[];total:number}>(organizationId, cacheKey);
      const [payload, directories] = await Promise.all([
        cached ? undefined : service.listEntries({page, page_size:20}), canWrite ? service.listCollections() : undefined,
      ]);
      if (request !== latest.current) return;
      const next = cached?.entries ?? items(payload).map(mapEntry);
      const count = cached?.total ?? readNumber(asObject(payload).total, next.length);
      if (!next.length && page > 1) { setPage(page - 1); return; }
      const folders = items(directories).map(mapCollection);
      if (!cached) cache.set(organizationId, cacheKey, {entries:next,total:count});
      setEntries(next);
      setTotal(count);
      setCollections(folders);
      setCollectionId(current => folders.some(folder => folder.id === current) ? current : folders[0]?.id ?? null);
      setStatus(next.length ? "success" : "empty");
    } catch (error) {
      if (request !== latest.current) return;
      setStatus(errorStatus(error) === 403 ? "forbidden" : "error");
      setErrorMessage(messageForError(error));
      setEntries([]); setCollections([]); setCollectionId(null); setTotal(0);
    }
  }, [cache, cacheKey, canWrite, organizationId, page, service]);
  useEffect(() => {
    const timer = window.setTimeout(() => void loadEntries(), 0);
    return () => { window.clearTimeout(timer); latest.current = null; };
  }, [loadEntries]);

  function added(entry:Entry) {
    if (organizationId !== null) cache.invalidateOrganization(organizationId);
    if (page !== 1) { setPage(1); return; }
    if (!entries.some(row => row.id === entry.id)) setTotal(total + 1);
    setEntries([entry, ...entries.filter(row => row.id !== entry.id)].slice(0,20));
    setStatus("success");
  }
  async function createEntry(event: React.FormEvent) {
    event.preventDefault();
    if (!title.trim() || !content.trim() || pending) return;
    setPending("create"); setErrorMessage(null);
    try {
      const created = await service.createEntry({ title: title.trim(), type: "workflow_result", content: content.trim() });
      added(mapEntry(created, 0));
      setTitle(""); setContent("");
    } catch (error) { setErrorMessage(error instanceof Error ? error.message : "知识条目创建失败"); }
    finally { setPending(null); }
  }
  async function uploadFile(file: File) { if (collectionId === null) { setErrorMessage("请先选择知识目录"); return; } setPending("upload"); setProgress(0); setErrorMessage(null); try { const form = new FormData();
    const signature = JSON.stringify([organizationId, collectionId, file.name, file.size, file.lastModified]);
    if (uploadIntent.current?.signature !== signature) uploadIntent.current = {signature, id: Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, "0")).join("")};
    form.append("upload_id", uploadIntent.current.id);
    form.append("title", file.name); form.append("collection_id", String(collectionId)); form.append("file", file); const created = mapEntry(await service.uploadEntry(form, (loaded, total) => setProgress(total ? Math.round((loaded / total) * 100) : null)), entries.length); uploadIntent.current = null; added(created); } catch (error) { setErrorMessage(error instanceof Error ? error.message : "文件上传失败"); } finally { setPending(null); setProgress(null); if (fileRef.current) fileRef.current.value = ""; } }
  async function archiveEntry(entry: Entry) { setPending(`archive-${entry.id}`); setErrorMessage(null); try { await service.archiveEntry(entry.id); if (organizationId !== null) cache.invalidateOrganization(organizationId);
    if (total > 20 || page > 1) await loadEntries(true);
    else { setEntries(entries.filter(item => item.id !== entry.id)); setTotal(total - 1); setStatus(entries.length > 1 ? "success" : "empty"); } } catch (error) { setErrorMessage(error instanceof Error ? error.message : "知识条目归档失败"); } finally { setPending(null); } }
  async function downloadEntry(entry: Entry) {
    setPending(`download-${entry.id}`);
    setErrorMessage(null);
    try {
      saveFile(await service.downloadEntry(entry.id), entry.title);
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : "文件下载失败");
    } finally {
      setPending(null);
    }
  }

  const busy = organizationId === null || status === "forbidden" || status === "loading" || pending !== null;
  return <main aria-labelledby="knowledge-title" className="page-view knowledge-page">
    <header className="page-header">
      <div><h1 id="knowledge-title">知识库</h1><p>{canWrite ? "管理企业知识条目并上传资料。" : "查看共享知识并下载文件。"}</p></div>
      <button disabled={busy} onClick={() => void loadEntries(true)} type="button">刷新知识库</button>
    </header>
    {errorMessage && <p className="error-message" role="alert">{errorMessage}</p>}
    {status === "loading" && <p>正在加载知识库</p>}
    {status === "empty" && <p>暂无知识条目</p>}
    {canWrite && <section aria-label="创建知识条目" className="hx-stack">
      <form className="hx-form" onSubmit={createEntry}>
        <label htmlFor="knowledge-title-input">条目名称</label>
        <input id="knowledge-title-input" maxLength={255} onChange={event => setTitle(event.currentTarget.value)} value={title} />
        <label>条目正文<textarea rows={3} maxLength={200000} value={content} onChange={event => setContent(event.currentTarget.value)} /></label>
        <button disabled={busy || !title.trim() || !content.trim()} type="submit">创建条目</button>
      </form>
      <div className="hx-actions">
        <label htmlFor="knowledge-collection-input">知识目录</label>
        <select disabled={busy || !collections.length} id="knowledge-collection-input"
          onChange={event => setCollectionId(Number(event.currentTarget.value) || null)} value={collectionId ?? ""}>
          <option value="">请选择知识目录</option>
          {collections.map(collection => <option key={collection.id} value={collection.id}>{collection.name}</option>)}
        </select>
        <label htmlFor="knowledge-file-input">上传文件</label>
        <input disabled={busy || collectionId === null} id="knowledge-file-input"
          onChange={event => { const file = event.currentTarget.files?.[0]; if (file) void uploadFile(file); }}
          ref={fileRef} type="file" />
        {progress !== null && <progress aria-label="上传进度" max="100" value={progress}>{progress}%</progress>}
      </div>
    </section>}
    <section aria-label="知识条目列表">
      {entries.length > 0 && <ul>{entries.map(entry => <li key={entry.id}>
        <article>
          <h2>{entry.title}</h2>
          <p>{entry.type} · {entry.status}</p>
          {entry.updatedAt && <time>{entry.updatedAt}</time>}
          <div className="hx-actions">
            {entry.type === "file" && <button aria-label={`下载 ${entry.title}`} disabled={busy}
              onClick={() => void downloadEntry(entry)} type="button">下载</button>}
            {canWrite && entry.isOwner && <button aria-label={`归档 ${entry.title}`} disabled={busy}
              onClick={() => void archiveEntry(entry)} type="button">归档</button>}
          </div>
        </article>
      </li>)}</ul>}
    </section>
    {total > 20 && <div className="hx-actions">
      <button disabled={page === 1 || busy} onClick={() => setPage(page - 1)}>上一页</button>
      <span>第 {page} 页，共 {total} 条</span>
      <button disabled={page * 20 >= total || busy} onClick={() => setPage(page + 1)}>下一页</button>
    </div>}
  </main>;
}

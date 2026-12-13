import { useState } from 'react'
import { Search, Printer, ArrowLeft, ArrowRight } from 'lucide-react'
declare const CHAPTERS: { title: string; html: string; text: string }[]
export default function Handbook() {
  const [q, setQ] = useState(''),
    [chapter, setChapter] = useState(0)
  const search = (value: string) =>
    CHAPTERS.map((c, i) => ({ ...c, i })).filter((c) =>
      (c.title + c.text).toLowerCase().includes(value.toLowerCase().trim()),
    )
  const found = search(q)
  function filter(value: string) {
    setQ(value)
    const results = search(value)
    if (results.length && !results.some((c) => c.i === chapter)) go(results[0].i)
  }
  const active = found.find((c) => c.i === chapter) ?? found[0]
  const index = found.indexOf(active)
  function go(i: number) {
    setChapter(i)
    window.scrollTo(0, 0)
  }
  return (
    <div className="handbook">
      <nav className="card toc">
        <h2>技术设计详解</h2>
        <p>衡序 · V1.0</p>
        <div className="query">
          <Search size={16} />
          <input value={q} onChange={(e) => filter(e.target.value)} placeholder="搜索技术文档" />
        </div>
        {found.map((c) => (
          <button key={c.i} className={c === active ? 'chosen' : ''} onClick={() => go(c.i)}>
            {c.title}
          </button>
        ))}
      </nav>
      <article className="card">
        {active ? (
          <>
            <div className="between">
              <small>
                技术文档　/　第 {active.i + 1} 章，共 {CHAPTERS.length} 章
              </small>
              <button className="link" onClick={() => window.print()}>
                <Printer size={15} />
                打印本章
              </button>
            </div>
            <h1>{active.title}</h1>
            <section dangerouslySetInnerHTML={{ __html: active.html }} />
            <footer>
              {index > 0 && (
                <button className="secondary" onClick={() => go(found[index - 1].i)}>
                  <ArrowLeft size={16} />
                  上一章
                </button>
              )}
              {index < found.length - 1 && (
                <button className="primary" onClick={() => go(found[index + 1].i)}>
                  下一章
                  <ArrowRight size={16} />
                </button>
              )}
            </footer>
          </>
        ) : (
          <p>没有匹配的章节，请更换关键词。</p>
        )}
      </article>
    </div>
  )
}

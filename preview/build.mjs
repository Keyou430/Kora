import { build } from 'esbuild'
import { marked } from 'marked'
import { readFile, writeFile } from 'node:fs/promises'

const read = (path) => readFile(path, 'utf8')
const handbook = await read('../docs/衡序-技术设计详解.md')
// 只在构建期间解析本仓库的 Markdown。运行时不会把表单内容解析为 HTML。
const chapters = handbook
  .split(/^## /m)
  .slice(1)
  .map((part) => {
    const [title, ...lines] = part.trim().split('\n')
    return { title, html: marked.parse(lines.join('\n')), text: lines.join('\n') }
  })
const result = await build({
  entryPoints: ['src/App.tsx'],
  bundle: true,
  write: false,
  jsx: 'automatic',
  minify: true,
  legalComments: 'inline',
  target: 'es2022',
  define: { CHAPTERS: JSON.stringify(chapters) },
})
const js = result.outputFiles[0].text.replace(/<\/script/gi, '<\\/script')
await writeFile(
  '衡序工作台.html',
  '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>衡序 · 企业智能协同平台</title><style>' +
    (await read('src/style.css')) +
    '</style></head><body><div id="root"></div><script>' +
    js +
    '</script></body></html>',
)
console.log('已内嵌技术文档 ' + chapters.length + ' 章，离线工作台构建完成')

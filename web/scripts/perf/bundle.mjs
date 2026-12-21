// Bundle summary of a built portal: the JavaScript every first visit downloads (entry plus its
// static imports), the total, and the largest chunks. Sizes are raw and gzip in kB.
//   node web/scripts/perf/bundle.mjs [distDir] > result.json
import { readdirSync, readFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { gzipSync } from 'node:zlib'

const dist = resolve(process.argv[2] || new URL('../../dist', import.meta.url).pathname)
const assets = join(dist, 'assets')
const kb = bytes => Math.round(bytes / 102.4) / 10
const size = file => { const body = readFileSync(join(assets, file)); return { raw: body.length, gzip: gzipSync(body, { level: 9 }).length } }
const html = readFileSync(join(dist, 'index.html'), 'utf8')
const entry = html.match(/src="\/assets\/([^"]+\.js)"/)[1]
const css = [...html.matchAll(/href="\/assets\/([^"]+\.css)"/g)].map(match => match[1])

// Follow the static imports of the entry (`from"./x.js"` and bare `import"./x.js"`), not import().
const initial = new Set()
const visit = file => {
  if (initial.has(file)) return
  initial.add(file)
  const code = readFileSync(join(assets, file), 'utf8')
  for (const match of code.matchAll(/(?:from|import)\s*"\.\/([^"]+\.js)"/g)) visit(match[1])
}
visit(entry)

const js = readdirSync(assets).filter(file => file.endsWith('.js')).map(file => ({ file, ...size(file) }))
const sum = (list, key) => kb(list.reduce((total, item) => total + item[key], 0))
const initialJs = js.filter(item => initial.has(item.file))
console.log(JSON.stringify({
  entry: { file: entry, rawKB: kb(size(entry).raw), gzipKB: kb(size(entry).gzip) },
  initialJs: { files: initialJs.length, rawKB: sum(initialJs, 'raw'), gzipKB: sum(initialJs, 'gzip') },
  initialCss: { files: css.length, rawKB: sum(css.map(size), 'raw'), gzipKB: sum(css.map(size), 'gzip') },
  allJs: { files: js.length, rawKB: sum(js, 'raw'), gzipKB: sum(js, 'gzip') },
  largest: js.sort((a, b) => b.raw - a.raw).slice(0, 8).map(item => ({ file: item.file, rawKB: kb(item.raw), gzipKB: kb(item.gzip) })),
}, null, 2))

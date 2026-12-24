// Every static t('...') / message('...') key must exist in the English dictionary, and the
// English text must keep the same {placeholders} as its Turkish key.
import { readdirSync, readFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { build } from 'esbuild'

const src = resolve(dirname(fileURLToPath(import.meta.url)), '..', 'src')
const files = []
const walk = (dir) => {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name)
    if (entry.isDirectory()) walk(path)
    else if (/\.(ts|vue)$/.test(entry.name)) files.push(path)
  }
}
walk(src)

// The dictionaries are exactly the files merged by src/i18n/index.ts.
const index = readFileSync(join(src, 'i18n', 'index.ts'), 'utf8')
const dictionaries = [...index.matchAll(/import \{ (\w+) \} from '(\.[^']+)'/g)]
  .filter(([, name]) => /english$/i.test(name))
  .map(([, name, from]) => ({ name, file: resolve(src, 'i18n', from + '.ts') }))
if (!dictionaries.length) throw new Error('No dictionaries found in src/i18n/index.ts')

const translations = {}
for (const { name, file } of dictionaries) {
  const { outputFiles } = await build({
    entryPoints: [file],
    bundle: true,
    define: { 'import.meta.env.YONT_DEMO': 'true' },
    write: false,
    format: 'esm',
    logLevel: 'silent',
  })
  const code = Buffer.from(outputFiles[0].text).toString('base64')
  const dictionary = (await import('data:text/javascript;base64,' + code))[name]
  for (const [key, text] of Object.entries(dictionary)) translations[key] ??= text
}

const unescapeKey = (text) =>
  text.replace(/\\(u[0-9a-fA-F]{4}|.)/g, (_, c) =>
    c.length > 1 ? String.fromCharCode(parseInt(c.slice(1), 16)) : ({ n: '\n', t: '\t' }[c] ?? c),
  )
const call = /(?<![\w.$])(?:t|message)\(\s*'((?:[^'\\\n]|\\.)*)'\s*[,)]/g
const missing = new Map()
for (const file of files) {
  const text = readFileSync(file, 'utf8')
  for (const [, raw] of text.matchAll(call)) {
    const key = unescapeKey(raw)
    if (!Object.hasOwn(translations, key)) missing.set(key, file.slice(src.length + 1).replaceAll('\\', '/'))
  }
}

const placeholders = (text) =>
  [...text.matchAll(/\{(\w+)\}/g)]
    .map((match) => match[1])
    .sort()
    .join(',')
const mismatched = Object.entries(translations).filter(
  ([key, text]) => placeholders(key) !== placeholders(text),
)

for (const [key, file] of missing)
  console.error('Missing English text: ' + JSON.stringify(key) + ' (' + file + ')')
for (const [key] of mismatched) console.error('Placeholder mismatch: ' + JSON.stringify(key))
if (missing.size || mismatched.length) {
  console.error(missing.size + ' missing, ' + mismatched.length + ' placeholder mismatches.')
  process.exit(1)
}
console.log('i18n parity verified: ' + Object.keys(translations).length + ' English entries.')

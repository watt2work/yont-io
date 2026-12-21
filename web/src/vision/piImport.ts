import { unzipSync } from 'fflate'
import { blank, clamp, maxWidgets, widget, type Design, type Kind, type Widget } from './model'

type Json = Record<string, unknown>
type Source = { card: Widget; path: string }
export type ImportPlan = { design: Design; sources: Source[]; skipped: string[] }
const supported: Record<string, Kind> = {
  trend: 'trend',
  value: 'value',
  gauge: 'gauge',
  radialgauge: 'gauge',
  verticalgauge: 'gauge',
  horizontalgauge: 'gauge',
  radial: 'gauge',
  verticalbulletgraph: 'gauge',
  horizontalbulletgraph: 'gauge',
  text: 'note',
  textbox: 'note',
  statictext: 'note',
}
const limit = 8 * 1024 * 1024
const obj = (v: unknown): Json => (typeof v === 'object' && v !== null && !Array.isArray(v) ? (v as Json) : {})
const string = (v: unknown) => (typeof v === 'string' ? v : '')
const coordinate = (v: unknown, fallback: number) =>
  Number.isFinite(Number.parseFloat(String(v))) ? Number.parseFloat(String(v)) : fallback
function json(bytes: Uint8Array): Json {
  const encoding =
    (bytes[0] === 255 && bytes[1] === 254) || bytes[1] === 0
      ? 'utf-16le'
      : (bytes[0] === 254 && bytes[1] === 255) || bytes[0] === 0
        ? 'utf-16be'
        : 'utf-8'
  return obj(JSON.parse(new TextDecoder(encoding).decode(bytes)))
}
export async function readPI(file: File): Promise<ImportPlan> {
  if (file.size > limit) throw Error('Dosya 8 MB sınırını aşıyor.')
  const bytes = new Uint8Array(await file.arrayBuffer())
  let raw: Json,
    meta: Json = {}
  try {
    if (bytes[0] === 80 && bytes[1] === 75) {
      let total = 0
      const files = unzipSync(bytes, {
        filter: (entry) => {
          if (!/(^|\/)(display|metadata)([._]json)?$/i.test(entry.name)) return false
          total += entry.originalSize
          if (total > limit) throw Error()
          return true
        },
      })
      const entries = Object.entries(files)
      const display = entries.find(([name]) => /(^|\/)display([._]json)?$/i.test(name))
      const metadata = entries.find(([name]) => /(^|\/)metadata([._]json)?$/i.test(name))
      if (!display) throw Error()
      raw = json(display[1])
      if (metadata) meta = json(metadata[1])
    } else raw = json(bytes)
  } catch {
    throw Error('Geçerli bir PI Vision PDIX veya JSON dosyası seçin.')
  }
  const display = raw.Display ? obj(raw.Display) : raw
  if (!Array.isArray(display.Symbols)) throw Error('Dosyada PI Vision sembol listesi bulunamadı.')
  const design = blank()
  design.title = (string(display.Name) || file.name.replace(/\.[^.]+$/, '')).slice(0, 120)
  const labels = raw.Labels ?? meta.Labels ?? display.Labels
  if (Array.isArray(labels))
    design.labels = [
      ...new Set(
        labels
          .map(string)
          .map((v) => v.trim().slice(0, 40))
          .filter(Boolean),
      ),
    ].slice(0, 16)
  const sources: Source[] = [],
    skipped: string[] = []
  const blocks: { card: Widget; left: number; top: number; width: number; height: number }[] = []
  for (const item of display.Symbols) {
    const symbol = obj(item),
      config = obj(symbol.Configuration)
    const type = string(symbol.SymbolType).toLowerCase(),
      kind = supported[type]
    const name = string(symbol.Name) || type || '?'
    if (!Object.hasOwn(supported, type)) {
      skipped.push(name + (type ? ' (' + type + ')' : ''))
      continue
    }
    const paths = Array.isArray(symbol.DataSources) ? symbol.DataSources.map(string).filter(Boolean) : []
    const bindings = kind === 'note' ? [''] : paths.length ? paths : ['']
    for (const [index, path] of bindings.entries()) {
      if (blocks.length >= maxWidgets) throw Error('Bir ekranda en çok 48 bileşen kullanılabilir.')
      const card = widget(kind)
      card.title = (string(config.CustomLabel) || string(config.Title) || name).slice(0, 120)
      if (bindings.length > 1) card.title = card.title.slice(0, 110) + ' · ' + (index + 1)
      if (kind === 'gauge') {
        const scale = obj(config.ValueScaleSettings)
        const min = coordinate(scale.MinValue ?? config.Minimum, 0),
          max = coordinate(scale.MaxValue ?? config.Maximum, 100)
        if (min < max) {
          card.minimum = min
          card.maximum = max
        }
      }
      if (kind === 'note')
        card.text = (
          string(config.Text) ||
          string(config.Contents) ||
          string(config.StaticText) ||
          string(symbol.Text)
        ).slice(0, 2000)
      else sources.push({ card, path })
      const height = Math.max(40, coordinate(config.Height, 140))
      blocks.push({
        card,
        left: Math.max(0, coordinate(config.Left, 0)),
        top: Math.max(0, coordinate(config.Top, 0)) + (index * height) / bindings.length,
        width: Math.max(40, coordinate(config.Width, 220)),
        height: height / bindings.length,
      })
    }
  }
  const width = Math.max(1, ...blocks.map((v) => v.left + v.width))
  for (const { card, left, top, width: w, height } of blocks) {
    card.x = clamp((left / width) * 12, 0, 11)
    card.y = clamp((top / width) * 20, 0, 250)
    card.w = clamp((w / width) * 12, 1, 12 - card.x)
    card.h = clamp((height / width) * 20, 2, 12)
    design.cards.push(card)
  }
  return { design, sources, skipped }
}

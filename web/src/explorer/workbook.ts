import type { Workbook } from 'exceljs'
import type { CharacterRun } from './characterDiff'
import { display, label, type Row } from './model'

type Cell = string | number | boolean | null
type Sheet = {
  name: string
  headers: string[]
  rows: Cell[][]
  fields?: string[]
  hidden?: number[]
  outline?: number[]
}
const tagFields = [
  'site_id',
  'equipment_id',
  'source',
  'name',
  'descriptor',
  'condition',
  'eng_units',
  'comment',
  'instrument_tag',
  'active',
  'revision',
]
const alarmFields = [
  'site_id',
  'equipment_id',
  'name',
  'descriptor',
  'tag_ids',
  'operator',
  'threshold',
  'severity',
  'active',
  'revision',
  'managed',
]
export const importFields = (alarms: boolean) => (alarms ? alarmFields : tagFields)
function addSheet(book: Workbook, sheet: Sheet) {
  const ws = book.addWorksheet(sheet.name.slice(0, 31))
  ws.addRow(sheet.headers)
  if (sheet.outline) {
    ws.properties.outlineProperties = { summaryBelow: false, summaryRight: false }
    ws.properties.outlineLevelRow = 2
  }
  if (sheet.fields) {
    ws.addRow(sheet.fields).hidden = true
  }
  for (const [index, values] of sheet.rows.entries()) {
    const row = ws.addRow(values)
    if (sheet.outline) row.outlineLevel = sheet.outline[index] || 0
  }
  ws.getRow(1).font = { bold: true, color: { argb: 'FFFFFFFF' } }
  ws.getRow(1).fill = { type: 'pattern', pattern: 'solid', fgColor: { argb: 'FF193555' } }
  sheet.headers.forEach((heading, index) => {
    const col = ws.getColumn(index + 1)
    col.width = Math.min(
      54,
      Math.max(
        14,
        heading.length + 3,
        ...sheet.rows.slice(0, 80).map((row) => String(row[index] ?? '').length + 2),
      ),
    )
    col.hidden = sheet.hidden?.includes(index) || false
  })
  ws.views = [{ state: 'frozen', ySplit: sheet.fields ? 2 : 1 }]
  return ws
}

async function downloadWorkbook(book: Workbook, name: string) {
  const bytes = await book.xlsx.writeBuffer()
  const url = URL.createObjectURL(
    new Blob([new Uint8Array(bytes)], {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    }),
  )
  const a = document.createElement('a')
  a.href = url
  a.download = 'yont-io-' + name.toLowerCase().replaceAll(' ', '-') + '.xlsx'
  a.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1500)
}

export async function saveSheet(sheet: Sheet) {
  const { default: ExcelJS } = await import('exceljs')
  const book = new ExcelJS.Workbook()
  addSheet(book, sheet)
  await downloadWorkbook(book, sheet.name)
}

type ComparisonField = { label: string; cells: CharacterRun[][]; values: Cell[] }

export async function saveComparison(headers: string[], fields: ComparisonField[], valuesName: string) {
  const { default: ExcelJS } = await import('exceljs')
  const book = new ExcelJS.Workbook()
  const rows = fields.map((field) => [field.label, ...field.values])
  const ws = addSheet(book, { name: 'Compare', headers, rows })
  // A spreadsheet rich-text run has a font color. Its cell owns the background fill.
  const normalFont = { name: 'Calibri', size: 11, color: { argb: 'FFF3F6FA' } }
  const changedFont = { ...normalFont, bold: true, color: { argb: 'FFFFE477' } }
  for (const [i, field] of fields.entries()) {
    for (const [j, parts] of field.cells.entries()) {
      const cell = ws.getCell(i + 2, j + 2)
      cell.fill = { type: 'pattern', pattern: 'solid', fgColor: { argb: 'FF18283F' } }
      cell.font = normalFont
      cell.value = parts.some((part) => part.changed)
        ? {
            richText: parts.map((part) => ({
              text: part.text,
              font: part.changed ? changedFont : normalFont,
            })),
          }
        : parts.map((part) => part.text).join('') || null
    }
  }
  ws.views = [{ state: 'frozen', xSplit: 2, ySplit: 1 }]
  // Excel stores rich text as strings. Keep the original numbers and booleans available for calculations.
  addSheet(book, { name: valuesName, headers, rows })
  await downloadWorkbook(book, 'Compare')
}
export function excelValue(key: string, value: unknown): Cell {
  if (value == null) return null
  if (['tag_ids', 'input_signals'].includes(key) && Array.isArray(value)) return JSON.stringify(value)
  if (['string', 'boolean', 'number'].includes(typeof value)) return value as Cell
  return display(key, value)
}
export function saveRows(name: string, rows: Row[], visible: string[], mode?: 'tags' | 'alarms') {
  const fields = [...new Set([...visible, ...(mode ? importFields(mode === 'alarms') : [])])]
  return saveSheet({
    name,
    fields,
    headers: fields.map(label),
    hidden: fields.map((_, i) => i).filter((i) => i >= visible.length),
    rows: rows.map((row) => fields.map((field) => excelValue(field, row[field]))),
  })
}
export async function readImport(file: File, alarms: boolean) {
  if (file.size > 16 * 1024 * 1024) throw new Error('Dosya 16 MB sınırını aşıyor.')
  const { default: ExcelJS } = await import('exceljs')
  const wb = new ExcelJS.Workbook()
  await wb.xlsx.load(await file.arrayBuffer())
  const ws = wb.worksheets[0]
  if (!ws || ws.actualRowCount > 10002) throw new Error('Çalışma sayfası boş veya satır sınırını aşıyor.')
  const keyed = ws.getRow(2).hidden === true
  const fields = importFields(alarms)
  const keys = new Map<number, string>()
  ws.getRow(keyed ? 2 : 1).eachCell((cell, col) => {
    const key = cell.text.trim()
    if (fields.includes(key)) keys.set(col, key)
  })
  const present = [...keys.values()]
  if (
    new Set(present).size !== present.length ||
    !(alarms ? ['equipment_id', 'name', 'operator', 'tag_ids'] : ['equipment_id', 'source', 'name']).every(
      (k) => present.includes(k),
    )
  )
    throw new Error('Excel kolonlarını içe aktarma şablonuyla eşleştirin.')
  const result: Record<string, unknown>[] = []
  ws.eachRow((row, n) => {
    if (n <= (keyed ? 2 : 1)) return
    const out: Record<string, unknown> = {}
    for (const [col, key] of keys) {
      const cell = row.getCell(col),
        text = cell.text.trim()
      if (cell.formula) throw new Error('İçe aktarılan alanlarda sabit değer kullanın.')
      if (key === 'severity' && !text) continue
      if (key === 'tag_ids') {
        const ids = text.startsWith('[')
          ? JSON.parse(text)
          : text
              .split(',')
              .map((id) => id.trim())
              .filter(Boolean)
        if (!Array.isArray(ids) || !ids.every((id) => typeof id === 'string'))
          throw new Error('Tag kimliklerini kontrol edin.')
        out[key] = ids
      } else if (['revision', 'threshold'].includes(key)) {
        if (text !== '') {
          if (!Number.isFinite(Number(text))) throw new Error('Sayısal alanları kontrol edin.')
          out[key] = Number(text)
        }
      } else if (['active', 'managed'].includes(key)) {
        if (text !== '') {
          if (!['true', 'false', '1', '0'].includes(text.toLowerCase()))
            throw new Error('Etkinlik alanı TRUE veya FALSE olmalı.')
          out[key] = ['true', '1'].includes(text.toLowerCase())
        }
      } else out[key] = text
    }
    if (!out.name && Object.values(out).some((v) => v != null && v !== ''))
      throw new Error('Her veri satırında ad bulunmalıdır.')
    if (!out.managed && out.name) result.push(out)
  })
  if (!result.length) throw new Error('İçe aktarılabilir kayıt bulunamadı.')
  return result
}

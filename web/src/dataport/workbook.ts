type Cell = string | number | null

export async function workbookBlob(name: string, headers: string[], rows: Cell[][]): Promise<Blob> {
  const { default: ExcelJS } = await import('exceljs')
  const book = new ExcelJS.Workbook()
  const rowsPerSheet = 1_048_575 // Excel's worksheet limit, reserving one row for headings.

  for (let start = 0; start < Math.max(1, rows.length); start += rowsPerSheet) {
    const number = 1 + Math.floor(start / rowsPerSheet)
    const sheet = book.addWorksheet(number === 1 ? name : name + ' ' + number)
    sheet.views = [{ state: 'frozen', ySplit: 1 }]
    const heading = sheet.addRow(headers)
    heading.font = { bold: true, color: { argb: 'FFFFFFFF' } }
    heading.fill = { type: 'pattern', pattern: 'solid', fgColor: { argb: 'FF193555' } }
    const sample = rows.slice(start, start + 80)
    headers.forEach((title, index) => {
      const width = Math.max(14, title.length + 3, ...sample.map(row => String(row[index] ?? '').length + 2))
      sheet.getColumn(index + 1).width = Math.min(width, 54)
    })
    const end = Math.min(start + rowsPerSheet, rows.length)
    for (let i = start; i < end; i++) sheet.addRow(rows[i])
  }

  const bytes = await book.xlsx.writeBuffer()
  return new Blob([new Uint8Array(bytes)], {
    type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
  })
}

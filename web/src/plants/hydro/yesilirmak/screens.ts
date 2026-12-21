import { CanvasTexture, MeshBasicMaterial, MeshStandardMaterial, RepeatWrapping, SRGBColorSpace } from 'three'
import { channels, type Values } from '../model'

/*
 * Control room displays, drawn on canvases from the live unit values: the video wall (a plant mimic with trends
 * and alarms, or the electrical single-line with the camera feeds) and the operator monitors (unit overview,
 * trends, alarm list, plant mimic). ISA-101 style: grey background, colour only for state and alarms.
 * Also the procedural keyboard and acoustic ceiling textures of the control room.
 */
type Draw = (g: CanvasRenderingContext2D, w: number, h: number, v: Values, now: Date) => void
const BG = '#2a3036', PANEL = '#353c43', LINE = '#4a535b', TEXT = '#d8dde0', DIM = '#8e979e', WATER = '#3d8fd6'
const OK = '#3fb56b', WARN = '#e5b33a', ALARM = '#e2483d', ACCENT = '#5fd3c0'
const f = (x: number | null | undefined, d = 1) => x == null || !Number.isFinite(x) ? '—' : x.toFixed(d).replace('.', ',')
const clock = (t: Date) => t.toISOString().slice(11, 19)

function header(g: CanvasRenderingContext2D, w: number, s: number, title: string, now: Date) {
  g.fillStyle = '#1d2227'; g.fillRect(0, 0, w, 30 * s)
  g.fillStyle = ACCENT; g.fillRect(0, 30 * s - 2, w, 2)
  g.font = `600 ${15 * s}px sans-serif`; g.fillStyle = TEXT; g.textBaseline = 'middle'; g.textAlign = 'left'
  g.fillText('YEŞİLIRMAK HES  ·  ' + title, 10 * s, 15 * s)
  g.textAlign = 'right'; g.fillStyle = DIM; g.fillText(clock(now) + ' UTC', w - 10 * s, 15 * s); g.textAlign = 'left'
}
function value(g: CanvasRenderingContext2D, x: number, y: number, s: number, tag: string, v: string, unit: string, color = TEXT) {
  g.fillStyle = '#1b2025'; g.fillRect(x, y, 112 * s, 40 * s); g.strokeStyle = LINE; g.lineWidth = 1; g.strokeRect(x + .5, y + .5, 112 * s, 40 * s)
  g.font = `${10 * s}px monospace`; g.fillStyle = DIM; g.fillText(tag, x + 6 * s, y + 11 * s)
  g.font = `600 ${17 * s}px sans-serif`; g.fillStyle = color; g.fillText(v, x + 6 * s, y + 29 * s)
  g.font = `${11 * s}px sans-serif`; g.fillStyle = DIM; g.fillText(unit, x + 6 * s + g.measureText(v).width + 18 * s, y + 29 * s)
}
function bar(g: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, fraction: number, color: string) {
  g.fillStyle = '#1b2025'; g.fillRect(x, y, w, h)
  g.fillStyle = color; g.fillRect(x, y, w * Math.max(0, Math.min(1, fraction)), h)
  g.strokeStyle = LINE; g.strokeRect(x + .5, y + .5, w, h)
}

/** Trend history of the unit values, one sample per redraw. */
const history: { power: number[]; flow: number[]; temp: number[] } = { power: [], flow: [], temp: [] }
function record(v: Values) {
  for (const [k, x] of [['power', v.active_power], ['flow', v.turbine_flow], ['temp', v.bearing_temperature]] as const) {
    const list = history[k]
    // The first sample stands for the last 15 minutes as well: a gently wandering record round it.
    if (!list.length && x != null) for (let i = 0; i < 179; i++) list.push(x * (1 + .012 * Math.sin(i / 17) + .006 * Math.sin(i / 5.3)))
    list.push(x ?? list.at(-1) ?? 0); if (list.length > 180) list.shift()
  }
}
function trend(g: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, s: number) {
  g.fillStyle = '#1b2025'; g.fillRect(x, y, w, h)
  g.strokeStyle = '#2f363c'; g.lineWidth = 1
  for (let i = 1; i < 6; i++) { g.beginPath(); g.moveTo(x, y + h * i / 6); g.lineTo(x + w, y + h * i / 6); g.stroke() }
  for (let i = 1; i < 10; i++) { g.beginPath(); g.moveTo(x + w * i / 10, y); g.lineTo(x + w * i / 10, y + h); g.stroke() }
  const series: [number[], number, number, string, string][] = [[history.power, 0, 60, '#5fd3c0', 'WT-401 MW'], [history.flow, 0, 80, WATER, 'FT-201 m³/s'], [history.temp, 30, 80, WARN, 'TT-401 °C']]
  series.forEach(([list, lo, hi, color, label], k) => {
    if (list.length > 1) {
      g.strokeStyle = color; g.lineWidth = 2 * s; g.beginPath()
      list.forEach((p, i) => { const px = x + w * (i + 180 - list.length) / 179, py = y + h - h * (p - lo) / (hi - lo); if (i) g.lineTo(px, py); else g.moveTo(px, py) })
      g.stroke()
    }
    g.fillStyle = color; g.font = `${11 * s}px sans-serif`; g.fillText(label, x + 8 * s + k * 110 * s, y + 14 * s)
  })
}
const ALARMS: [string, string, string][] = [
  ['UYARI', 'TT-401', 'Jeneratör yatak sıcaklığı izleniyor'], ['BİLGİ', 'GEN-1', 'Ünite 1 senkron, şebekede'],
  ['BİLGİ', 'SW-154', 'Hat fideri 154 kV kapalı'], ['BİLGİ', 'CW-01', 'Soğutma suyu pompası P1 çalışıyor'],
  ['BİLGİ', 'HPU-1', 'Regülatör yağ basıncı normal'], ['BİLGİ', 'SPW-1', 'Dolusavak kapakları kapalı'],
  ['BİLGİ', 'AUX-1', 'İç ihtiyaç trafosu yükte'], ['BİLGİ', 'BAT-1', 'DC 110 V akü şarjda'],
]
function alarms(g: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, s: number, v: Values, now: Date) {
  g.fillStyle = '#1b2025'; g.fillRect(x, y, w, h)
  const row = 22 * s, hot = (v.bearing_temperature ?? 0) > 62
  g.font = `600 ${11 * s}px sans-serif`; g.fillStyle = DIM
  g.fillText('ZAMAN', x + 8 * s, y + 14 * s); g.fillText('ÖNCELİK', x + 80 * s, y + 14 * s); g.fillText('ETİKET', x + 150 * s, y + 14 * s); g.fillText('AÇIKLAMA', x + 220 * s, y + 14 * s)
  ALARMS.forEach(([level, tag, text], i) => {
    const ty = y + 24 * s + i * row
    if (ty + row > y + h) return
    const urgent = i === 0 && hot, color = urgent ? ALARM : level === 'UYARI' ? WARN : TEXT
    if (urgent && now.getSeconds() % 2) { g.fillStyle = '#4a1f1c'; g.fillRect(x + 2, ty, w - 4, row - 2) }
    const t = new Date(now.getTime() - i * 731000 - 45000)
    g.font = `${11 * s}px monospace`; g.fillStyle = DIM; g.fillText(clock(t), x + 8 * s, ty + 14 * s)
    g.fillStyle = color; g.font = `600 ${11 * s}px sans-serif`; g.fillText(urgent ? 'ALARM' : level, x + 80 * s, ty + 14 * s)
    g.font = `${11 * s}px monospace`; g.fillText(tag, x + 150 * s, ty + 14 * s)
    g.font = `${12 * s}px sans-serif`; g.fillStyle = urgent ? ALARM : TEXT; g.fillText(urgent ? 'Jeneratör yatak sıcaklığı yüksek' : text, x + 220 * s, ty + 14 * s)
  })
}
/** Waterway and unit mimic: reservoir, intake, penstock with the inlet valve, unit, tailwater, transformer, line. */
function mimic(g: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, s: number, v: Values) {
  g.fillStyle = PANEL; g.fillRect(x, y, w, h)
  const running = (v.active_power ?? 0) > .5, flow = v.turbine_flow ?? 0
  const res = { x: x + w * .04, y: y + h * .2, w: w * .2, h: h * .55 }
  g.fillStyle = '#1b2025'; g.fillRect(res.x, res.y, res.w, res.h)
  const level = Math.max(.1, Math.min(.95, ((v.headwater_level ?? 405) - 395) / 20))
  g.fillStyle = WATER; g.fillRect(res.x, res.y + res.h * (1 - level), res.w, res.h * level)
  g.strokeStyle = TEXT; g.lineWidth = 2; g.strokeRect(res.x, res.y, res.w, res.h)
  g.fillStyle = TEXT; g.font = `600 ${13 * s}px sans-serif`; g.fillText('REZERVUAR', res.x + 6 * s, res.y - 8 * s)
  // Penstock down to the unit.
  const py = res.y + res.h * .85, ux = x + w * .62, uy = y + h * .72
  g.strokeStyle = flow > 0 ? WATER : DIM; g.lineWidth = 9 * s; g.lineCap = 'round'
  g.beginPath(); g.moveTo(res.x + res.w, py); g.lineTo(x + w * .36, py); g.lineTo(x + w * .5, uy); g.lineTo(ux - 30 * s, uy); g.stroke()
  g.beginPath(); g.moveTo(ux + 30 * s, uy); g.lineTo(x + w * .8, uy + 20 * s); g.lineTo(x + w * .96, uy + 20 * s); g.stroke()
  // Inlet valve (bow tie): green open, red closed.
  const vx = x + w * .44, vy = py + (uy - py) * .57
  g.fillStyle = flow > 0 ? OK : ALARM
  g.beginPath(); g.moveTo(vx - 12 * s, vy - 12 * s); g.lineTo(vx + 12 * s, vy + 12 * s); g.lineTo(vx + 12 * s, vy - 12 * s); g.lineTo(vx - 12 * s, vy + 12 * s); g.closePath(); g.fill()
  // Unit: turbine and generator circles on a shaft.
  g.lineWidth = 3 * s; g.strokeStyle = running ? OK : DIM; g.fillStyle = '#1b2025'
  for (const [cy, r, label] of [[uy, 30 * s, 'T'], [uy - 90 * s, 34 * s, 'G']] as const) {
    g.beginPath(); g.arc(ux, cy, r, 0, Math.PI * 2); g.fill(); g.stroke()
    g.fillStyle = TEXT; g.font = `700 ${20 * s}px sans-serif`; g.textAlign = 'center'; g.fillText(label, ux, cy + 7 * s); g.textAlign = 'left'; g.fillStyle = '#1b2025'
  }
  g.beginPath(); g.moveTo(ux, uy - 30 * s); g.lineTo(ux, uy - 56 * s); g.stroke()
  // Generator to the step-up transformer and the line.
  const ty = uy - 90 * s
  g.strokeStyle = running ? ACCENT : DIM; g.lineWidth = 3 * s
  g.beginPath(); g.moveTo(ux + 34 * s, ty); g.lineTo(x + w * .8, ty); g.stroke()
  for (const dx of [0, 22 * s]) { g.beginPath(); g.arc(x + w * .8 + 14 * s + dx, ty, 15 * s, 0, Math.PI * 2); g.stroke() }
  g.beginPath(); g.moveTo(x + w * .8 + 51 * s, ty); g.lineTo(x + w * .98, ty); g.stroke()
  g.fillStyle = TEXT; g.font = `${11 * s}px sans-serif`; g.fillText('154 kV', x + w * .9, ty - 10 * s); g.fillText('KUYRUKSUYU', x + w * .82, uy + 42 * s)
  // Live values beside the equipment.
  value(g, res.x, res.y + res.h + 10 * s, s, 'LT-101', f(v.headwater_level, 2), 'm')
  value(g, x + w * .3, py - 56 * s, s, 'PT-201', f(v.penstock_pressure, 2), 'bar')
  value(g, x + w * .3, uy + 14 * s, s, 'FT-201', f(v.turbine_flow), 'm³/s', WATER)
  value(g, ux + 44 * s, ty - 66 * s, s, 'WT-401', f(v.active_power, 2), 'MW', ACCENT)
  value(g, ux + 44 * s, uy - 50 * s, s, 'ZT-301', f(v.guide_vane_position, 0), '%')
  value(g, x + w * .8, uy + 50 * s, s, 'LT-501', f(v.tailwater_level, 2), 'm')
  g.fillStyle = running ? OK : DIM; g.font = `700 ${13 * s}px sans-serif`; g.fillText(running ? '● ÜNİTE 1 ÇALIŞIYOR' : '○ ÜNİTE 1 DURUŞTA', ux - 60 * s, y + 22 * s)
}
/** Unit overview: bar gauges of the main values. */
function overview(g: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, s: number, v: Values) {
  g.fillStyle = PANEL; g.fillRect(x, y, w, h)
  const rows: [string, string, number | null, number, number, string, string][] = [
    ['WT-401', 'Aktif güç', v.active_power, 0, 60, 'MW', ACCENT], ['FT-201', 'Türbin debisi', v.turbine_flow, 0, 80, 'm³/s', WATER],
    ['ZT-301', 'Ayar kanadı', v.guide_vane_position, 0, 100, '%', TEXT], ['DH-201', 'Net düşü', v.net_head, 60, 110, 'm', TEXT],
    ['TT-401', 'Yatak sıcaklığı', v.bearing_temperature, 20, 90, '°C', (v.bearing_temperature ?? 0) > 62 ? ALARM : WARN],
    ['PT-201', 'Cebri boru basıncı', v.penstock_pressure, 0, 12, 'bar', TEXT],
  ]
  const row = (h - 16 * s) / rows.length
  rows.forEach(([tag, name, val, lo, hi, unit, color], i) => {
    const ry = y + 10 * s + i * row
    g.font = `${10 * s}px monospace`; g.fillStyle = DIM; g.fillText(tag, x + 10 * s, ry + 12 * s)
    g.font = `${13 * s}px sans-serif`; g.fillStyle = TEXT; g.fillText(name, x + 70 * s, ry + 12 * s)
    g.font = `600 ${15 * s}px sans-serif`; g.textAlign = 'right'; g.fillText(f(val, 1) + ' ' + unit, x + w - 10 * s, ry + 13 * s); g.textAlign = 'left'
    bar(g, x + 10 * s, ry + 19 * s, w - 20 * s, 8 * s, val == null ? 0 : (val - lo) / (hi - lo), color)
  })
}
/** Electrical single line: generator breaker, step-up transformer, 154 kV busbar and two line bays. */
function singleLine(g: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, s: number, v: Values) {
  g.fillStyle = PANEL; g.fillRect(x, y, w, h)
  const on = (v.active_power ?? 0) > .5, cx = x + w * .35
  g.lineWidth = 3 * s; g.strokeStyle = on ? ACCENT : DIM; g.fillStyle = '#1b2025'
  const breaker = (bx: number, by: number, closed: boolean) => { g.fillStyle = closed ? ALARM : OK; g.fillRect(bx - 11 * s, by - 11 * s, 22 * s, 22 * s) }
  g.beginPath(); g.arc(cx, y + h * .85, 26 * s, 0, Math.PI * 2); g.stroke()
  g.fillStyle = TEXT; g.font = `700 ${18 * s}px sans-serif`; g.textAlign = 'center'; g.fillText('G', cx, y + h * .85 + 6 * s)
  g.beginPath(); g.moveTo(cx, y + h * .85 - 26 * s); g.lineTo(cx, y + h * .25); g.stroke()
  breaker(cx, y + h * .68, on)
  for (const dy of [0, 24 * s]) { g.beginPath(); g.arc(cx, y + h * .48 - dy, 15 * s, 0, Math.PI * 2); g.stroke() }
  breaker(cx, y + h * .32, on)
  g.lineWidth = 6 * s; g.beginPath(); g.moveTo(x + w * .1, y + h * .2); g.lineTo(x + w * .9, y + h * .2); g.stroke()
  g.lineWidth = 3 * s
  for (const [k, lx] of [x + w * .6, x + w * .8].entries()) {
    g.beginPath(); g.moveTo(lx, y + h * .2); g.lineTo(lx, y + h * .6); g.stroke(); breaker(lx, y + h * .36, true)
    g.fillStyle = TEXT; g.font = `${11 * s}px sans-serif`; g.fillText(k ? 'HAT 2' : 'HAT 1', lx, y + h * .66)
    g.fillText(f((v.active_power ?? 0) / 2, 1) + ' MW', lx, y + h * .72)
  }
  g.fillText('154 kV BARA', x + w * .5, y + h * .14); g.fillText('10,5 kV', cx + 52 * s, y + h * .76)
  g.fillText(f(v.active_power, 2) + ' MW', cx + 60 * s, y + h * .6); g.textAlign = 'left'
}
/** A fixed camera on the dam crest: sky, reservoir, crest road and the gate piers, with its overlay. */
function camera(g: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, s: number, now: Date, name: string) {
  const sky = g.createLinearGradient(0, y, 0, y + h * .5); sky.addColorStop(0, '#7d9db3'); sky.addColorStop(1, '#c7d3d6')
  g.fillStyle = sky; g.fillRect(x, y, w, h * .5)
  g.fillStyle = '#5c6e57'; g.beginPath(); g.moveTo(x, y + h * .42); g.lineTo(x + w * .3, y + h * .3); g.lineTo(x + w * .6, y + h * .38); g.lineTo(x + w, y + h * .28); g.lineTo(x + w, y + h * .52); g.lineTo(x, y + h * .52); g.fill()
  g.fillStyle = '#4b7088'; g.fillRect(x, y + h * .5, w, h * .2)
  g.fillStyle = '#b9b6ac'; g.beginPath(); g.moveTo(x, y + h * .7); g.lineTo(x + w, y + h * .66); g.lineTo(x + w, y + h); g.lineTo(x, y + h); g.fill()
  g.fillStyle = '#9e9a90'; for (let k = 0; k < 4; k++) g.fillRect(x + w * (.15 + k * .22), y + h * .42, w * .05, h * .28)
  for (let k = 0; k < 900; k++) { g.fillStyle = `rgba(255,255,255,${Math.random() * .05})`; g.fillRect(x + Math.random() * w, y + Math.random() * h, 2, 2) } // sensor noise
  g.fillStyle = '#0009'; g.fillRect(x, y + h - 22 * s, w, 22 * s)
  g.fillStyle = '#fff'; g.font = `${11 * s}px monospace`; g.fillText(name + '  ' + now.toISOString().slice(0, 10) + ' ' + clock(now), x + 8 * s, y + h - 7 * s)
  g.fillStyle = ALARM; g.beginPath(); g.arc(x + w - 14 * s, y + 14 * s, 5 * s, 0, Math.PI * 2); g.fill()
}

const layouts: Record<string, [number, number, Draw]> = {
  /** Video wall A: mimic on two thirds, trends and alarms on the right. */
  wallA: [1600, 976, (g, w, h, v, now) => {
    g.fillStyle = BG; g.fillRect(0, 0, w, h); header(g, w, 2, 'SANTRAL GENEL GÖRÜNÜM', now)
    mimic(g, 12, 76, w * .64, h - 88, 2, v)
    trend(g, w * .66, 76, w * .33, h * .44, 1.6)
    alarms(g, w * .66, 88 + h * .44, w * .33, h - 100 - h * .44, 1.4, v, now)
  }],
  /** Video wall B: single line, camera feeds and the unit overview. */
  wallB: [1600, 976, (g, w, h, v, now) => {
    g.fillStyle = BG; g.fillRect(0, 0, w, h); header(g, w, 2, 'ELEKTRİK · KAMERALAR', now)
    singleLine(g, 12, 76, w * .5, h - 88, 2, v)
    camera(g, w * .52, 76, w * .23, h * .4, 1.5, now, 'KAM-03 BARAJ KRETİ')
    camera(g, w * .76, 76, w * .23, h * .4, 1.5, now, 'KAM-07 DOLUSAVAK')
    overview(g, w * .52, 90 + h * .4, w * .47, h - 102 - h * .4, 2, v)
  }],
  unit: [640, 360, (g, w, h, v, now) => { g.fillStyle = BG; g.fillRect(0, 0, w, h); header(g, w, 1, 'ÜNİTE 1', now); overview(g, 6, 36, w - 12, h - 42, 1, v) }],
  trend: [640, 360, (g, w, h, v, now) => { g.fillStyle = BG; g.fillRect(0, 0, w, h); header(g, w, 1, 'TREND · 15 dk', now); trend(g, 6, 36, w - 12, h - 42, 1) }],
  alarms: [640, 360, (g, w, h, v, now) => { g.fillStyle = BG; g.fillRect(0, 0, w, h); header(g, w, 1, 'ALARM LİSTESİ', now); alarms(g, 6, 36, w - 12, h - 42, 1, v, now) }],
  mimic: [640, 360, (g, w, h, v, now) => { g.fillStyle = BG; g.fillRect(0, 0, w, h); header(g, w, 1, 'SU YOLU', now); mimic(g, 6, 36, w - 12, h - 42, .8, v) }],
}
export type ScreenKind = keyof typeof layouts

/** The control room displays; `update` redraws them from the live values (about once a second). */
export function controlScreens() {
  const screens = new Map<ScreenKind, { canvas: HTMLCanvasElement; texture: CanvasTexture; material: MeshBasicMaterial }>()
  for (const kind of Object.keys(layouts) as ScreenKind[]) {
    const [w, h] = layouts[kind], canvas = document.createElement('canvas'); canvas.width = w; canvas.height = h
    const texture = new CanvasTexture(canvas); texture.colorSpace = SRGBColorSpace; texture.anisotropy = 4
    // Unlit and outside the tone mapping: a lit display reads as a display, not as a painted panel.
    screens.set(kind, { canvas, texture, material: new MeshBasicMaterial({ map: texture, toneMapped: false, color: '#dcdcdc' }) })
  }
  let last = -Infinity
  function update(values: Values, now = new Date()) {
    if (now.getTime() - last < 1000) return
    last = now.getTime(); record(values); draw(values, now)
  }
  function draw(values: Values, now = new Date()) {
    for (const [kind, s] of screens) {
      const g = s.canvas.getContext('2d'); if (!g) continue
      layouts[kind][2](g, s.canvas.width, s.canvas.height, values, now); s.texture.needsUpdate = true
    }
  }
  const blank = Object.fromEntries(channels.map(k => [k, null])) as Values
  draw({ ...blank, active_power: 38, turbine_flow: 48, guide_vane_position: 62, net_head: 90, bearing_temperature: 56, penstock_pressure: 8.8, headwater_level: 411, tailwater_level: 320.6 } as Values)
  return {
    material: (kind: ScreenKind) => screens.get(kind)!.material,
    update,
    dispose() { for (const s of screens.values()) { s.texture.dispose(); s.material.dispose() } },
  }
}

/** Keyboard top: two blocks of keys with legends' shading, on a dark deck (u along the keyboard, v away). */
export function keyboardMaterial() {
  const c = document.createElement('canvas'); c.width = 512; c.height = 160
  const g = c.getContext('2d')!
  g.fillStyle = '#1f2326'; g.fillRect(0, 0, 512, 160)
  const key = (x: number, y: number, w: number) => {
    g.fillStyle = '#121416'; g.fillRect(x, y + 2, w, 22); g.fillStyle = '#2f3438'; g.fillRect(x, y, w, 21)
    g.fillStyle = '#4a5055'; g.fillRect(x + 4, y + 7, 6, 2)
  }
  const rows = [[14, 0], [14, 0], [13, 1.5], [12, 2.2]]
  rows.forEach(([n, lead], r) => { let x = 8 + lead * 12; for (let i = 0; i < n; i++) { key(x, 10 + r * 28, 24); x += 27 } })
  key(8 + 3 * 27, 122, 7 * 27 - 3) // space bar
  for (let r = 0; r < 4; r++) for (let i = 0; i < 4; i++) key(400 + i * 27, 10 + r * 28, 24) // number pad
  g.fillStyle = '#2bd36b'; g.fillRect(496, 6, 6, 3)
  const map = new CanvasTexture(c); map.colorSpace = SRGBColorSpace; map.anisotropy = 4
  return new MeshStandardMaterial({ map, roughness: .55, metalness: .05 })
}

/** Suspended acoustic ceiling: 600 mm tiles in a white T-bar grid (one texture repeat = 1.2 m, 2 × 2 tiles). */
export function ceilingMaterial() {
  const c = document.createElement('canvas'); c.width = c.height = 256
  const g = c.getContext('2d')!
  g.fillStyle = '#e9e8e2'; g.fillRect(0, 0, 256, 256)
  for (let k = 0; k < 2600; k++) { g.fillStyle = `rgba(90,90,80,${.05 + Math.random() * .1})`; g.fillRect(Math.random() * 256, Math.random() * 256, 1.5, 1.5) } // fissured mineral fibre
  g.fillStyle = '#c9c9c3'; for (const p of [0, 127]) { g.fillRect(p, 0, 3, 256); g.fillRect(0, p, 256, 3) }
  const map = new CanvasTexture(c); map.colorSpace = SRGBColorSpace; map.wrapS = map.wrapT = RepeatWrapping; map.anisotropy = 4
  return new MeshStandardMaterial({ map, roughness: .95, emissive: '#ffffff', emissiveMap: map, emissiveIntensity: .22 })
}

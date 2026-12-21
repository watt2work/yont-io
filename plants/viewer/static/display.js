// Live screens: a node with a `display` bind becomes an HMI page drawn on a canvas from the
// latest samples of its signals. The bind lists them:
//   { effect: 'display', title, state: [equipment, signal], bar: [equipment, signal, full],
//     rows: [[equipment, signal, label, unit, decimals], ...],
//     trend: [equipment, signal, low, high, label, unit],   // the recent history as a line
//     mimic: { nodes: [{ at: [u, v], label, value: [equipment, signal, unit, decimals],
//                        state: [equipment, signal] }], links: [[i, j], ...] } }  // a flow diagram
// The face is mapped flat over the node's local x (or z, with `across: 'z'`) and y (up); `flip`
// mirrors it (a screen that faces -z, or +x). The canvas takes the face's aspect.
import * as THREE from 'three/webgpu'

const STATES = { 0: ['DURUYOR', '#9aa6b2'], 1: ['YOL VERİYOR', '#f2b233'], 2: ['ÇALIŞIYOR', '#41d17a'] }
// A scene may name the unit states its own way (extras `stateNames`, e.g. wind: {1: 'Rüzgâr bekliyor'});
// the colour stays the state's.
export function setStateNames(names) {
  for (const [k, name] of Object.entries(names || {})) STATES[k] = [String(name).toLocaleUpperCase('tr-TR'), (STATES[k] || [0, '#f2b233'])[1]]
}
const REDRAW_MS = 400
// Simulated time of the latest samples (set by nature.js from the stream's clock); wall time without it.
let clock = () => new Date()
export function setClock(fn) { clock = fn }

export function makeDisplay(mesh, bind) {
  const geometry = mesh.geometry.clone()
  geometry.computeBoundingBox()
  const { min, max } = geometry.boundingBox
  const ax = bind.across === 'z' ? 'z' : 'x'
  const canvas = document.createElement('canvas')
  canvas.width = 512
  canvas.height = Math.round(Math.min(640, Math.max(192, 512 * (max.y - min.y) / (max[ax] - min[ax]))))
  const ctx = canvas.getContext('2d')
  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.SRGBColorSpace
  texture.anisotropy = 4

  const pos = geometry.attributes.position
  const uv = new Float32Array(pos.count * 2)
  const across = ax === 'z' ? i => pos.getZ(i) : i => pos.getX(i)
  for (let i = 0; i < pos.count; i++) {
    const u = (across(i) - min[ax]) / (max[ax] - min[ax])
    uv[2 * i] = bind.flip ? 1 - u : u
    uv[2 * i + 1] = (pos.getY(i) - min.y) / (max.y - min.y)
  }
  geometry.setAttribute('uv', new THREE.BufferAttribute(uv, 2))
  mesh.geometry = geometry
  mesh.material = new THREE.MeshBasicMaterial({ map: texture, toneMapped: false })

  const key = (e, s) => e + '|' + s
  const wanted = new Set([...(bind.rows || []).map(r => key(r[0], r[1]))])
  if (bind.state) wanted.add(key(...bind.state))
  if (bind.bar) wanted.add(key(bind.bar[0], bind.bar[1]))
  if (bind.trend) wanted.add(key(bind.trend[0], bind.trend[1]))
  for (const node of bind.mimic?.nodes || []) {
    if (node.value) wanted.add(key(node.value[0], node.value[1]))
    if (node.state) wanted.add(key(...node.state))
  }
  const values = new Map()
  const history = [] // trend samples, oldest first
  const HISTORY = 240
  let dirty = true, last = -Infinity, at = null

  const number = (v, d) => v.toLocaleString('tr-TR', { minimumFractionDigits: d, maximumFractionDigits: d })

  function paint() {
    const W = canvas.width, H = canvas.height
    ctx.fillStyle = '#06101a'
    ctx.fillRect(0, 0, W, H)
    // Header: title and the unit state chip.
    ctx.fillStyle = '#0d2233'
    ctx.fillRect(0, 0, W, 64)
    ctx.fillStyle = '#e8f1f8'
    ctx.font = 'bold 30px system-ui, sans-serif'
    ctx.textBaseline = 'middle'
    ctx.fillText(bind.title || '', 18, 33)
    if (bind.state) {
      const v = values.get(key(...bind.state))
      const [text, colour] = v == null ? ['VERİ YOK', '#5b6773'] : STATES[Math.round(v)] || ['?', '#5b6773']
      ctx.font = 'bold 22px system-ui, sans-serif'
      const w = ctx.measureText(text).width + 28
      ctx.fillStyle = colour
      ctx.beginPath()
      ctx.roundRect(W - w - 14, 16, w, 34, 17)
      ctx.fill()
      ctx.fillStyle = '#06101a'
      ctx.fillText(text, W - w, 34)
    }
    let y = 82
    // Load bar: share of rated output.
    if (bind.bar) {
      const v = values.get(key(bind.bar[0], bind.bar[1]))
      const share = v == null ? 0 : Math.max(0, Math.min(1, v / bind.bar[2]))
      ctx.fillStyle = '#16293a'
      ctx.fillRect(18, y, W - 36, 16)
      ctx.fillStyle = '#41d17a'
      ctx.fillRect(18, y, (W - 36) * share, 16)
      y += 34
    }
    if (bind.mimic) y = mimic(y, bind.trend ? H - 150 : H - 34)
    const trendTop = H - 150
    const rows = bind.rows || []
    const step = Math.min(46, ((bind.trend ? trendTop - 8 : H - 34) - y) / Math.max(rows.length, 1))
    for (const [e, s, label, unit, decimals = 1] of rows) {
      const v = values.get(key(e, s))
      ctx.font = '22px system-ui, sans-serif'
      ctx.fillStyle = '#8ea4b8'
      ctx.fillText(label, 18, y + step / 2)
      ctx.font = 'bold 28px ui-monospace, monospace'
      ctx.fillStyle = v == null ? '#4c5966' : '#f4f8fb'
      const text = v == null ? '—' : number(v, decimals)
      ctx.textAlign = 'right'
      ctx.fillText(text, W - 92, y + step / 2)
      ctx.textAlign = 'left'
      ctx.font = '20px system-ui, sans-serif'
      ctx.fillStyle = '#8ea4b8'
      ctx.fillText(unit, W - 82, y + step / 2)
      ctx.fillStyle = '#122233'
      ctx.fillRect(18, y + step - 2, W - 36, 1)
      y += step
    }
    if (bind.trend) trend(trendTop, H - 40)
    ctx.font = '18px system-ui, sans-serif'
    ctx.fillStyle = '#5e7184'
    ctx.fillText(at ? 'Son veri ' + at.toLocaleTimeString('tr-TR') : 'Veri bekleniyor', 18, H - 18)
    texture.needsUpdate = true
  }

  // The recent history of the trend signal between its low and high marks.
  function trend(top, bottom) {
    const W = canvas.width
    const [, , low, high, label = '', unit = ''] = bind.trend
    const left = 18, right = W - 18
    ctx.fillStyle = '#0a1824'
    ctx.fillRect(left, top, right - left, bottom - top)
    ctx.strokeStyle = '#163044'
    ctx.lineWidth = 1
    for (let k = 1; k < 4; k++) {
      const yy = top + (bottom - top) * k / 4
      ctx.beginPath()
      ctx.moveTo(left, yy)
      ctx.lineTo(right, yy)
      ctx.stroke()
    }
    ctx.font = '17px system-ui, sans-serif'
    ctx.fillStyle = '#8ea4b8'
    ctx.textBaseline = 'top'
    ctx.fillText(`${label}  ${number(high, 0)} ${unit}`, left + 6, top + 4)
    ctx.textBaseline = 'bottom'
    ctx.fillText(number(low, 0), left + 6, bottom - 2)
    ctx.textBaseline = 'middle'
    if (history.length < 2) return
    ctx.strokeStyle = '#41d17a'
    ctx.lineWidth = 2.5
    ctx.beginPath()
    history.forEach((v, i) => {
      const xx = right - (history.length - 1 - i) * (right - left) / (HISTORY - 1)
      const share = Math.max(0, Math.min(1, (v - low) / (high - low)))
      const yy = bottom - 4 - share * (bottom - top - 8)
      if (i) ctx.lineTo(xx, yy)
      else ctx.moveTo(xx, yy)
    })
    ctx.stroke()
  }

  // A flow diagram: boxes with a label and a live value, joined by lines; a box with a state
  // signal is framed in the state colour.
  function mimic(top, bottom) {
    const W = canvas.width
    const { nodes = [], links = [] } = bind.mimic
    const place = n => [18 + n.at[0] * (W - 36), top + n.at[1] * (bottom - top)]
    ctx.strokeStyle = '#2f6f9a'
    ctx.lineWidth = 5
    for (const [i, j] of links) {
      const [x0, y0] = place(nodes[i]), [x1, y1] = place(nodes[j])
      ctx.beginPath()
      ctx.moveTo(x0, y0)
      ctx.lineTo(x0, y1)
      ctx.lineTo(x1, y1)
      ctx.stroke()
    }
    const bw = Math.min(150, (W - 36) / 3.4), bh = 58
    for (const n of nodes) {
      const [x, yy] = place(n)
      const s = n.state ? values.get(key(...n.state)) : null
      ctx.fillStyle = '#0d2233'
      ctx.strokeStyle = s == null ? '#3b5368' : (STATES[Math.round(s)] || [0, '#5b6773'])[1]
      ctx.lineWidth = 3
      ctx.beginPath()
      ctx.roundRect(x - bw / 2, yy - bh / 2, bw, bh, 8)
      ctx.fill()
      ctx.stroke()
      ctx.textAlign = 'center'
      ctx.font = '17px system-ui, sans-serif'
      ctx.fillStyle = '#8ea4b8'
      ctx.fillText(n.label, x, yy - 13)
      if (n.value) {
        const [e, sig, unit = '', decimals = 1] = n.value
        const v = values.get(key(e, sig))
        ctx.font = 'bold 21px ui-monospace, monospace'
        ctx.fillStyle = v == null ? '#4c5966' : '#f4f8fb'
        ctx.fillText(v == null ? '—' : number(v, decimals) + ' ' + unit, x, yy + 13)
      }
      ctx.textAlign = 'left'
    }
    return bottom
  }

  return {
    mesh,
    take(equipment, signal, value) {
      const k = key(equipment, signal)
      if (!wanted.has(k)) return
      values.set(k, value)
      if (bind.trend && k === key(bind.trend[0], bind.trend[1])) {
        history.push(value)
        if (history.length > HISTORY) history.shift()
      }
      at = clock()
      dirty = true
    },
    draw(now) {
      if (!dirty || now - last < REDRAW_MS) return
      dirty = false
      last = now
      paint()
    },
  }
}

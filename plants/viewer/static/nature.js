// Nature in the viewer: the simulator's weather on a card, rain or snow round the camera on the
// site, and haze that thickens while it rains. What the card shows depends on the plant, known
// from the first samples: a hydro plant (intake-1) shows its river, a wind farm (wtg-*) its wind.
//
// The /live stream sends a `clock` event with simulated time and speed before each batch. The
// card's buttons change the speed for every open stream (POST /live/speed) or restart the stream
// at the start of another month (/live?start=), so a melt season or a storm can be watched in
// minutes. Nature itself (plants/hes/hydrology.py) does not depend on the step, only the
// machines' fast transients are coarser at high speed.
import * as THREE from 'three/webgpu'
import { setClock } from './display.js'

const SPEEDS = [[1, '1×', 'Gerçek zaman'], [60, '1 dk/sn', 'Saniyede bir dakika'], [600, '10 dk/sn', 'Saniyede on dakika'], [3600, '1 sa/sn', 'Saniyede bir saat']]
const MONTHS = ['Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık']
const COMPASS = ['K', 'KD', 'D', 'GD', 'G', 'GB', 'B', 'KB']
const signal = (e, s) => raw => raw.get(e + '|' + s)
// Every turbine's latest value of one signal (raw: latest sample per 'equipment|signal').
function turbines(raw, name) {
  const out = []
  for (const [key, v] of raw) if (key.startsWith('wtg-') && key.endsWith('|' + name)) out.push(v)
  return out
}
const mean = values => (values.length ? values.reduce((a, b) => a + b, 0) / values.length : null)
function meanDirection(values) { // degrees, averaged on the circle
  if (!values.length) return null
  let x = 0, y = 0
  for (const d of values) { x += Math.cos((d * Math.PI) / 180); y += Math.sin((d * Math.PI) / 180) }
  return ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360
}

// Per plant: rows [id for state(), label, unit, digits, value(raw), text(value, raw)?], the trend
// line [legend, value(raw), least top], and the precipitation and outdoor air for rain and snow.
const PLANTS = {
  hydro: {
    rows: [
      ['ambient-1.outdoor_air_temperature', 'Dış hava', '°C', 1, signal('ambient-1', 'outdoor_air_temperature')],
      ['ambient-1.precipitation', 'Yağış', 'mm/sa', 1, signal('ambient-1', 'precipitation')],
      ['intake-1.river_flow', 'Nehir debisi', 'm³/s', 1, signal('intake-1', 'river_flow')],
      ['intake-1.water_temperature', 'Su sıcaklığı', '°C', 1, signal('intake-1', 'water_temperature')],
      ['intake-1.spill_flow', 'Savaktan aşan', 'm³/s', 1, signal('intake-1', 'spill_flow')],
      ['ambient-1.air_temperature', 'Makine salonu', '°C', 1, signal('ambient-1', 'air_temperature')],
      ['meter-1.active_power', 'Şebekeye güç', 'MW', 1, signal('meter-1', 'active_power')],
    ],
    line: ['Nehir', signal('intake-1', 'river_flow'), 10],
    aria: 'Son günler: nehir debisi, güç ve yağış',
    rain: signal('ambient-1', 'precipitation'),
    outdoor: signal('ambient-1', 'outdoor_air_temperature'),
  },
  wind: {
    rows: [
      ['wind_speed', 'Rüzgâr hızı', 'm/s', 1, raw => mean(turbines(raw, 'wind_speed'))],
      ['wind_direction', 'Rüzgâr yönü', '°', 0, raw => meanDirection(turbines(raw, 'wind_direction')),
        v => `${COMPASS[Math.round(v / 45) % 8]} ${number(v, 0)}`],
      ['ambient-1.air_temperature', 'Dış hava', '°C', 1, signal('ambient-1', 'air_temperature')],
      ['producing', 'Üreten türbin', '', 0, raw => turbines(raw, 'active_power').filter(v => v > 0.01).length,
        (v, raw) => `${v} / ${turbines(raw, 'active_power').length}`],
      ['meter-1.active_power', 'Şebekeye güç', 'MW', 1, signal('meter-1', 'active_power')],
    ],
    line: ['Rüzgâr', raw => mean(turbines(raw, 'wind_speed')), 12],
    aria: 'Son günler: rüzgâr hızı ve güç',
    rain: () => 0,
    outdoor: signal('ambient-1', 'air_temperature'),
  },
}
const HISTORY = 720 // trend points (one per clock event)
const DROPS = 4000 // rain streaks at most; snowflakes the same
const BOX = 60 // m: half-size of the box of rain round the camera

const number = (v, d) => v.toLocaleString('tr-TR', { minimumFractionDigits: d, maximumFractionDigits: d })

export function makeNature({ root, scene, camera, haze, hazeRange, outdoors, apply }) {
  // --- Card ------------------------------------------------------------------------------
  root.innerHTML = `
    <header><strong>Doğa</strong><span class="when">—</span><button class="icon ghost fold" aria-label="Daralt" title="Daralt">–</button></header>
    <div class="body">
      <div class="seg speed" role="group" aria-label="Simülasyon hızı">${SPEEDS.map(([s, t, title]) => `<button data-speed="${s}" title="${title}" aria-pressed="${s === 1}">${t}</button>`).join('')}</div>
      <label class="start">Başlangıç <select><option value="">Bugün</option>${MONTHS.map((m, i) => `<option value="${i + 1}">1 ${m}</option>`).join('')}</select></label>
      <dl></dl>
      <canvas width="560" height="150"></canvas>
      <p class="legend"></p>
    </div>`
  const when = root.querySelector('.when')
  const canvas = root.querySelector('canvas')
  let plant = null, cells = [] // the plant's profile and value cells, once the first samples tell which
  function setPlant(kind) {
    plant = PLANTS[kind]
    root.dataset.plant = kind
    root.querySelector('dl').innerHTML = plant.rows.map(([id, label, unit]) => `<dt>${label}</dt><dd data-id="${id}">—<small>${unit}</small></dd>`).join('')
    cells = [...root.querySelectorAll('dd')]
    canvas.setAttribute('aria-label', plant.aria)
    root.querySelector('.legend').innerHTML = `<i class="flow"></i>${plant.line[0]} <i class="power"></i>Güç` + (kind === 'hydro' ? ' <i class="rain"></i>Yağış' : '')
  }
  const ctx = canvas.getContext('2d')
  root.querySelector('.fold').addEventListener('click', () => {
    const folded = root.classList.toggle('folded')
    root.querySelector('.fold').textContent = folded ? '+' : '–'
  })
  const speedButtons = [...root.querySelectorAll('[data-speed]')]
  const showSpeed = speed => { for (const b of speedButtons) b.setAttribute('aria-pressed', String(Number(b.dataset.speed) === speed)) }
  for (const b of speedButtons) {
    b.addEventListener('click', async () => {
      const speed = Number(b.dataset.speed)
      showSpeed(speed)
      await fetch('/live/speed', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ speed }) }).catch(() => null)
    })
  }

  const raw = new Map() // latest value per 'equipment|signal'
  const history = [] // [t, line, power, rain]
  let simTime = null, dirty = true, lastPaint = 0
  setClock(() => simTime ?? new Date())
  const rainNow = () => (plant ? plant.rain(raw) ?? 0 : 0)
  const outdoorNow = () => (plant ? plant.outdoor(raw) ?? 10 : 10)

  function take(e, s, v) {
    if (typeof v !== 'number') return
    if (!plant) {
      const kind = e.startsWith('wtg-') ? 'wind' : e.startsWith('intake-') ? 'hydro' : null
      if (kind) setPlant(kind)
    }
    raw.set(e + '|' + s, v)
    dirty = true
  }

  function onClock(t, speed) {
    simTime = new Date(t * 1000)
    showSpeed(speed)
    const line = plant?.line[1](raw)
    if (line != null) {
      history.push([t, line, raw.get('meter-1|active_power') ?? 0, rainNow()])
      if (history.length > HISTORY) history.shift()
    }
    dirty = true
  }

  function paint() {
    when.textContent = simTime ? simTime.toLocaleString('tr-TR', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—'
    if (!plant) return
    plant.rows.forEach(([, , , digits, value, text], i) => {
      const v = value(raw)
      cells[i].firstChild.textContent = v == null ? '—' : text ? text(v, raw) : number(v, digits)
    })
    const rainCell = cells[plant.rows.findIndex(r => r[0] === 'ambient-1.precipitation')]
    if (rainCell) rainCell.previousElementSibling.textContent = rainNow() > 0.05 && outdoorNow() < 1.5 ? 'Kar' : 'Yağış'
    // Trend: river (blue) and power (green) share the height, rain hangs from the top.
    const W = canvas.width, H = canvas.height
    ctx.clearRect(0, 0, W, H)
    ctx.fillStyle = 'rgba(255,255,255,.04)'
    ctx.fillRect(0, 0, W, H)
    if (history.length > 1) {
      const t0 = history[0][0], span = Math.max(1, history.at(-1)[0] - t0)
      const x = t => ((t - t0) / span) * (W - 2) + 1
      const top = Math.max(plant.line[2], ...history.map(h => h[1]))
      const ptop = Math.max(1, ...history.map(h => h[2]))
      ctx.fillStyle = 'rgba(131, 182, 255, .55)'
      for (const [t, , , r] of history) if (r > 0.02) ctx.fillRect(x(t), 0, Math.max(1.5, W / HISTORY), Math.min(H * 0.5, r * 12))
      const line = (index, scale, colour) => {
        ctx.beginPath()
        history.forEach((h, i) => { const y = H - 4 - (h[index] / scale) * (H - 14); i ? ctx.lineTo(x(h[0]), y) : ctx.moveTo(x(h[0]), y) })
        ctx.strokeStyle = colour
        ctx.lineWidth = 3
        ctx.stroke()
      }
      line(2, ptop * 1.05, '#4ade80')
      line(1, top * 1.05, '#3b9cf6')
      ctx.fillStyle = '#a9b9d2'
      ctx.font = '22px DM Sans, system-ui, sans-serif'
      const days = span / 86400
      ctx.fillText(days >= 1 ? `son ${number(days, 1)} gün` : `son ${number(span / 3600, 1)} saat`, 8, H - 10)
    }
  }

  // --- Stream ------------------------------------------------------------------------------
  let source = null
  function listen(site, start = '') {
    source?.close()
    history.length = 0
    raw.clear()
    const query = new URLSearchParams({ site })
    if (start) query.set('start', start)
    source = new EventSource('/live?' + query)
    source.addEventListener('clock', event => { const { t, speed } = JSON.parse(event.data); onClock(t, speed) })
    source.onmessage = event => {
      for (const { e, s, v, u } of JSON.parse(event.data)) {
        take(e, s, v)
        apply(e, s, v, u)
      }
    }
    source.onerror = () => { source.close(); when.textContent = 'akış kapandı' }
    root.hidden = false
    return source
  }
  let site = null
  root.querySelector('select').addEventListener('change', event => {
    const month = event.target.value
    const year = new Date().getFullYear()
    listen(site, month ? `${year}-${String(month).padStart(2, '0')}-01` : '')
  })

  // --- Rain and snow round the camera --------------------------------------------------------
  const positions = new Float32Array(DROPS * 6)
  const drops = new Float32Array(DROPS * 3) // x, y, z in the box
  for (let i = 0; i < DROPS * 3; i++) drops[i] = (Math.random() * 2 - 1) * BOX
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3).setUsage(THREE.DynamicDrawUsage))
  const material = new THREE.LineBasicMaterial({ color: '#c9d5e2', transparent: true, opacity: 0.5, depthWrite: false })
  const streaks = new THREE.LineSegments(geometry, material)
  streaks.frustumCulled = false
  streaks.visible = false
  streaks.renderOrder = 4
  scene.add(streaks)
  const baseHaze = haze.value.clone(), baseRange = hazeRange.value
  const wetHaze = new THREE.Color('#8e9aa6')
  let wet = 0 // smoothed rain strength 0..1 for the haze
  let phase = 0

  function update(dt) {
    if (!site) return
    const now_ = performance.now()
    if (dirty && now_ - lastPaint > 250) { paint(); dirty = false; lastPaint = now_ }
    if (!outdoors()) return
    const rain = rainNow()
    const snow = outdoorNow() < 1.5
    wet += (Math.min(1, rain / 3) - wet) * Math.min(1, dt * 0.5)
    hazeRange.value = baseRange * (1 - 0.85 * wet)
    haze.value.copy(baseHaze).lerp(wetHaze, 0.7 * wet)
    const count = rain > 0.05 ? Math.round(DROPS * Math.min(1, 0.12 + rain / 4)) : 0
    streaks.visible = count > 0
    if (!count) return
    streaks.position.copy(camera.position)
    const fall = (snow ? 1.3 : 9) * dt, length = snow ? 0.08 : 0.9
    material.color.set(snow ? '#f4f7fb' : '#c9d5e2')
    material.opacity = snow ? 0.9 : 0.45
    phase += dt
    for (let i = 0; i < count; i++) {
      const j = 3 * i
      let y = drops[j + 1] - fall
      if (y < -BOX) y += 2 * BOX
      drops[j + 1] = y
      const drift = snow ? 0.4 * Math.sin(phase * 0.8 + i) : 0.12
      const x = drops[j] + drift * (snow ? 1 : (y + BOX) / (2 * BOX))
      const k = 6 * i
      positions[k] = x; positions[k + 1] = y; positions[k + 2] = drops[j + 2]
      positions[k + 3] = x - (snow ? 0.05 : 0.08); positions[k + 4] = y + length; positions[k + 5] = drops[j + 2]
    }
    geometry.setDrawRange(0, count * 2)
    geometry.attributes.position.needsUpdate = true
  }

  return {
    listen(name) { site = name; return listen(name) },
    update,
    state: () => ({ time: simTime?.toISOString() ?? null, plant: plant ? root.dataset.plant : null, ...Object.fromEntries((plant?.rows ?? []).map(([id, , , , value]) => [id, value(raw) ?? null])) }),
  }
}

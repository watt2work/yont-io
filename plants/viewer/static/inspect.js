// Selection and inspection. Any part is selectable: a click picks the mesh under the pointer
// and selects every mesh of the same part (node extras `part`, within its `assembly`), or of the
// same equipment when the part has no name. The camera flies to frame it and the panel shows
// what it is and its live values.
//
// "İncele" isolates the part's assembly (or the part alone) on a plain backdrop with the camera
// limits off; there the parts can be pulled apart along their `explode` offsets (metres, scene
// axes), the `shell` parts turned see-through, and the assembly cut by a plane that follows the
// view (upright, or square to the line of sight). The panel shows the parts as a tree from the
// node extras `path` (assembly → subassembly → part): open, close, show or hide any branch, click
// one to select all of it. Name tags follow the parts as they come apart.
//
// Every part has a stable id: extras `id` when the scene gives one, else `<assembly>/<slug of
// the part name>`. The command API (api.js) addresses parts and branches by these ids.
import * as THREE from 'three/webgpu'
import { CSS2DObject } from 'three/addons/renderers/CSS2DRenderer.js'

const HIGHLIGHT = new THREE.Color('#2f6fd0')
const FLY_MS = 700
const SIGNALS = {
  unit_state: 'Durum', active_power: 'Aktif güç', guide_vane_opening: 'Ayar kanadı açıklığı', flow: 'Debi',
  net_head: 'Net düşü', bearing_temperature: 'Yatak sıcaklığı', bearing_vibration: 'Yatak titreşimi',
  stator_temperature: 'Stator sıcaklığı', water_level: 'Su seviyesi', environmental_flow: 'Can suyu',
  spill_flow: 'Savaklanan debi', river_flow: 'Nehir debisi', rack_differential: 'Izgara fark seviyesi',
  rack_cleaner_state: 'Izgara temizleyici', air_temperature: 'Hava sıcaklığı',
  wind_speed: 'Rüzgâr hızı', wind_direction: 'Rüzgâr yönü', nacelle_position: 'Nasel yönü', rotor_speed: 'Rotor hızı',
  pitch_angle: 'Kanat açısı', gearbox_oil_temperature: 'Dişli kutusu yağ sıcaklığı',
  generator_bearing_temperature: 'Jeneratör yatak sıcaklığı', drivetrain_acceleration: 'Güç aktarma titreşimi',
} // a scene adds or overrides labels with extras.signalNames (see setSignalNames)
const STATES = { 0: 'Duruyor', 1: 'Yol veriyor', 2: 'Çalışıyor' }
const ease = t => (t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2)
const TR = { ç: 'c', ğ: 'g', ı: 'i', ö: 'o', ş: 's', ü: 'u', â: 'a', î: 'i', û: 'u' }
export const slug = text => text.toLocaleLowerCase('tr-TR').replace(/[çğıöşüâîû]/g, c => TR[c]).replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')
const EYE = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4"><path d="M1.5 8S4 3.5 8 3.5 14.5 8 14.5 8 12 12.5 8 12.5 1.5 8 1.5 8z"/><circle cx="8" cy="8" r="2"/></svg>'
const EYE_OFF = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4"><path d="M2.5 2.5l11 11M6.6 4C7 3.7 7.5 3.5 8 3.5 12 3.5 14.5 8 14.5 8s-.6 1.1-1.7 2.3M10.6 11.8c-.8.4-1.7.7-2.6.7C4 12.5 1.5 8 1.5 8s.9-1.6 2.5-3"/></svg>'
const CARET = '<svg viewBox="0 0 12 12" fill="currentColor"><path d="M4 2.5 8 6 4 9.5z"/></svg>'

export function makeInspector({ scene, camera, controls, dom, names, place, latest, setInspecting, hideOverlays, aim }) {
  const raycaster = new THREE.Raycaster()
  const pointer = new THREE.Vector2()
  let meshes = [] // every selectable mesh, filled by index()
  let selection = [] // meshes of the selected part (or branch)
  let selectedKey = null // 'assembly|part', 'eq|<equipment>' or 'branch|<path>'
  let flight = null // { from: [pos, target], to: [pos, target], start }
  let inspect = null // { set, hidden, saved, explode: { now, goal }, section, cut, tags, off, open }
  const short = id => (names[id] || id || '').split(' · ')[0]

  const keyOf = m => {
    const u = m.userData
    if (u.part) return (u.assembly || '') + '|' + u.part
    return u.equipmentId ? 'eq|' + u.equipmentId : null
  }

  // Path in the part tree; a scene without `path` extras gets assembly → equipment → part.
  function pathOf(u) {
    if (Array.isArray(u.path) && u.path.length) return u.path
    const out = []
    if (u.assembly) out.push(names[u.assembly] || u.assembly)
    if (u.equipmentId && u.equipmentId !== u.assembly) out.push(short(u.equipmentId))
    out.push(u.part || short(u.equipmentId))
    return out.filter((name, k) => k === 0 || name !== out[k - 1])
  }
  const idOf = u => u.id || (u.part ? `${u.assembly || u.equipmentId || 'scene'}/${slug(u.part)}` : u.equipmentId)

  function index(root) {
    root.traverse(o => {
      if (!o.isMesh || !keyOf(o) || o.userData.role === 'terrain') return
      o.userData.treePath = pathOf(o.userData)
      o.userData.partId = idOf(o.userData)
      if (o.userData.enclosed) o.visible = false // inside a housing or under the floor: drawn in inspection only
      meshes.push(o)
    })
  }

  // A material of its own, so tinting one part leaves the parts that shared it alone.
  function own(mesh) {
    if (mesh.userData.ownMaterial) return mesh.material
    mesh.material = mesh.material.clone()
    mesh.userData.ownMaterial = true
    return mesh.material
  }

  function tint(on) {
    // Inspecting the selection alone needs no marker; a part inside an inspected assembly does
    // (nor does a whole equipment or branch: tinting most of the assembly hides what is what).
    if (on && inspect && new Set(selection.map(keyOf)).size > 1) on = false
    for (const mesh of selection) {
      if (!mesh.material.emissive || mesh.material.isMeshBasicMaterial) continue
      const m = own(mesh)
      if (on) {
        mesh.userData.emissive ??= m.emissive.clone()
        m.emissive.copy(HIGHLIGHT).multiplyScalar(0.55)
      } else if (mesh.userData.emissive) m.emissive.copy(mesh.userData.emissive)
    }
  }

  function boxOf(list) {
    const box = new THREE.Box3()
    for (const mesh of list) if (mesh.visible) box.expandByObject(mesh)
    return box
  }

  function flyTo(list, margin = 1.25) {
    const box = boxOf(list)
    if (box.isEmpty()) return
    const sphere = box.getBoundingSphere(new THREE.Sphere())
    const own = inspect ? null : aim?.(sphere) // the viewer may frame it its own way (a tight room)
    if (own) { flyBetween(own.position, own.target); return }
    const half = THREE.MathUtils.degToRad(camera.fov / 2) * Math.min(1, camera.aspect)
    const distance = Math.max(sphere.radius / Math.sin(half) * margin, controls.minDistance * 1.05)
    const away = camera.position.clone().sub(controls.target).normalize()
    if (away.y < 0.15) { away.y = 0.35; away.normalize() } // a little from above reads best
    flyBetween(sphere.center.clone().addScaledVector(away, distance), sphere.center)
  }

  function flyBetween(position, target) {
    flight = { from: [camera.position.clone(), controls.target.clone()], to: [position, target.clone()], start: performance.now() }
  }

  const under = (m, prefix) => prefix.every((name, k) => m.userData.treePath[k] === name)

  function select(key, { fly = true } = {}) {
    tint(false)
    selectedKey = key
    if (!key) selection = []
    else if (key.startsWith('eq|')) selection = meshes.filter(m => m.userData.equipmentId === key.slice(3)) // a label picks its equipment
    else if (key.startsWith('branch|')) {
      const prefix = JSON.parse(key.slice(7))
      selection = (inspect ? inspect.set : meshes).filter(m => under(m, prefix))
    } else selection = meshes.filter(m => keyOf(m) === key)
    if (!selection.length) selectedKey = null
    if (inspect && selectedKey) for (const k of ancestors()) inspect.open.add(k) // reveal it in the tree
    tint(true)
    panel()
    if (selectedKey && fly) flyTo(selection)
    window.dispatchEvent(new CustomEvent('viewer:select', { detail: selection[0]?.userData.equipmentId ?? null }))
  }

  function ancestors() {
    const path = selectedKey?.startsWith('branch|') ? JSON.parse(selectedKey.slice(7)) : selection[0]?.userData.treePath || []
    return path.slice(0, -1).map((_, k) => JSON.stringify(path.slice(0, k + 1)))
  }

  function selectEquipment(id) { select(id ? 'eq|' + id : null) }

  // An id names a part, a branch (its path as slugs joined by '/', as `tree` lists) or an equipment.
  function selectId(id, options) {
    if (!id) { select(null, options); return true }
    const part = meshes.find(m => m.userData.partId === id)
    if (part) { select(keyOf(part), options); return true }
    const branch = branches().find(b => b.id === id)
    if (branch) { select('branch|' + JSON.stringify(branch.path), options); return true }
    if (meshes.some(m => m.userData.equipmentId === id)) { select('eq|' + id, options); return true }
    return false
  }

  function pick(event) {
    const rect = dom.getBoundingClientRect()
    pointer.set(((event.clientX - rect.left) / rect.width) * 2 - 1, -((event.clientY - rect.top) / rect.height) * 2 + 1)
    raycaster.setFromCamera(pointer, camera)
    const hits = raycaster.intersectObjects(meshes.filter(m => m.visible), false)
    const hit = inspect?.cut.on ? hits.find(h => inspect.cut.plane.distanceToPoint(h.point) >= 0) : hits[0] // not what the cut took away
    const key = hit ? keyOf(hit.object) : null
    if (inspect && !key) return // a click past the parts keeps the inspection
    select(key === selectedKey ? null : key)
  }

  // -- inspection -------------------------------------------------------------------------
  function enter() {
    if (!selection.length || inspect) return
    const first = selection[0].userData
    const set = first.assembly ? meshes.filter(m => m.userData.assembly === first.assembly) : selection.slice()
    const keep = new Set(set)
    for (const m of set) m.visible = true
    const hidden = []
    scene.traverse(o => {
      if (!o.isMesh || keep.has(o) || !o.visible) return
      o.visible = false
      o.userData.isolated = true
      hidden.push(o)
    })
    // The inspected parts go into a clipping group (WebGPU clips per group, not per material);
    // attach keeps where they are, and they go back to their own parents on leave.
    const clip = new THREE.ClippingGroup()
    clip.enabled = false
    const plane = new THREE.Plane()
    clip.clippingPlanes = [plane]
    scene.add(clip)
    const parents = new Map()
    for (const m of set) { parents.set(m, m.parent); clip.attach(m); m.userData.base = m.position.clone() }
    const sphere = boxOf(set).getBoundingSphere(new THREE.Sphere())
    inspect = {
      set, hidden, section: false, tags: partTags(set), off: new Set(), clip, parents, sphere,
      open: new Set(), // tree branches shown open (JSON paths)
      cut: { on: false, mode: 'vertical', offset: 0, plane },
      explode: { now: 0, goal: 0 },
      saved: { position: camera.position.clone(), target: controls.target.clone(), minDistance: controls.minDistance, background: scene.background },
    }
    for (const b of branches()) if (b.path.length <= 2) inspect.open.add(JSON.stringify(b.path))
    for (const k of ancestors()) inspect.open.add(k)
    scene.background = new THREE.Color('#0b1426')
    controls.minDistance = 0.3
    tint(false)
    tint(true)
    setInspecting(true)
    hideOverlays(true)
    flyTo(set, 1.3)
    panel()
  }

  function leave() {
    if (!inspect) return
    setExplode(0, true)
    setSection(false)
    setCut({ on: false })
    for (const tag of inspect.tags) tag.anchor.removeFromParent()
    for (const [m, parent] of inspect.parents) parent.attach(m)
    inspect.clip.removeFromParent()
    for (const m of inspect.set) m.visible = !m.userData.enclosed
    for (const o of inspect.hidden) { o.visible = true; o.userData.isolated = false }
    scene.background = inspect.saved.background
    controls.minDistance = inspect.saved.minDistance
    flyBetween(inspect.saved.position, inspect.saved.target)
    flight.onEnd = () => setInspecting(false) // limits back once the camera is home again
    hideOverlays(false)
    inspect = null
    if (selectedKey?.startsWith('branch|')) { select(null); return }
    tint(true)
    panel()
  }

  function setExplode(value, now = false) {
    if (!inspect) return
    inspect.explode.goal = THREE.MathUtils.clamp(value, 0, 1.6)
    if (now) { inspect.explode.now = inspect.explode.goal; applyExplode() }
  }

  function applyExplode() {
    const t = inspect.explode.now
    for (const m of inspect.set) {
      const offset = m.userData.explode
      if (offset) m.position.copy(m.userData.base).add(new THREE.Vector3(...offset).multiplyScalar(t))
    }
    placeTags()
  }

  // One name tag per part, over the part's top; shown once the parts stand apart.
  function partTags(set) {
    const groups = new Map()
    for (const m of set) {
      const key = keyOf(m)
      if (!groups.has(key)) groups.set(key, [])
      groups.get(key).push(m)
    }
    const out = []
    for (const [key, list] of groups) {
      const u = list[0].userData
      const name = u.part || short(u.equipmentId) || key
      const el = document.createElement('button')
      el.className = 'part-tag'
      el.textContent = name
      el.addEventListener('click', () => select(key))
      const anchor = new CSS2DObject(el)
      scene.add(anchor)
      const box = boxOf(list)
      const top = new THREE.Vector3((box.min.x + box.max.x) / 2, box.max.y, (box.min.z + box.max.z) / 2)
      const size = box.getSize(new THREE.Vector3()).length()
      const moves = list.some(m => m.userData.explode?.some(v => v !== 0))
      out.push({ key, name, list, path: u.treePath, id: u.partId, anchor, el, top, base: list[0].position.clone(), rank: (moves ? 100 : 0) + size, room: true })
    }
    return out
  }

  function placeTags() {
    if (!inspect) return
    const show = inspect.explode.now > 0.15
    for (const tag of inspect.tags) {
      tag.anchor.position.copy(tag.top).add(tag.list[0].position).sub(tag.base).add(new THREE.Vector3(0, 0.15, 0))
      tag.anchor.visible = show && tag.room && !inspect.off.has(tag.key)
      tag.el.classList.toggle('active', tag.key === selectedKey)
    }
  }

  // Tags that would overlap on screen give way to the selected part, then to the parts that move
  // apart, then to the bigger ones. Tags of parts the cut took away stay hidden.
  const screen = new THREE.Vector3()
  function declutter() {
    if (!inspect || inspect.explode.now <= 0.15) return
    const rect = dom.getBoundingClientRect()
    const kept = []
    const order = inspect.tags.slice().sort((a, b) => (b.key === selectedKey) - (a.key === selectedKey) || b.rank - a.rank)
    for (const tag of order) {
      screen.copy(tag.anchor.position).project(camera)
      const x = (screen.x + 1) / 2 * rect.width, y = (1 - screen.y) / 2 * rect.height - 12
      const w = tag.name.length * 6.6 + 18, h = 22
      const cut = inspect.cut.on && inspect.cut.plane.distanceToPoint(tag.anchor.position) < 0
      const free = !cut && screen.z < 1 && !inspect.off.has(tag.key) && kept.every(k => Math.abs(k.x - x) > (k.w + w) / 2 + 4 || Math.abs(k.y - y) > h + 2)
      tag.room = free
      if (free) kept.push({ x, y, w })
    }
    placeTags()
  }
  let decluttered = 0

  function setShown(keys, on) {
    if (!inspect) return
    for (const key of keys) on ? inspect.off.delete(key) : inspect.off.add(key)
    const set = new Set(keys)
    for (const m of inspect.set) if (set.has(keyOf(m))) m.visible = on
    placeTags()
    partList()
  }

  // -- part tree --------------------------------------------------------------------------
  // Branches of the inspected set (or of the whole scene), each with the tags (parts) under it.
  function tree(tags) {
    const root = { name: '', path: [], children: new Map(), tags: [] }
    for (const tag of tags) {
      let node = root
      tag.path.forEach((name, k) => {
        if (k === tag.path.length - 1) return
        if (!node.children.has(name)) node.children.set(name, { name, path: tag.path.slice(0, k + 1), children: new Map(), tags: [] })
        node = node.children.get(name)
      })
      node.tags.push(tag)
    }
    return root
  }
  const leaves = node => [...node.tags, ...[...node.children.values()].flatMap(leaves)]

  function branches() {
    const tags = inspect ? inspect.tags : allParts()
    const out = []
    const walk = node => {
      for (const child of node.children.values()) {
        out.push({ id: child.path.map(slug).join('/'), path: child.path, name: child.name, parts: leaves(child).length })
        walk(child)
      }
    }
    walk(tree(tags))
    return out
  }

  // Every part of the scene once (for the API outside an inspection).
  function allParts() {
    const groups = new Map()
    for (const m of meshes) {
      const key = keyOf(m)
      if (!groups.has(key)) groups.set(key, { key, list: [], path: m.userData.treePath, id: m.userData.partId, name: m.userData.part || short(m.userData.equipmentId) })
      groups.get(key).list.push(m)
    }
    return [...groups.values()]
  }

  function partList() {
    const box = el('parts')
    el('tree-box').hidden = !inspect
    if (!inspect) { box.replaceChildren(); return }
    const scroll = box.scrollTop
    const root = tree(inspect.tags)
    el('tree-count').textContent = inspect.tags.length + ' parça'
    const activeBranch = selectedKey?.startsWith('branch|') ? selectedKey.slice(7) : null
    const row = (depth, { name, open, count, keys, active, onSelect, onToggle }) => {
      const div = document.createElement('div')
      div.className = 'row'
      div.style.setProperty('--depth', depth)
      const hidden = keys.filter(k => inspect.off.has(k)).length
      div.classList.toggle('off', hidden === keys.length)
      div.classList.toggle('partial', hidden > 0 && hidden < keys.length)
      div.classList.toggle('active', active)
      if (onToggle) {
        const caret = document.createElement('button')
        caret.className = 'caret'
        caret.innerHTML = CARET
        caret.title = open ? 'Kapat' : 'Aç'
        caret.addEventListener('click', onToggle)
        div.append(caret)
      } else div.append(Object.assign(document.createElement('span'), { className: 'spacer' }))
      const eye = document.createElement('button')
      eye.className = 'eye'
      eye.innerHTML = hidden === keys.length ? EYE_OFF : EYE
      eye.title = hidden ? 'Göster' : 'Gizle'
      eye.addEventListener('click', event => { event.stopPropagation(); setShown(keys, hidden > 0) })
      const label = document.createElement('button')
      label.className = 'name'
      label.textContent = name
      label.title = name
      label.addEventListener('click', onSelect)
      div.append(eye, label)
      if (count) div.append(Object.assign(document.createElement('span'), { className: 'count', textContent: String(count) }))
      return div
    }
    const render = (node, depth) => {
      const out = []
      for (const child of node.children.values()) {
        const key = JSON.stringify(child.path)
        const open = inspect.open.has(key)
        const wrap = document.createElement('div')
        wrap.setAttribute('role', 'treeitem')
        wrap.setAttribute('aria-expanded', String(open))
        const all = leaves(child)
        wrap.append(row(depth, {
          name: child.name, open, count: all.length, keys: all.map(t => t.key), active: activeBranch === key,
          onSelect: () => { if (all.every(t => inspect.off.has(t.key))) setShown(all.map(t => t.key), true); select('branch|' + key) },
          onToggle: () => { open ? inspect.open.delete(key) : inspect.open.add(key); partList() },
        }))
        if (open) {
          const children = document.createElement('div')
          children.className = 'children'
          children.setAttribute('role', 'group')
          children.append(...render(child, depth + 1))
          wrap.append(children)
        }
        out.push(wrap)
      }
      for (const tag of node.tags) {
        const item = document.createElement('div')
        item.setAttribute('role', 'treeitem')
        item.append(row(depth, {
          name: tag.name, keys: [tag.key], active: tag.key === selectedKey,
          onSelect: () => { if (inspect.off.has(tag.key)) setShown([tag.key], true); select(tag.key) },
        }))
        out.push(item)
      }
      return out
    }
    box.replaceChildren(...render(root, 0))
    box.scrollTop = scroll
    const active = box.querySelector('.row.active') // into view inside the tree only, the panel stays put
    if (active) {
      const a = active.getBoundingClientRect(), b = box.getBoundingClientRect()
      if (a.top < b.top) box.scrollTop -= b.top - a.top
      else if (a.bottom > b.bottom) box.scrollTop += a.bottom - b.bottom
    }
  }

  // -- see-through shells and the cut -----------------------------------------------------
  function setSection(on) {
    if (!inspect) return
    inspect.section = on
    for (const m of inspect.set) {
      if (!m.userData.shell) continue
      const mat = own(m)
      mat.userData.solid ??= { transparent: mat.transparent, opacity: mat.opacity, depthWrite: mat.depthWrite }
      const solid = mat.userData.solid
      mat.transparent = on || solid.transparent
      mat.opacity = on ? 0.16 : solid.opacity
      mat.depthWrite = on ? false : solid.depthWrite
      m.castShadow = !on
      mat.needsUpdate = true
    }
  }

  // The cut: a plane through the assembly, square to the view; `vertical` keeps it upright (the
  // horizontal view direction), `view` takes the full line of sight. `offset` (-1…1) moves it
  // along its normal by up to the assembly's radius. The half towards the camera is cut away and
  // the inside faces are drawn (DoubleSide) while it is on.
  function setCut({ on, mode, offset } = {}) {
    if (!inspect) return
    const cut = inspect.cut
    if (mode === 'vertical' || mode === 'view') cut.mode = mode
    if (offset != null) cut.offset = THREE.MathUtils.clamp(Number(offset), -1, 1)
    if (on != null && on !== cut.on) {
      cut.on = on
      inspect.clip.enabled = on
      for (const m of inspect.set) {
        const mat = own(m)
        mat.userData.side ??= mat.side
        mat.side = on ? THREE.DoubleSide : mat.userData.side
        mat.needsUpdate = true
      }
    }
    updateCut()
    panel()
  }

  const view = new THREE.Vector3()
  function updateCut() {
    if (!inspect?.cut.on) return
    view.subVectors(controls.target, camera.position)
    if (inspect.cut.mode === 'vertical') view.y = 0
    if (view.lengthSq() < 1e-9) view.set(0, 0, -1)
    view.normalize()
    const { center, radius } = inspect.sphere
    const at = center.clone().addScaledVector(view, inspect.cut.offset * radius)
    inspect.cut.plane.setFromNormalAndCoplanarPoint(view, at) // kept: the side away from the camera
  }

  // -- panel ------------------------------------------------------------------------------
  const el = id => document.getElementById(id)
  const fill = input => input.style.setProperty('--fill', ((input.value - input.min) / (input.max - input.min) * 100) + '%')
  function panel() {
    const box = el('panel')
    box.hidden = !selectedKey
    if (!selectedKey) return
    const u = selection[0].userData
    const branch = selectedKey.startsWith('branch|') ? JSON.parse(selectedKey.slice(7)) : null
    const equipment = selectedKey.startsWith('eq|')
    const path = branch || u.treePath
    el('panel-kicker').textContent = (equipment ? [names[u.assembly]] : path.slice(0, -1)).filter(Boolean).join(' › ')
    el('panel-title').textContent = branch ? branch.at(-1) : equipment ? (names[u.equipmentId] || u.equipmentId) : (u.part || short(u.equipmentId))
    el('panel-id').textContent = branch ? branches().find(b => JSON.stringify(b.path) === selectedKey.slice(7))?.id || '' : equipment ? u.equipmentId : u.partId
    const info = branch ? `${new Set(selection.map(keyOf)).size} parça` : (equipment ? '' : u.info || '')
    el('panel-info').textContent = info
    el('panel-info').hidden = !info
    el('inspect').textContent = inspect ? 'İncelemeyi bitir' : 'İncele'
    const set = inspect?.set || []
    el('tools').hidden = !inspect
    el('explode-row').hidden = !set.some(m => m.userData.explode?.some(v => v !== 0))
    el('section-row').hidden = !set.some(m => m.userData.shell)
    el('explode').value = String(inspect?.explode.goal ?? 0)
    el('explode-value').textContent = Math.round((inspect?.explode.goal ?? 0) / 1.6 * 100) + '%'
    fill(el('explode'))
    el('section').checked = !!inspect?.section
    el('cut').checked = !!inspect?.cut.on
    el('cut-offset-row').hidden = !inspect?.cut.on
    el('cut-offset').value = String(inspect?.cut.offset ?? 0)
    el('cut-offset-value').textContent = (inspect?.cut.offset ?? 0).toFixed(2)
    fill(el('cut-offset'))
    for (const b of el('cut-mode').querySelectorAll('button')) b.setAttribute('aria-pressed', String(b.dataset.mode === (inspect?.cut.mode ?? 'vertical')))
    partList()
    placeTags()
    values()
  }

  function values() {
    const list = el('panel-values')
    list.replaceChildren()
    const id = selection[0]?.userData.equipmentId
    const signals = id && latest.get(id)
    el('values-box').hidden = !signals
    if (!signals) return
    for (const [signal, { v, u }] of signals) {
      const dt = document.createElement('dt')
      dt.textContent = SIGNALS[signal] || signal
      const dd = document.createElement('dd')
      dd.textContent = formatValue(signal, v, u)
      list.append(dt, dd)
    }
  }
  const formatValue = (signal, v, u) => /_state$/.test(signal) ? (STATES[Math.round(v)] ?? String(v)) : v.toLocaleString('tr-TR', { maximumFractionDigits: Math.abs(v) < 10 ? 2 : 1 }) + (u ? ' ' + u : '')

  el('inspect').addEventListener('click', () => (inspect ? leave() : enter()))
  el('panel-close').addEventListener('click', () => { leave(); select(null) })
  el('explode').addEventListener('input', event => { setExplode(Number(event.target.value)); el('explode-value').textContent = Math.round(event.target.value / 1.6 * 100) + '%'; fill(event.target) })
  el('section').addEventListener('change', event => setSection(event.target.checked))
  el('cut').addEventListener('change', event => setCut({ on: event.target.checked }))
  el('cut-offset').addEventListener('input', event => setCut({ offset: Number(event.target.value) }))
  for (const b of el('cut-mode').querySelectorAll('button')) b.addEventListener('click', () => setCut({ mode: b.dataset.mode, on: true }))
  addEventListener('keydown', event => {
    if (event.key !== 'Escape' || document.pointerLockElement) return
    if (inspect) leave()
    else select(null)
  })
  let lastValues = 0

  function update(now) {
    if (flight) {
      const t = Math.min(1, (now - flight.start) / FLY_MS)
      const k = ease(t)
      place(flight.from[0].clone().lerp(flight.to[0], k).toArray(), flight.from[1].clone().lerp(flight.to[1], k).toArray())
      if (t >= 1) { flight.onEnd?.(); flight = null }
    }
    if (inspect && inspect.explode.now !== inspect.explode.goal) {
      const e = inspect.explode
      const step = (e.goal - e.now) * 0.12
      e.now = Math.abs(step) < 0.002 ? e.goal : e.now + step
      applyExplode()
      if (e.now === e.goal) { // frame the parts where they came to rest; the cut goes through them
        inspect.sphere = boxOf(inspect.set).getBoundingSphere(new THREE.Sphere())
        flyTo(inspect.set, 1.3)
      }
    }
    updateCut()
    if (selectedKey && now - lastValues > 1000) { lastValues = now; values() }
    if (inspect && now - decluttered > 150) { decluttered = now; declutter() }
  }

  const setSignalNames = names => Object.assign(SIGNALS, names)
  const setStateNames = names => Object.assign(STATES, names) // e.g. wind: {1: 'Rüzgâr bekliyor'}

  // -- for the command API ----------------------------------------------------------------
  const describe = parts => parts.map(t => {
    const u = t.list[0].userData
    return {
      id: t.id, name: t.name, path: t.path, equipmentId: u.equipmentId ?? null, assembly: u.assembly ?? null,
      ...(u.info ? { info: u.info } : {}),
      ...(u.explode?.some(v => v !== 0) ? { explode: u.explode } : {}), ...(u.shell ? { shell: true } : {}),
      ...(inspect ? { visible: !inspect.off.has(t.key) } : {}),
    }
  })
  const api = {
    parts: ({ equipment, assembly, branch } = {}) => {
      const within = branch && branches().find(b => b.id === branch)
      if (branch && !within) return []
      return describe((inspect ? inspect.tags : allParts()).filter(t => {
        const u = t.list[0].userData
        return (!equipment || u.equipmentId === equipment) && (!assembly || u.assembly === assembly) && (!within || under(t.list[0], within.path))
      }))
    },
    branches: () => branches(),
    selectId,
    inspect: on => { if (on) enter(); else leave(); return !!inspect },
    explode: value => { setExplode(value); return inspect ? inspect.explode.goal : null },
    section: on => { setSection(on); return inspect ? inspect.section : null },
    cut: options => { setCut(options); return inspect ? { on: inspect.cut.on, mode: inspect.cut.mode, offset: inspect.cut.offset } : null },
    show: (id, on) => {
      if (!inspect) return false
      const tag = inspect.tags.find(t => t.id === id)
      const branch = !tag && branches().find(b => b.id === id)
      const keys = tag ? [tag.key] : branch ? inspect.tags.filter(t => under(t.list[0], branch.path)).map(t => t.key) : []
      if (keys.length) setShown(keys, on)
      return keys.length
    },
    state: () => ({
      selection: selectedKey ? { id: el('panel-id').textContent, name: el('panel-title').textContent, parts: new Set(selection.map(keyOf)).size } : null,
      inspecting: !!inspect,
      explode: inspect ? inspect.explode.goal : null,
      section: inspect ? inspect.section : null,
      cut: inspect ? { on: inspect.cut.on, mode: inspect.cut.mode, offset: inspect.cut.offset } : null,
      hidden: inspect ? inspect.tags.filter(t => inspect.off.has(t.key)).map(t => t.id) : [],
    }),
    values: id => Object.fromEntries([...(latest.get(id) || new Map())].map(([s, { v, u }]) => [s, { value: v, unit: u, text: formatValue(s, v, u), label: SIGNALS[s] || s }])),
  }

  return {
    index, pick, select, selectEquipment, update, setSignalNames, setStateNames, flyBetween, api,
    get flying() { return !!flight }, get inspecting() { return !!inspect },
  }
}

// The viewer's command API: what an agent (SantralPilot, an MCP client) or a test may do with
// the model. The catalogue with every command's parameters is commands.json; mcp.py serves the
// same file as MCP tools. Commands arrive three ways and run here:
//   in the page   await viewer.api.run('go_to', { viewpoint: 'overview' })
//   over HTTP     POST /agent/command {"command": "go_to", "args": {...}} on serve.py, which
//                 hands it to the open viewer over /agent/stream (SSE) and returns its result
//   over MCP      plants/viewer/mcp.py (stdio), which posts to the same /agent/command
// Each returns plain JSON; errors throw (HTTP and MCP report them as errors).
import * as THREE from 'three/webgpu'

export function makeApi(ctx) {
  const { camera, controls, renderer, scene, inspector, walker } = ctx
  const round = v => v.toArray().map(x => +x.toFixed(2))
  const need = (value, what) => { if (value == null) throw new Error(`${what} gerekli`); return value }

  const commands = {
    state: () => ({
      scene: ctx.sceneKey(), sceneName: ctx.sceneNames[ctx.sceneKey()] || ctx.sceneKey(),
      camera: { at: round(camera.position), look: round(controls.target), fov: camera.fov },
      ...inspector.api.state(),
      walking: walker.active, labels: ctx.labels(),
    }),
    scenes: () => Object.keys(ctx.manifest().scenes).map(key => ({ key, name: ctx.sceneNames[key] || key, current: key === ctx.sceneKey() })),
    open_scene: ({ scene: key }) => {
      if (!ctx.manifest().scenes[need(key, 'scene')]) throw new Error('bilinmeyen sahne: ' + key)
      if (key === ctx.sceneKey()) return { scene: key, reloading: false }
      setTimeout(() => ctx.openScene(key), 50) // after the result is on its way
      return { scene: key, reloading: true }
    },
    viewpoints: () => Object.entries(ctx.viewpoints()).map(([name, stop]) => ({ name, label: ctx.viewpointNames[name] || name, at: stop.at, look: stop.look })),
    go_to: ({ viewpoint }) => {
      if (!ctx.viewpoints()[need(viewpoint, 'viewpoint')]) throw new Error('bilinmeyen bakış noktası: ' + viewpoint)
      if (walker.active) walker.leave()
      ctx.go(viewpoint)
      return commands.state().camera
    },
    set_camera: ({ at, look, fly = false }) => {
      need(at, 'at'); need(look, 'look')
      if (walker.active) walker.leave()
      if (fly) inspector.flyBetween(new THREE.Vector3(...at), new THREE.Vector3(...look))
      else ctx.place(at, look)
      return { at, look }
    },
    equipment: () => {
      const parts = inspector.api.parts()
      const ids = [...new Set(parts.map(p => p.equipmentId).filter(Boolean))]
      return ids.map(id => ({ id, name: ctx.names[id] || id, parts: parts.filter(p => p.equipmentId === id).length, signals: Object.keys(inspector.api.values(id)) }))
    },
    parts: args => inspector.api.parts(args),
    tree: () => inspector.api.branches(),
    select: ({ id, fly = true }) => {
      if (!inspector.api.selectId(id, { fly })) throw new Error('bulunamadı: ' + id)
      return inspector.api.state().selection
    },
    inspect: ({ id, on = true }) => {
      if (id && !inspector.api.selectId(id)) throw new Error('bulunamadı: ' + id)
      if (on && !inspector.api.state().selection) throw new Error('önce bir parça seçin (id)')
      inspector.api.inspect(on)
      return inspector.api.state()
    },
    explode: ({ amount }) => {
      if (!inspector.inspecting) throw new Error('inceleme açık değil')
      inspector.api.explode(THREE.MathUtils.clamp(Number(need(amount, 'amount')), 0, 1) * 1.6)
      return { amount }
    },
    section: ({ cut, mode, offset, shells }) => {
      if (!inspector.inspecting) throw new Error('inceleme açık değil')
      if (shells != null) inspector.api.section(!!shells)
      if (cut != null || mode || offset != null) inspector.api.cut({ on: cut ?? (mode || offset != null ? true : undefined), mode, offset })
      return inspector.api.state()
    },
    show: ({ id, visible }) => {
      if (!inspector.inspecting) throw new Error('inceleme açık değil')
      const n = inspector.api.show(need(id, 'id'), visible !== false)
      if (!n) throw new Error('bulunamadı: ' + id)
      return { id, visible: visible !== false, parts: n }
    },
    walk: ({ on = true, at, heading, tilt, step, turn, crouch }) => {
      if (!on) { walker.leave(); return walker.state() }
      if (inspector.inspecting) inspector.api.inspect(false)
      if (!walker.active || at) { if (walker.active) walker.leave(); walker.enter({ at, heading }) }
      if (heading != null || tilt != null) walker.face(heading ?? walker.state().heading, tilt ?? 0)
      if (crouch != null) walker.crouch(crouch)
      if (step != null || turn != null) walker.step(Number(step ?? 0), Number(turn ?? 0))
      return walker.state()
    },
    labels: ({ on }) => { ctx.setLabels(on !== false); return { labels: ctx.labels() } },
    values: ({ equipment }) => inspector.api.values(need(equipment, 'equipment')),
    screenshot: async ({ width = 1024, format = 'jpeg' } = {}) => {
      // Drawn and read in one task: a WebGPU canvas keeps its picture only until the task ends.
      renderer.render(scene, camera)
      const source = renderer.domElement
      const w = Math.min(2048, Math.max(64, Math.round(width)))
      const h = Math.round(w * source.height / source.width)
      const canvas = document.createElement('canvas')
      canvas.width = w
      canvas.height = h
      canvas.getContext('2d').drawImage(source, 0, 0, w, h)
      const type = format === 'png' ? 'image/png' : 'image/jpeg'
      return { width: w, height: h, mimeType: type, image: canvas.toDataURL(type, 0.86) }
    },
  }

  async function run(command, args = {}) {
    const fn = commands[command]
    if (!fn) throw new Error('bilinmeyen komut: ' + command)
    return await fn(args || {})
  }

  // The relay: serve.py streams commands to the open page and takes the results back. A viewer
  // served without serve.py has no /agent: the stream closes on its first error.
  function connect(badge) {
    const source = new EventSource('/agent/stream')
    let shown = null
    source.onmessage = async event => {
      const { id, command, args } = JSON.parse(event.data)
      badge.hidden = false
      clearTimeout(shown)
      shown = setTimeout(() => { badge.hidden = true }, 4000)
      let reply
      try { reply = { id, ok: true, result: await run(command, args) } } catch (error) { reply = { id, ok: false, error: String(error.message || error) } }
      await fetch('/agent/result', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(reply) }).catch(() => {})
    }
    source.onerror = () => { if (source.readyState === EventSource.CLOSED) badge.hidden = true }
  }

  return { run, connect, commands: Object.keys(commands) }
}

import { Box3, DoubleSide, type Intersection, type Material, MathUtils, Mesh, type Object3D, Plane, Quaternion, type Raycaster, Vector3 } from 'three'
import { CONCRETE_CUT } from '../tour/materials'
import { type ExplodeAxis, clearOffsets } from './explode'
import { pickOutline } from './outline'
import { machineSection } from './section'

/** One inspectable part of a plant model, as the shared tools show it. */
export type InspectPart<C extends string = string> = { id: string; name: string; info: string; group: string; channels: C[]; english?: string; translation?: string }
/** The whole machine's spread: each node's offset at full spread, in its parent's frame. */
export type ExplodeEntry = { object: Object3D; home: Vector3; offset: Vector3 }

/**
 * The content contract of a plant model for the shared inspection tools (Plants machine views, the site tour):
 * a part is a node whose userData carries
 *   id (string, may repeat on several nodes), part (its name), info, path (string[]: the group is its first two),
 *   shell (a housing: see-through in x-ray), stone (concrete or GRP: a grey cut face and a stone ghost),
 *   english / translation (the name and info in English when the plant gives them itself, not through messages),
 *   ground (stays in the ground: hidden while the machine is spread apart), noPick (clicks pass through it),
 *   aside (stands apart round the machine, an auxiliary: the cut leaves it whole and its reach leaves it out).
 * A mesh with userData.live ('heat' / 'opacity') keeps the material its values drive. The plants pipeline GLBs
 * carry these extras; a plant built in code (the HES Francis unit) sets them itself.
 */
export type InspectOptions<C extends string = string> = {
  root: Object3D
  explode: ExplodeEntry[]
  repaint: () => void
  /** What each part's card shows. */
  channelsOf?: (id: string) => C[]
  /** The axis a group comes apart along (twin/explode.ts), given where the group stands; undefined spreads it out. */
  axisOf?: (group: string, centre: Vector3) => ExplodeAxis | undefined
  /** Cut faces in each part's own colour (Plants views) rather than the tour's hatch. */
  plain?: boolean
  /** The cut's centre (the machine axis). */
  centre?: Vector3
  /**
   * Civil work round the machine but outside the root (a hall's pit and the floor over it): cut with the machine and
   * see-through as stone in x-ray; never a part, and its visibility stays the scene's.
   */
  around?: Mesh[]
  /** The partial section's side axis (setOpenShells): each housing loses its quarter up and towards the eye along it. */
  opening?: Vector3
  /** Parts the partial section opens besides the housings: fixed rings round what turns (a stator, a ring gear). */
  opens?: (id: string) => boolean
  /** Housings the partial section opens by their whole half towards the eye, not a quarter (a nacelle's cover). */
  halves?: (id: string) => boolean
  /** Parts the x-ray turns see-through besides the housings, never opened: stairs, walkways, platforms in the way. */
  ghosts?: (id: string) => boolean
  /** A node that turns as the machine runs (a rotor): the axis it turns about, in its parent's frame. */
  turns?: (o: Object3D) => Vector3 | undefined
}

/** The part a mesh belongs to: the nearest node with the part extras. */
export function partNode(o: Object3D | null): Object3D | undefined {
  for (; o; o = o.parent) if (typeof o.userData?.id === 'string' && o.userData.part) return o
  return undefined
}

/**
 * The inspection tools over one plant model, the same for every plant: the cut (twin/section.ts), x-ray, focus,
 * isolate, scope and emphasis, the whole machine spread (or a layout), a picked part's group taken apart
 * (twin/explode.ts), the pick outline (twin/outline.ts), and picking through hidden, cut and see-through surfaces.
 */
export function inspection<C extends string = string>(options: InspectOptions<C>) {
  const { root, repaint } = options
  const section = machineSection(options.centre ?? new Vector3(), options.plain ?? true), planes = section.planes
  const steelGhost = section.ghost(), stoneGhost = section.ghost(true)
  // Per mesh: its own material, its x-ray ghost (shells only), its shadow, its part.
  const base = new Map<Mesh, Material>(), xray = new Map<Mesh, Material>(), shadow = new Map<Mesh, boolean>(), partOf = new Map<Mesh, string>()
  const housings = new Set<Mesh>(), aside = new Set<Mesh>()
  const parts = new Map<string, InspectPart<C>>(), nodes = new Map<string, Object3D[]>(), grounded = new Set<Mesh>(), passed = new Set<Mesh>()
  // A sheet (userData.sheet: a pipe or casing drawn as one plate) gets its own copy of its material, clipped without cut faces.
  const sheets = new Map<Material, Material>()
  const sheetOf = (m: Material) => { let s = sheets.get(m); if (!s) { s = m.clone(); section.clip(s, undefined, false); sheets.set(m, s) } return s }
  root.traverse(o => {
    if (!(o instanceof Mesh)) return
    const node = partNode(o)
    if (o.userData.sheet) o.material = Array.isArray(o.material) ? o.material.map(sheetOf) : sheetOf(o.material)
    base.set(o, o.material as Material); shadow.set(o, o.castShadow)
    const stone = !!node?.userData.stone
    if (node?.userData.ground) grounded.add(o)
    if (o.userData.noPick || node?.userData.noPick) passed.add(o)
    if (o.userData.aside || node?.userData.aside) aside.add(o)
    if (!o.userData.sheet && !aside.has(o)) for (const m of [o.material].flat() as Material[]) if (stone) section.clip(m, CONCRETE_CUT); else section.clip(m)
    if (node?.userData.shell) housings.add(o)
    if (node?.userData.shell || (node && options.ghosts?.(node.userData.id))) xray.set(o, stone ? stoneGhost : steelGhost)
    if (!node) return
    const id = node.userData.id as string
    partOf.set(o, id)
    const list = nodes.get(id) ?? []
    if (!list.includes(node)) nodes.set(id, [...list, node])
    if (!parts.has(id)) {
      const data = node.userData, path = data.path as string[] | undefined
      parts.set(id, { id, name: data.part, info: data.info ?? '', group: path?.slice(0, 2).join(' · ') ?? '', channels: options.channelsOf?.(id) ?? [],
        english: data.english, translation: data.translation })
    }
  })
  const around = new Set(options.around)
  for (const o of around) {
    base.set(o, o.material as Material); shadow.set(o, o.castShadow); xray.set(o, stoneGhost)
    for (const m of [o.material].flat() as Material[]) section.clip(m, CONCRETE_CUT)
  }

  let open = false, seeThrough = false, focus: string | undefined, alone = false, spread = 0
  let scope: Set<string> | undefined, ghostRest = false, emphasis: Set<string> | undefined
  // A layout replaces the parts' own explode offsets: a world offset per part (a drivetrain pulled apart along its shaft).
  let layout: ((part: InspectPart<C>) => Vector3 | undefined) | undefined
  // The picked part's group taken apart into its parts, on top of the spread or layout: per part node, its offset
  // in the parent's frame at full spread.
  // Every offset is in world metres, turned into the parent's frame as it stands when placed: a piece moved off a
  // turning parent (a shaft) still turns about its own axis, not round the shaft in a circle. A piece that already
  // goes round the axis of what carries it (a blade root on the turning hub) takes its offset round with it, so it
  // stays off its own blade rather than drifting to one side of the hub as the rotor turns.
  type Carry = { carrier: Object3D; rest: Quaternion }
  let apart: { node: Object3D; home?: Vector3; offset: Vector3; carry?: Carry }[] = [], apartAmount = 0
  const from = new Vector3(), to = new Vector3(), turned = new Quaternion(), carried = new Vector3()
  const entries = new Set(options.explode.map(e => e.object))
  /** What turns and carries this node round its axis, when the node stands off that axis (centre: world). */
  function carryOf(node: Object3D, centre: Vector3): Carry | undefined {
    let carrier = node.parent, axis = carrier ? options.turns?.(carrier) : undefined
    while (carrier && !axis) { carrier = carrier.parent; axis = carrier ? options.turns?.(carrier) : undefined }
    if (!carrier || !axis) return undefined
    axis = axis.clone()
    if (carrier.parent) axis.transformDirection(carrier.parent.matrixWorld)
    const off = centre.clone().sub(carrier.getWorldPosition(new Vector3()))
    off.addScaledVector(axis, -off.dot(axis))
    return off.length() > .3 ? { carrier, rest: carrier.getWorldQuaternion(new Quaternion()).invert() } : undefined
  }
  // The model's own explode offsets in world metres, read while the machine stands at rest (before anything turns).
  root.updateMatrixWorld(true)
  const restOffsets = new Map(options.explode.map(e => {
    const parent = e.object.parent
    return [e, parent ? parent.localToWorld(e.offset.clone()).sub(parent.localToWorld(new Vector3())) : e.offset.clone()]
  }))
  const restCarry = new Map(options.explode.map(e => [e, carryOf(e.object, new Box3().setFromObject(e.object).getCenter(new Vector3()))]))
  /** Moves a node by a world offset, turned into its parent's frame as the parent stands now. */
  function shift(node: Object3D, offset: Vector3, amount: number, carry?: Carry) {
    const parent = node.parent
    if (!parent || amount === 0) return
    parent.updateWorldMatrix(true, false)
    if (carry) offset = carried.copy(offset).applyQuaternion(carry.carrier.getWorldQuaternion(turned).multiply(carry.rest))
    parent.getWorldPosition(from); to.copy(from).addScaledVector(offset, amount)
    node.position.add(parent.worldToLocal(to).sub(parent.worldToLocal(from)))
  }
  function place() {
    for (const entry of options.explode) {
      entry.object.position.copy(entry.home)
      const part = layout ? parts.get(entry.object.userData.id) : undefined, offset = layout ? part && layout(part) : restOffsets.get(entry)
      if (offset) shift(entry.object, offset, spread, layout ? undefined : restCarry.get(entry))
    }
    for (const a of apart) { // explode entries were reset above
      if (a.home) a.node.position.copy(a.home)
      shift(a.node, a.offset, apartAmount, a.carry)
    }
  }
  const heatGhosts = new Map<Mesh, Material>()
  // The partial section, the same for every model that marks its housings (`shell`): each housing opened by its own
  // quarter, up and towards the eye, round its own centre, so what works inside it (gears, a rotor) stays whole and
  // in place. Per housing: its two planes (up, side; a point is taken away only where both take it) and its materials,
  // copies of the parts' own with their cut faces always drawn.
  const across = (options.opening ?? new Vector3(0, 0, 1)).clone().normalize(), always = { value: 1 }
  const opening = new Map<string, { planes: Plane[]; copies: Map<Material, Material> }>()
  for (const [mesh, id] of partOf) if ((housings.has(mesh) || options.opens?.(id)) && !opening.has(id)) opening.set(id, { planes: [new Plane(), new Plane()], copies: new Map() })
  let openShells = false
  const lastEye = new Vector3(), partBox = new Box3(), partCentre = new Vector3(), toEye = new Vector3()
  function opened(mesh: Mesh, m: Material): Material {
    const o = opening.get(partOf.get(mesh) ?? '')
    if (!o) return m
    const one = (x: Material) => {
      let c = o.copies.get(x)
      if (!c) {
        const copy = x.clone(), before = x.onBeforeCompile
        copy.onBeforeCompile = (shader, r) => { before.call(copy, shader, r); if (shader.uniforms.sectionCap) shader.uniforms.sectionCap = always }
        copy.customProgramCacheKey = x.customProgramCacheKey
        copy.clippingPlanes = o.planes; copy.clipIntersection = true; copy.clipShadows = true
        copy.side = DoubleSide // its cut faces are always drawn: back faces
        o.copies.set(x, copy)
        c = copy
      }
      return c
    }
    return (Array.isArray(m) ? m.map(one) : one(m)) as Material
  }
  /** Turns each housing's opening to the eye; true when a plane moved. */
  function openTowards(eye: Vector3) {
    lastEye.copy(eye)
    let moved = false
    for (const [id, o] of opening) {
      partBox.makeEmpty()
      for (const [mesh, p] of partOf) if (p === id) partBox.expandByObject(mesh)
      if (partBox.isEmpty()) continue
      partBox.getCenter(partCentre)
      const side = toEye.copy(eye).sub(partCentre).dot(across) >= 0 ? 1 : -1
      // A half: the up plane takes every point, so the side plane alone decides.
      const [up, aside] = o.planes, upAt = options.halves?.(id) ? -1e5 : partCentre.y, asideAt = side * across.dot(partCentre)
      if (up.constant !== upAt || aside.constant !== asideAt || aside.normal.dot(across) !== -side) {
        up.normal.set(0, -1, 0); up.constant = upAt
        aside.normal.copy(across).multiplyScalar(-side); aside.constant = asideAt
        moved = true
      }
    }
    return moved
  }
  /** True where an opened housing has lost this point (pick rays pass through). */
  const openedAway = (o: Mesh, point: Vector3) => {
    if (!openShells || through(o)) return false
    const planes = opening.get(partOf.get(o) ?? '')?.planes
    return !!planes && planes[0].distanceToPoint(point) < 0 && planes[1].distanceToPoint(point) < 0
  }
  // The picked part keeps its own look; an outline in the accent marks it, faint where something stands in front.
  const outline = pickOutline(planes)
  // Outlined: the picked part, else the parts a view marks as chosen (a drivetrain station).
  let outlined: string | undefined, marked: Set<string> | undefined
  /** Isolating keeps the part's whole group (the gearbox with its gears), so spreading it opens it up. */
  const kin = (mesh: Mesh) => {
    const own = partOf.get(mesh), group = focus ? parts.get(focus)?.group : undefined
    return own === focus || (!!group && !!own && parts.get(own)?.group === group)
  }
  function paint() {
    const ring = focus ? new Set([focus]) : marked, key = ring && [...ring].join('|')
    if (outlined !== key) { outlined = key; outline.set([...partOf].filter(([, p]) => !!ring?.has(p)).map(([mesh]) => mesh)) }
    for (const [mesh, m] of base) {
      const own = partOf.get(mesh), chosen = !!focus && own === focus
      const rest = (ghostRest && !!focus && !chosen) || (!!emphasis && !chosen && !(own && emphasis.has(own)))
      const see = seeThrough && !chosen ? xray.get(mesh) : rest ? steelGhost : undefined
      if (!around.has(mesh)) mesh.visible = (!scope || (!!own && scope.has(own))) && (!alone || kin(mesh)) && !(spread > 0 && grounded.has(mesh))
      if (mesh.userData.live === 'heat') { // the values colour whatever material it has: a ghost of its own (the rest
        // turned see-through, or a housing in x-ray), an opened housing's copy, or its own
        const ghosted = rest || (seeThrough && !chosen && xray.has(mesh))
        let ghost = heatGhosts.get(mesh)
        if (ghosted && !ghost) { ghost = steelGhost.clone(); heatGhosts.set(mesh, ghost) }
        mesh.material = ghosted && ghost ? ghost : openShells ? opened(mesh, m) : m
        mesh.castShadow = !ghosted && !!shadow.get(mesh)
      }
      if (mesh.userData.live) continue // live-coloured meshes (heat, lamps) keep the material their values drive
      mesh.material = see ?? (openShells ? opened(mesh, m) : m)
      mesh.castShadow = !see && !!shadow.get(mesh)
    }
    repaint()
  }
  /** Turned see-through by the x-ray (its ghost, or a heat-coloured housing's ghost of its own): pick rays pass through. */
  const through = (o: Mesh) => seeThrough && xray.has(o) && (o.material === xray.get(o) || o.material === heatGhosts.get(o))
  const shown = (o: Object3D | null) => { for (; o; o = o.parent) if (!o.visible) return false; return true }
  const extent = new Box3(), centre = options.centre ?? new Vector3()
  root.updateMatrixWorld(true)
  for (const mesh of base.keys()) if (!aside.has(mesh) && !around.has(mesh)) extent.expandByObject(mesh)
  return {
    parts, nodes, planes,
    /** Cuts across this axis at `at` from the centre (twin/section.ts); undefined: whole. */
    setSection(across: Vector3 | undefined, at = 0) { open = !!across; section.set(across, at); repaint() },
    /** How far a cut across this axis may move from the centre: at either end it clears the whole model. */
    reach(across: Vector3) {
      const a = across.clone().normalize(), c = a.dot(centre)
      let far = 1
      for (const x of [extent.min.x, extent.max.x]) for (const y of [extent.min.y, extent.max.y]) for (const z of [extent.min.z, extent.max.z]) far = Math.max(far, Math.abs(a.dot(new Vector3(x, y, z)) - c))
      return Math.ceil(far * 10) / 10
    },
    /** Keeps the far part: the cut faces the eye, so one always looks onto it. */
    /**
     * Each frame, after the plant has turned its shafts: the cut and opened housings to the eye, and pieces moved off
     * a turning parent placed again, so they keep their place and turn about their own axis.
     */
    aim(eye: Vector3) {
      if (spread > 0 || apartAmount > 0) place()
      const cut = section.aim(eye), shells = openShells && openTowards(eye)
      if (cut || shells) repaint()
    },
    /** The partial section: every housing opened by its own quarter (see `opening`); false closes them. */
    setOpenShells(on: boolean) { openShells = on; if (on) openTowards(lastEye); paint() },
    setXray(on: boolean) { seeThrough = on; paint() },
    setFocus(id?: string) { focus = id; if (!id) alone = false; paint() },
    setIsolated(id?: string) { alone = !!id; if (id) focus = id; paint() },
    setSpread(amount: number) { const was = spread > 0; spread = MathUtils.clamp(amount, 0, 1); place(); if (was !== spread > 0) paint(); else repaint() },
    /** Offsets per part instead of the model's explode vectors (world metres at full spread); undefined restores them. */
    setLayout(next?: (part: InspectPart<C>) => Vector3 | undefined) { layout = next; place(); repaint() },
    /** Keeps these parts solid and turns the rest see-through; undefined shows all as they are. */
    /** Outlines these parts as chosen while nothing is picked (a view's chosen station); undefined clears it. */
    setMarked(ids?: Iterable<string>) { marked = ids ? new Set(ids) : undefined; paint() },
    setEmphasis(ids?: Iterable<string>) { emphasis = ids ? new Set(ids) : undefined; paint() },
    /** With a part picked, the rest turn see-through (a gear inside its housing stays in sight). */
    setGhostRest(on: boolean) { ghostRest = on; paint() },
    /** Shows only these parts; undefined shows the whole model. */
    setScope(ids?: Iterable<string>) { scope = ids ? new Set(ids) : undefined; paint() },
    /** Bounds of these parts as they stand now. */
    boundsOf(ids: Set<string>) {
      root.updateMatrixWorld(true)
      const box = new Box3()
      for (const [mesh, p] of partOf) if (ids.has(p) && mesh.visible) box.expandByObject(mesh)
      return box
    },
    /** Bounds of what is shown in the scope (or of the whole model); what is hidden (the ground while spread) is left out. */
    scopeBounds() {
      root.updateMatrixWorld(true) // parts may have moved since the last frame (spread, layout)
      const box = new Box3()
      for (const [mesh, p] of partOf) if ((!scope || scope.has(p)) && mesh.visible) box.expandByObject(mesh)
      return box
    },
    bounds(id: string) {
      root.updateMatrixWorld(true)
      const box = new Box3()
      for (const [mesh, p] of partOf) if (p === id || (alone && focus === id && kin(mesh))) box.expandByObject(mesh)
      return box
    },
    /** The parts of this part's group. */
    groupOf(id: string) {
      const group = parts.get(id)?.group
      return new Set([...parts.values()].filter(p => p.group === group).map(p => p.id))
    },
    /** Takes this part's group apart at setApartSpread's amount (the pick panel's explode); undefined puts it back. */
    apartFrom(id?: string) {
      apartAmount = 0; place(); apart = [] // the last group back home first
      const group = id ? parts.get(id)?.group : undefined
      if (!group) { repaint(); return }
      root.updateMatrixWorld(true)
      const pieces = [...parts.values()].filter(p => p.group === group).map(p => {
        const box = new Box3()
        for (const n of nodes.get(p.id) ?? []) box.expandByObject(n)
        return { id: p.id, box }
      }).filter(p => !p.box.isEmpty())
      const whole = new Box3()
      for (const p of pieces) whole.union(p.box)
      const boxes = pieces.map(p => p.box), others: Box3[] = []
      for (const [mesh, own] of partOf) if (parts.get(own)?.group !== group && !passed.has(mesh)) others.push(new Box3().setFromObject(mesh))
      const offsets = clearOffsets(boxes, whole, options.axisOf?.(group, whole.getCenter(new Vector3())), others)
      pieces.forEach((piece, i) => {
        const at = piece.box.getCenter(new Vector3())
        for (const node of nodes.get(piece.id) ?? []) {
          const parent = node.parent
          if (parent) apart.push({ node, home: entries.has(node) ? undefined : node.position.clone(), offset: offsets[i].clone(), carry: carryOf(node, at) })
        }
      })
      repaint()
    },
    setApartSpread(amount: number) { apartAmount = MathUtils.clamp(amount, 0, 1); place(); repaint() },
    deep: () => open || openShells || seeThrough || alone || spread > 0,
    /** Nothing spread, isolated, scoped or taken apart: the machine as it runs (its water may show). */
    calm: () => !alone && !scope && spread === 0 && apartAmount === 0,
    /**
     * Whether this hit stops a pick ray: not hidden, cut away, see-through in x-ray or passed through. A surface the
     * tools do not own (a wall of the hall round the machine) stops it when shown.
     */
    stops(hit: Intersection) {
      const o = hit.object as Mesh
      return shown(o) && !passed.has(o) && !(base.has(o) && ((!aside.has(o) && section.cuts(hit.point)) || openedAway(o, hit.point))) && !through(o)
    },
    /** The part under the ray: hidden, cut away and (in x-ray) see-through surfaces are passed through. */
    pick(ray: Raycaster): string | undefined {
      let behind: string | undefined
      for (const hit of ray.intersectObject(root, true)) {
        const o = hit.object as Mesh
        if (!shown(o) || passed.has(o) || (!aside.has(o) && section.cuts(hit.point)) || openedAway(o, hit.point)) continue
        const id = partOf.get(o)
        if (through(o)) { behind ??= id; continue }
        return id
      }
      return behind
    },
    dispose() { outline.dispose(); section.dispose(); for (const m of heatGhosts.values()) m.dispose(); for (const m of sheets.values()) m.dispose(); for (const o of opening.values()) for (const c of o.copies.values()) c.dispose() },
  }
}
export type Inspection<C extends string = string> = ReturnType<typeof inspection<C>>

import { expect, test, type Page } from '@playwright/test'
import { mkdir, readFile } from 'node:fs/promises'
import reference from '../src/plants/solar/reference.json' with { type: 'json' }

const zones = ['array', 'inverter', 'grid', 'storage', 'weather'] as const
type Zone = (typeof zones)[number]
interface Node {
  name?: string
  children?: number[]
  extras?: {
    sensor?: string
    explode?: number[]
    section?: { title: string }
    layer?: { id: string; label: string; travel: number[]; point: number[] }
  }
  mesh?: number
}

test('each equipment file contains pickable parts and anchors for precisely its registered instruments', async () => {
  for (const zone of zones) {
    const data = await readFile(new URL('../src/plants/solar/media/models/' + zone + '.glb', import.meta.url))
    expect(data.toString('ascii', 0, 4)).toBe('glTF')
    expect(data.readUInt32LE(4)).toBe(2)
    expect(data.readUInt32LE(8)).toBe(data.length)
    const doc = JSON.parse(data.toString('utf8', 20, 20 + data.readUInt32LE(12)))
    const nodes: Node[] = doc.nodes
    const groups = nodes.find((n) => n.name === zone)!.children!.map((i) => nodes[i])
    expect(groups.map((n) => n.name)).toEqual(expect.arrayContaining(['cover', 'chassis']))
    const expected = Object.entries(reference.sensors)
      .filter(([, s]) => s.zone === zone && s.signal)
      .map(([id]) => id)
    expect(groups.flatMap((n) => n.extras?.sensor ?? []).sort()).toEqual(expected.sort())
    for (const g of groups) {
      expect(g.extras?.explode).toHaveLength(3)
      const children = g.children!.map((i) => nodes[i])
      expect(children.some((n) => n.mesh !== undefined)).toBe(true)
      if (g.extras?.sensor) expect(children.some((n) => n.name === 'anchor_' + g.extras!.sensor)).toBe(true)
    }
    const sections = nodes.filter((n) => n.extras?.section)
    expect(sections).toHaveLength(1)
    const layers = sections[0].children!.map((i) => nodes[i])
    expect(new Set(layers.map((n) => n.extras?.layer?.id)).size).toBe(4)
    expect(layers).toHaveLength(4)
    for (const l of layers) {
      expect(l.extras?.layer?.label).toBeTruthy()
      expect(l.extras?.layer?.travel).toHaveLength(3)
      expect(l.extras?.layer?.point).toHaveLength(3)
      expect(l.children!.some((i) => nodes[i].mesh !== undefined)).toBe(true)
    }
    expect(layers.filter((l) => l.children!.some((i) => nodes[i].name === 'section_anchor'))).toHaveLength(1)
    if (zone === 'weather') {
      for (const name of ['layer_inner_lens_optical', 'layer_outer_lens_glass']) {
        const dome = nodes.find((n) => n.name === name)
        expect(dome?.mesh).toBeDefined()
        const primitive = doc.meshes[dome!.mesh!].primitives[0]
        expect(doc.accessors[primitive.attributes.POSITION].count).toBeGreaterThan(500)
        expect(
          doc.materials[primitive.material].extensions.KHR_materials_transmission.transmissionFactor
        ).toBeGreaterThan(0)
      }
    }
    expect(doc.extensionsUsed).toContain('EXT_mesh_gpu_instancing')
    expect(data.length).toBeLessThan(250 * 1024)
  }
})

async function login(page: Page, language = 'tr') {
  test.skip(process.env.YONT_IO_FLEET_DEMO_E2E !== '1' || !process.env.YONT_IO_ENGINEER_PASSWORD)
  expect(
    (
      await page.request.post('/api/v1/session/login', {
        data: {
          username: 'engineer',
          password: process.env.YONT_IO_ENGINEER_PASSWORD,
        },
      })
    ).ok()
  ).toBe(true)
  await page.addInitScript((lang) => {
    localStorage.setItem('yont-io.language', lang)
    localStorage.setItem('yont-io.theme', 'light')
  }, language)
}
async function capture(page: Page, filename: string, element = '.solar-scene') {
  const dir = process.env.YONT_IO_E2E_CAPTURE
  if (!dir) return
  await mkdir(dir, { recursive: true })
  await page.locator(element).screenshot({ path: dir + '/' + filename + '.png', animations: 'disabled' })
}
const start = '/plants?site=demo-ges&equipment=generator-1&inspect=sink&display=3d'

test('deep-linked equipment loads on demand, picks visible parts, and opens all five assemblies from Plants', async ({
  page,
}) => {
  test.setTimeout(120000)
  await login(page)
  await page.setViewportSize({ width: 1536, height: 1024 })
  const files = new Set<string>(),
    errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('console', (m) => {
    if (m.type() === 'error') errors.push(m.text())
  })
  page.on('request', (r) => {
    const match = new URL(r.url()).pathname.match(/\/(array|inverter|grid|storage|weather)(?:-[\w-]+)?\.glb$/)
    if (match) files.add(match[1])
  })
  await page.goto(start)
  const assembly = page.locator('[data-assembly]')
  await expect(assembly).toHaveAttribute('data-state', 'ready', { timeout: 25000 })
  await expect(assembly.locator('[data-pin]')).toHaveCount(3)
  await expect(assembly.locator('[data-pin=sink]')).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('[data-channel=sink] strong')).not.toContainText('—')
  await expect(page.locator('[data-trace=sink] polyline').first()).toBeAttached()
  expect([...files]).toEqual(['inverter'])
  await capture(page, '01-invertor-kesit', '.twin-workspace')

  // Projected endpoints sit on model geometry. Hit the canvas at the fused DC input.
  const endpoint = await assembly.locator('[data-anchor=busV]').boundingBox()
  expect(endpoint).toBeTruthy()
  await page.mouse.click(endpoint!.x + endpoint!.width / 2, endpoint!.y + endpoint!.height / 2)
  await expect(page.locator('[data-channel=busV]')).toHaveAttribute('aria-pressed', 'true')
  await expect(page).toHaveURL(/inspect=busV/)
  await assembly.locator('[data-layout-choice=isolated]').click()
  await expect(assembly.locator('[data-pin]')).toHaveCount(1)
  const canvas = assembly.locator('.assembly-canvas')
  await canvas.focus()
  await canvas.press('ArrowRight')
  await canvas.press('+')
  await canvas.press('Home')
  await assembly.locator('[data-layout-choice=closed]').click()
  await expect(assembly.locator('[data-pin]')).toHaveCount(0)
  await assembly.locator('[data-layout-choice=cutaway]').click()

  for (const [zone, total] of [
    ['array', 4],
    ['grid', 2],
    ['weather', 2],
    ['storage', 3],
  ] as const) {
    await page.locator('[data-zone=' + zone + ']').click()
    await expect(assembly).toHaveAttribute('data-assembly', zone)
    await expect(assembly.locator('[data-pin]')).toHaveCount(total, { timeout: 25000 })
    const primary = { array: 'stringB', grid: 'oil', weather: 'poa', storage: 'rack' }[zone]
    await expect(assembly.locator('[data-pin=' + primary + '] b')).not.toContainText('—')
    if (zone === 'array') await capture(page, '02-panel-dizileri')
    if (zone === 'grid') {
      await assembly.locator('[data-layout-choice=exploded]').click()
      await assembly.locator('input[type=range]').fill('85')
      await expect(assembly.locator('output')).toHaveText('85%')
      await capture(page, '03-trafo-ayrilmis')
    }
    if (zone === 'weather') await capture(page, '04-meteoroloji')
  }
  expect([...files].sort()).toEqual([...zones].sort())
  await page.locator('[data-zone=grid]').click()
  await expect(assembly.locator('[data-pin=mv]')).toBeVisible()
  await assembly.locator('[data-layout-choice=isolated]').click()
  await page.locator('[data-flow=net]').click()
  await expect(assembly).toHaveAttribute('data-layout', 'cutaway')
  await expect(assembly.locator('[data-layout-choice=isolated]')).toBeDisabled()
  await expect(assembly.locator('[data-pin=net]')).toHaveCount(0)
  await page.locator('[data-zone=storage]').click()
  await page.setViewportSize({ width: 390, height: 844 })
  await expect(assembly.locator('[data-pin=rack]')).toBeVisible()
  await expect(page.locator('[data-channel=rack] strong')).not.toContainText('—')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
  await capture(page, '05-batarya-mobil')
  await page.getByRole('button', { name: 'Fotoğraf', exact: true }).click()
  await expect(page.locator('.field-image img')).toBeVisible()
  expect(new URL(page.url()).searchParams.get('display')).toBeNull()
  await page.getByRole('button', { name: '3B model', exact: true }).click()
  await page.getByLabel('Bakış noktası').selectOption('weather')
  await page.getByRole('button', { name: '3B ekipmanı aç' }).click()
  await expect(assembly).toHaveAttribute('data-assembly', 'weather')
  await expect(assembly.locator('[data-pin=poa]')).toHaveAttribute('aria-pressed', 'true')
  expect(errors).toEqual([])
})

test('shading and inverter cooling use the current simulation frame on the opened 3D part', async ({ page }) => {
  test.setTimeout(95000)
  await login(page, 'en')
  const reads: string[] = [],
    writes: string[] = []
  page.on('request', (r) => {
    const path = new URL(r.url()).pathname
    if (path.endsWith('/series/query')) reads.push(path)
    if (r.method() !== 'GET' && /\/(actions|commands|ingest)\//.test(path)) writes.push(path)
  })
  await page.goto(start)
  const assembly = page.locator('[data-assembly]')
  await expect(assembly).toHaveAttribute('data-state', 'ready', { timeout: 25000 })
  await page.getByRole('button', { name: 'Simulation', exact: true }).click()
  await expect(page.locator('.solar-lab')).toBeVisible()
  const mark = reads.length
  async function run(id: string, action: string, zone: Zone) {
    await page.getByRole('combobox', { name: 'Scenario', exact: true }).selectOption(id)
    await page.getByRole('button', { name: 'Run simulation' }).click()
    await page.getByRole('button', { name: 'Pause playback' }).click()
    await page.getByRole('slider', { name: 'Simulation minute' }).fill('30')
    await page.getByRole('button', { name: action }).click()
    await expect(assembly).toHaveAttribute('data-assembly', zone)
    await expect(assembly).toHaveAttribute('data-state', 'ready')
    await expect(page.locator('.source-line')).toHaveText('Scenario model · 30 min')
  }
  await run('shade', 'Compare string currents', 'array')
  await expect(assembly.locator('.part-note')).toContainText('Modelled string B current loss 70%')
  await expect(assembly.locator('[data-pin=stringB]')).toHaveAttribute('aria-pressed', 'true')
  await capture(page, '06-golgelenme-senaryosu', '.twin-workspace')
  await assembly.locator('[data-layout-choice=section]').click()
  await expect(assembly).toHaveAttribute('data-layout', 'section')
  await assembly.locator('[data-layer-label=cells]').click()
  await expect(assembly).toHaveAttribute('data-layer', 'cells')
  await expect(assembly.locator('.part-note')).toContainText('Modelled string B current loss 70%')
  const shadePin = assembly.locator('[data-pin=stringB] b')
  const shadedCurrent = parseFloat((await shadePin.textContent())!)
  await page.getByRole('slider', { name: 'Simulation minute' }).fill('0')
  await expect(assembly.locator('.part-note')).not.toContainText('Modelled string B current loss')
  expect(parseFloat((await shadePin.textContent())!)).toBeGreaterThan(shadedCurrent)
  await run('cooling', 'Inspect inverter temperature', 'inverter')
  await expect(assembly.locator('.part-note')).toContainText('Modelled heatsink temperature')
  const pin = assembly.locator('[data-pin=sink] b')
  expect(parseFloat((await pin.textContent())!)).toBeGreaterThan(65)
  await page.getByRole('slider', { name: 'Simulation minute' }).fill('0')
  await expect(assembly.locator('.part-note')).not.toContainText('Modelled heatsink temperature')
  expect(reads.slice(mark)).toEqual([])
  expect(writes).toEqual([])
})

test('a missing equipment file returns to the same tagged photo and the model can be reopened', async ({ page }) => {
  await login(page, 'en')
  const url = '**/inverter-*.glb'
  await page.route(url, (r) => r.fulfill({ status: 503, body: 'Unavailable' }))
  await page.goto(start)
  await expect(page.getByRole('status').filter({ hasText: '3D equipment is unavailable' })).toBeVisible()
  await expect(page.locator('[data-pin=sink]')).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('[data-channel=sink]')).toHaveAttribute('aria-pressed', 'true')
  await page.unroute(url)
  await page.getByRole('button', { name: '3D equipment', exact: true }).click()
  await expect(page.locator('[data-assembly=inverter]')).toHaveAttribute('data-state', 'ready')
  await expect(page.getByRole('status').filter({ hasText: '3D equipment is unavailable' })).toHaveCount(0)
})

test('Atlas keeps the shared exterior and a surface hit in the Plants yard opens its equipment', async ({ page }) => {
  test.setTimeout(95000)
  await login(page, 'en')
  const models: string[] = []
  page.on('request', (request) => {
    const path = new URL(request.url()).pathname
    if (/\/(inverter|array|storage|grid|weather)-[\w-]+\.glb$/.test(path)) models.push(path)
  })
  await page.goto('/atlas?site=demo-ges&equipment=generator-1')
  await expect(page.locator('.atlas-place [data-model=illustrative]')).toHaveAttribute('data-state', 'ready', {
    timeout: 25000,
  })
  await expect(page.locator('[data-assembly], [data-layout-choice]')).toHaveCount(0)
  await page.goto('/plants?site=demo-ges&equipment=generator-1')
  await page.getByRole('button', { name: '3D model', exact: true }).click()
  await page.getByLabel('Viewpoint').selectOption('inverter')
  const canvas = page.locator('.orbit canvas')
  await expect(page.locator('.pin-origin [data-pin=pv]')).toBeVisible()
  expect(models).toEqual([])
  const box = await canvas.boundingBox()
  await canvas.dblclick({ position: { x: box!.width * 0.5, y: box!.height * 0.55 } })
  const equipment = page.locator('[data-assembly=inverter]')
  await expect(equipment).toHaveAttribute('data-state', 'ready', { timeout: 25000 })
  expect(models).toHaveLength(1)
  await page.getByRole('button', { name: 'Labels', exact: true }).click()
  await expect(equipment.locator('[data-pin]')).toHaveCount(0)
  await page.getByRole('button', { name: 'Labels', exact: true }).click()
  await expect(equipment.locator('[data-pin=sink]')).toBeVisible()
})

test('five internal sections separate in place and let the operator inspect each physical layer', async ({
  page,
}) => {
  test.setTimeout(130000)
  await login(page)
  await page.setViewportSize({ width: 1536, height: 1024 })
  const errors: string[] = [],
    models: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('request', (r) => {
    const url = new URL(r.url())
    if (/\/(array|grid|inverter|storage|weather)-[\w-]+\.glb$/.test(url.pathname)) models.push(url.pathname)
  })
  const at = new Date(Date.now() - 20000).toISOString()
  await page.goto(
    '/plants?' +
      new URLSearchParams({ site: 'demo-ges', equipment: 'generator-1', inspect: 'mv', display: 'section', at })
  )
  const model = page.locator('[data-assembly]')
  const arrangements = [
    ['grid', 'mv', 'hv', 'Trafo sargı kesiti', '11-trafo-sargi'],
    ['inverter', 'pv', 'terminals', 'İnvertör güç modülü', '12-guc-modulu'],
    ['storage', 'rack', 'harness', 'Prizmatik hücre çekmecesi', '13-hucre-cekmecesi'],
    ['array', 'stringB', 'cells', 'PV modül laminatı', '14-panel-laminati'],
    ['weather', 'poa', 'detector', 'Piranometre optik kesiti', '15-piranometre'],
  ] as const
  for (const [zone, sensor, referenceLayer, title, filename] of arrangements) {
    if (zone !== 'grid') await page.locator('[data-zone=' + zone + ']').click()
    await expect(model).toHaveAttribute('data-assembly', zone)
    await expect(model).toHaveAttribute('data-state', 'ready', { timeout: 25000 })
    await expect(model).toHaveAttribute('data-layout', 'section')
    await expect(model).toHaveAttribute('data-lighting', 'hdr', { timeout: 20000 })
    await expect(model.locator('.model-caption')).toContainText(title)
    await expect(page.locator('[data-channel=' + sensor + ']')).toHaveAttribute('aria-pressed', 'true')
    const pin = model.locator('[data-pin=' + sensor + ']')
    await expect(pin).toBeVisible()
    await expect(pin.locator('b')).not.toContainText('—')
    const mark = models.length
    const select = model.getByLabel('İç katman')
    const options = await select
      .locator('option')
      .evaluateAll((options) => options.map((o) => (o as HTMLOptionElement).value))
    expect(options).toHaveLength(5)
    await model.getByRole('slider', { name: 'Katman açıklığı' }).fill('80')
    await expect(model.getByRole('status')).toHaveText('80%')
    await expect(model.locator('[data-layer-label]')).toHaveCount(4)
    await capture(page, filename)
    if (zone === 'grid') {
      const dot = await model.locator('[data-layer-dot=core]').boundingBox()
      expect(dot).toBeTruthy()
      await page.mouse.click(dot!.x + dot!.width / 2, dot!.y + dot!.height / 2)
      await expect(model).toHaveAttribute('data-layer', 'core')
      await model.locator('.assembly-canvas').press('Escape')
    }
    await model.locator('[data-layer-label=' + referenceLayer + ']').click()
    await expect(model).toHaveAttribute('data-layer', referenceLayer)
    await model.locator('.assembly-canvas').press('Escape')
    for (const id of options.slice(1)) {
      await select.selectOption(id)
      await expect(model).toHaveAttribute('data-layer', id)
      await expect(model.locator('[data-pin]')).toHaveCount(id === referenceLayer ? 1 : 0)
      if (zone === 'array' && id === 'back') await capture(page, '17-panel-arka-yuzu')
      if (zone === 'inverter' && id === 'dies') await capture(page, '18-yari-iletken')
    }
    await model.locator('.assembly-canvas').press('Escape')
    await expect(model).toHaveAttribute('data-layer', 'all')
    expect(models.length).toBe(mark)
    expect(new URL(page.url()).searchParams.get('at')).toBe(at)
  }
  await page.setViewportSize({ width: 390, height: 844 })
  await expect(model.locator('[data-pin=poa]')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
  await capture(page, '16-optik-kesit-mobil')
  await model.locator('[data-layout-choice=cutaway]').click()
  await expect(model).toHaveAttribute('data-layout', 'cutaway')
  expect(new URL(page.url()).searchParams.get('display')).toBe('3d')
  await model.locator('[data-layout-choice=section]').click()
  await expect(page).toHaveURL(/display=section/)
  expect(new Set(models).size).toBe(5)
  expect(errors).toEqual([])
})

test('equipment layers remain available with studio lighting when the photographic light file is unavailable', async ({
  page,
}) => {
  await login(page, 'en')
  await page.route('**/inspection-light*.hdr*', (r) => r.fulfill({ status: 503, body: 'Unavailable' }))
  await page.goto('/plants?site=demo-ges&equipment=generator-1&inspect=poa&display=section')
  const model = page.locator('[data-assembly=weather]')
  await expect(model).toHaveAttribute('data-lighting', 'studio')
  await expect(model.locator('[data-pin=poa]')).toBeVisible()
  await model.getByLabel('Internal layer').selectOption({ label: 'Inner glass dome' })
  await expect(model).toHaveAttribute('data-layer', 'inner')
  await expect(page.locator('[data-channel=poa]')).toHaveAttribute('aria-pressed', 'true')
})

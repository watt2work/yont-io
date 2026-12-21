// Validate the diagram everywhere. Repository builds also check the installation it describes.
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { existsSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, relative, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const web = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const root = resolve(web, '..')
const read = name => JSON.parse(readFileSync(resolve(web, name), 'utf8'))
const { nodes, views, glossary } = read('src/topology/catalog.json')
const lockPath = 'topology-inputs.json'
const record = process.argv.includes('--record')
const inRepo = existsSync(resolve(root, 'pyproject.toml'))
const signature = {}
const used = new Set()
const binary = new Set(['glb', 'hdr', 'webp', 'png', 'jpg', 'woff2'])
// Windows checkouts may convert text files to CRLF; hash the LF form the lock was recorded with.
function normalized(file) {
  const data = readFileSync(file)
  return binary.has(file.split('.').pop()) ? data : Buffer.from(data.toString('utf8').replaceAll('\r\n', '\n'))
}
const ids = list => new Set(list).size === list.length
function bilingual(value) {
  if (typeof value === 'string') assert(value.trim())
  else assert(value?.tr?.trim() && value?.en?.trim(), 'Missing Turkish or English diagram text')
}

assert(views.length && ids(views.map(view => view.id)), 'Repeated or missing diagram view')
for (const node of Object.values(nodes)) {
  for (const field of ['name', 'caption', 'description']) bilingual(node[field])
  assert(node.interface?.trim() && node.records?.trim(), 'Missing component interface or records')
  bilingual(node.boundary)
  assert(node.icon)
}
assert(glossary?.length && ids(glossary.map(entry => entry.term)))
for (const entry of glossary) bilingual(entry.meaning)
for (const view of views) {
  for (const field of ['name', 'description', 'direction']) bilingual(view[field])
  assert(view.guide?.length)
  for (const step of view.guide) { bilingual(step.title); bilingual(step.detail) }
  const order = new Map()
  for (const [index, layer] of view.layers.entries()) {
    bilingual(layer.name)
    assert(layer.nodes.length)
    for (const id of layer.nodes) {
      assert(Object.hasOwn(nodes, id) && !order.has(id), view.id + ': invalid node ' + id)
      order.set(id, index)
      used.add(id)
    }
  }
  assert(order.has(view.initial) && view.facilityNodes.every(id => order.has(id)))
  assert(ids(view.links.map(link => JSON.stringify([link.from, link.to]))))
  const connected = new Set()
  for (const edge of view.links) {
    bilingual(edge.label)
    if (edge.testOnly !== undefined) assert.equal(typeof edge.testOnly, 'boolean')
    assert(order.get(edge.from) < order.get(edge.to), view.id + ': invalid directed connection ' + edge.from + ' -> ' + edge.to)
    connected.add(edge.from)
    connected.add(edge.to)
  }
  assert.equal(connected.size, order.size, view.id + ': disconnected component')
  assert(view.inputs.length && ids(view.inputs))
  if (inRepo) {
    const hash = createHash('sha256')
    for (const input of [...view.inputs].sort()) {
      const file = resolve(root, input)
      assert.equal(relative(root, file).replaceAll('\\', '/'), input)
      assert(existsSync(file), view.id + ': missing topology source ' + input)
      hash.update(input).update('\0').update(normalized(file)).update('\0')
    }
    signature[view.id] = hash.digest('hex')
  }
}
assert.equal(used.size, Object.keys(nodes).length, 'Unused diagram component')
if (record || process.argv.includes('--require-sources')) assert(inRepo, 'Run the topology review in the full repository')
if (record) {
  writeFileSync(resolve(web, lockPath), JSON.stringify(signature, null, 2) + '\n')
} else if (inRepo) {
  const expected = read(lockPath)
  const changed = Object.keys({ ...expected, ...signature }).filter(id => expected[id] !== signature[id])
  assert(!changed.length, 'Review the Administration topology for ' + changed.join(', ') +
    '. Update its nodes, connections and text, then run npm --prefix web run topology:review.')
}
console.log(inRepo ? 'Topology graph and deployment inputs verified.' : 'Topology graph verified in the standalone web build.')

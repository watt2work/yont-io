import type { Plant } from '../1-equipment'
import { flatten, logPlantChange, type RecordBook } from './records'

// Layer 6 · Records. A light approval flow for plant changes: someone proposes one or more field changes with a reason,
// someone else approves or rejects them. An approved proposal is applied to the plant and written to the change log with
// both names. Changes made straight on the equipment page still go through without it; this is for the ones that
// should have a second pair of eyes.

export type ProposedChange = { what: string; from: string; to: string }
export type ProposalStatus = 'open' | 'approved' | 'rejected'
export type Proposal = {
  id: string
  at: string
  who: string
  title: string
  why: string
  changes: ProposedChange[]
  status: ProposalStatus
  decided?: { by: string; at: string; note?: string }
}
/** Why a decision could not be made: the proposer cannot approve their own proposal; a field changed since it was
 * proposed; a value no longer fits its field; the proposal is already decided. */
export type DecisionProblem = 'own' | 'stale' | 'invalid' | 'closed'

/** Field paths of a plant that a proposal can change, with their current values. */
export const editableFields = (plant: Plant) => flatten(plant)

type Step = string | number
const pathSteps = (path: string): Step[] =>
  path.split('.').flatMap((part) => {
    const out: Step[] = []
    const name = /^[^[]*/.exec(part)?.[0] ?? ''
    if (name) out.push(name)
    for (const match of part.matchAll(/\[(\d+)\]/g)) out.push(Number(match[1]))
    return out
  })

/** A field's new value read the way its current value is typed: a number must read as a number, true/false for a flag. */
export function readValue(current: unknown, text: string): { ok: true; value: unknown } | { ok: false } {
  const trimmed = text.trim()
  if (typeof current === 'number') {
    const value = Number(trimmed.replace(',', '.'))
    return trimmed !== '' && Number.isFinite(value) ? { ok: true, value } : { ok: false }
  }
  if (typeof current === 'boolean') return trimmed === 'true' || trimmed === 'false' ? { ok: true, value: trimmed === 'true' } : { ok: false }
  return typeof current === 'string' ? { ok: true, value: trimmed } : { ok: false }
}

/** The plant with one field set; null when the path does not lead to a value or the text does not fit it. */
export function setField(plant: Plant, path: string, text: string): Plant | null {
  const steps = pathSteps(path)
  if (!steps.length) return null
  const put = (node: unknown, i: number): unknown => {
    if (node === null || typeof node !== 'object') return undefined
    const key = steps[i]
    const holder = node as Record<Step, unknown>
    if (!(key in holder)) return undefined
    if (i === steps.length - 1) {
      const read = readValue(holder[key], text)
      if (!read.ok) return undefined
      return Array.isArray(node) ? node.map((item, n) => (n === key ? read.value : item)) : { ...holder, [key]: read.value }
    }
    const inner = put(holder[key], i + 1)
    if (inner === undefined) return undefined
    return Array.isArray(node) ? node.map((item, n) => (n === key ? inner : item)) : { ...holder, [key]: inner }
  }
  const next = put(plant, 0)
  return next === undefined ? null : (next as Plant)
}

let counter = 0
/** A proposal of field changes; each keeps the value it had when proposed. Unknown fields and values that do not fit
 * are left out and returned. */
export function propose(book: RecordBook, plant: Plant, entry: { at: string; who: string; title: string; why: string; changes: { what: string; to: string }[] }) {
  const fields = flatten(plant)
  const changes: ProposedChange[] = [], rejected: string[] = []
  for (const change of entry.changes) {
    if (!(change.what in fields) || !setField(plant, change.what, change.to)) rejected.push(change.what)
    else changes.push({ what: change.what, from: fields[change.what], to: change.to.trim() })
  }
  if (!changes.length) return { book, rejected }
  const proposal: Proposal = {
    id: `P-${entry.at.replace(/\D/g, '').slice(0, 14)}-${(counter++).toString(36)}`, at: entry.at, who: entry.who, title: entry.title.trim(),
    why: entry.why.trim(), changes, status: 'open',
  }
  return { book: { ...book, proposals: [...(book.proposals ?? []), proposal] }, rejected }
}

/** Fields of an open proposal whose value changed since it was proposed. */
export function staleChanges(plant: Plant, proposal: Proposal) {
  const fields = flatten(plant)
  return proposal.changes.filter((change) => fields[change.what] !== change.from).map((change) => change.what)
}

const same = (a: string, b: string) => a.trim().toLocaleLowerCase('tr') === b.trim().toLocaleLowerCase('tr')

/** Approve: apply the changes to the plant and log them with the proposer, the approver and the reason. Refused for
 * the proposer, for a field changed since, or for a value that no longer fits. */
export function approve(book: RecordBook, plant: Plant, id: string, by: string, at: string, note?: string): { book: RecordBook; plant: Plant; problem?: DecisionProblem } {
  const proposal = (book.proposals ?? []).find((item) => item.id === id)
  if (!proposal || proposal.status !== 'open') return { book, plant, problem: 'closed' }
  if (same(proposal.who, by)) return { book, plant, problem: 'own' }
  if (staleChanges(plant, proposal).length) return { book, plant, problem: 'stale' }
  let next: Plant = plant
  for (const change of proposal.changes) {
    const set = setField(next, change.what, change.to)
    if (!set) return { book, plant, problem: 'invalid' }
    next = set
  }
  const why = `${proposal.title}: ${proposal.why} (${proposal.id}; ${proposal.who} → ${by})`
  const decided = { by, at, ...(note ? { note } : {}) }
  const logged = logPlantChange(book, plant, next, by, at, why)
  return {
    book: { ...logged, proposals: (logged.proposals ?? []).map((item) => (item.id === id ? { ...item, status: 'approved' as const, decided } : item)) },
    plant: next,
  }
}

export function reject(book: RecordBook, id: string, by: string, at: string, note?: string): RecordBook {
  return {
    ...book,
    proposals: (book.proposals ?? []).map((item) =>
      item.id === id && item.status === 'open' ? { ...item, status: 'rejected' as const, decided: { by, at, ...(note ? { note } : {}) } } : item),
  }
}

/** Open proposals first, oldest first among them; then decided ones, newest first. */
export const proposalOrder = (proposals: readonly Proposal[]) =>
  [...proposals].sort((a, b) => Number(a.status !== 'open') - Number(b.status !== 'open') || (a.status === 'open' ? a.at.localeCompare(b.at) : b.at.localeCompare(a.at)))

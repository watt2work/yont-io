// Settings stay in this browser only. A stored value that no longer has the expected shape is replaced by the default;
// top-level fields it lacks are filled from the default first.
const PREFIX = 'bess-twin.v1.'

export function restore<T extends object>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(PREFIX + key)
    if (!raw) return fallback
    // Fields added since the value was saved come from the default, so an older save keeps the user's edits.
    const value = { ...fallback, ...(JSON.parse(raw) as T) }
    return sameShape(value, fallback) ? value : fallback
  } catch {
    return fallback
  }
}
export function save(key: string, value: unknown) {
  try {
    localStorage.setItem(PREFIX + key, JSON.stringify(value))
    return true
  } catch {
    return false
  }
}
function sameShape(value: unknown, model: unknown): boolean {
  if (typeof model !== 'object' || model === null) return typeof value === typeof model
  if (typeof value !== 'object' || value === null) return false
  return Object.keys(model).every((key) => key === 'datasheets' || sameShape((value as Record<string, unknown>)[key], (model as Record<string, unknown>)[key]))
}

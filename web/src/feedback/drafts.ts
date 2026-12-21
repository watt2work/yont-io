import type { LocalFile } from './model'

export type Draft = {
  id: string
  title: string
  description: string
  kind: string
  module: string
  site: string
  equipment: string
  existing: string[]
  revision: number
  sent: boolean
}
export const draftKey = (enterprise: string, subject: string, scope: string, item?: string) =>
  'yont-io.feedback.v1.' + JSON.stringify([enterprise, subject, scope, item ?? 'new'])
export function readText(key: string): Draft | undefined {
  try {
    const value = JSON.parse(localStorage.getItem(key) || 'null')
    return value && typeof value.id === 'string' ? value : undefined
  } catch {
    return undefined
  }
}
let connection: Promise<IDBDatabase> | undefined
function database() {
  if (!connection)
    connection = new Promise<IDBDatabase>((resolve, reject) => {
      const open = indexedDB.open('yont-io-feedback-drafts', 1)
      open.onupgradeneeded = () => open.result.createObjectStore('files')
      open.onsuccess = () => resolve(open.result)
      open.onerror = () => {
        connection = undefined
        reject(open.error)
      }
    })
  return connection
}
export async function readFiles(key: string): Promise<LocalFile[]> {
  const db = await database()
  return new Promise((resolve, reject) => {
    const get = db.transaction('files').objectStore('files').get(key)
    get.onsuccess = () => resolve(get.result ?? [])
    get.onerror = () => reject(get.error)
  })
}
export async function writeFiles(key: string, files: LocalFile[]) {
  const db = await database()
  return new Promise<void>((resolve, reject) => {
    const tx = db.transaction('files', 'readwrite')
    if (files.length) tx.objectStore('files').put(files, key)
    else tx.objectStore('files').delete(key)
    tx.oncomplete = () => resolve()
    tx.onabort = () => reject(tx.error)
    tx.onerror = () => reject(tx.error)
  })
}

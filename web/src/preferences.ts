import { computed, ref, watchEffect } from 'vue'
import { demoBuild } from './distribution'
import { installOverlayScrollbar } from './ui/overlayScrollbar'

export type Language = 'en' | 'tr'
export type Theme = 'dark' | 'light'

// The blocking bootstrap in index.html has already applied saved choices before paint.
const root = document.documentElement
// Süzülen kaydırma tutamağı (kök kaydırma yerel kalır); kalıcı görünüm tercihleriyle birlikte kurulur.
installOverlayScrollbar()
export const language = ref<Language>(root.lang === 'tr' ? 'tr' : 'en')
export const theme = ref<Theme>(root.dataset.theme === 'light' ? 'light' : 'dark')
export const locale = computed(() => language.value === 'tr' ? 'tr-TR' : 'en-GB')

function persist(key: string, value: string) {
  try { localStorage.setItem(key, value) } catch { /* Preferences still apply to this tab. */ }
}

export function toggleTheme() {
  theme.value = theme.value === 'dark' ? 'light' : 'dark'
  persist('yont-io.theme', theme.value)
}

export function toggleLanguage() {
  language.value = language.value === 'en' ? 'tr' : 'en'
  persist('yont-io.language', language.value)
}

watchEffect(() => {
  root.lang = language.value
  root.dataset.theme = theme.value
}, { flush: 'sync' })

window.addEventListener('storage', event => {
  if (event.storageArea !== window.localStorage) return
  if (event.key === null || event.key === 'yont-io.theme') theme.value = event.newValue === 'light' ? 'light' : 'dark'
  if (event.key === null || event.key === 'yont-io.language') language.value = event.newValue === 'en' || event.newValue === 'tr' ? event.newValue : demoBuild ? 'tr' : 'en'
})

import { computed, onBeforeUnmount, ref } from 'vue'

// One sidebar state for the whole shell: collapsed to an icon rail (remembered), or a drawer below 1024px.
const key = 'yont-io.sidebar'
type Choice = 'expanded' | 'collapsed'

function stored(): Choice | null {
  try {
    const value = localStorage.getItem(key)
    return value === 'expanded' || value === 'collapsed' ? value : null
  } catch {
    return null
  }
}

const choice = ref<Choice | null>(stored())
const drawerOpen = ref(false)
const query = window.matchMedia('(max-width: 1023px)')
const drawerMode = ref(query.matches)
query.addEventListener('change', event => {
  drawerMode.value = event.matches
  if (!event.matches) drawerOpen.value = false
})
window.addEventListener('storage', event => {
  if (event.storageArea === window.localStorage && (event.key === null || event.key === key)) choice.value = stored()
})

/** Home, Atlas and Map start collapsed until the person makes their own choice. */
export function useSidebar(defaultRail: () => boolean = () => false) {
  const rail = computed(() => !drawerMode.value && (choice.value ? choice.value === 'collapsed' : defaultRail()))
  const expanded = computed(() => (drawerMode.value ? drawerOpen.value : !rail.value))
  function toggle() {
    if (drawerMode.value) {
      drawerOpen.value = !drawerOpen.value
      return
    }
    choice.value = rail.value ? 'expanded' : 'collapsed'
    try {
      localStorage.setItem(key, choice.value)
    } catch {
      /* The choice still applies to this tab. */
    }
  }
  const close = () => {
    drawerOpen.value = false
  }
  onBeforeUnmount(close)
  return { rail, expanded, drawerMode, drawerOpen, toggle, close }
}

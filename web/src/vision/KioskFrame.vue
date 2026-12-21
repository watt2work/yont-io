<script setup lang="ts">
import FeedbackLauncher from '../feedback/Launcher.vue'
import { onMounted, onBeforeUnmount, ref } from 'vue'
import { Expand, Minimize, X } from 'lucide-vue-next'
import { t } from '../i18n'
import { session } from '../api'
const fullscreenAvailable = document.fullscreenEnabled
let enteredFullscreen = false
defineProps<{ title: string; context?: string }>()
const emit = defineEmits<{ close: [] }>()
const dialog = ref<HTMLDialogElement>(),
  full = ref(false)
function sync() {
  full.value = Boolean(document.fullscreenElement)
  if (!full.value) enteredFullscreen = false
}
async function fullscreen() {
  if (full.value) await document.exitFullscreen().catch(() => {})
  else {
    try {
      await document.documentElement.requestFullscreen()
      enteredFullscreen = true
    } catch {
      /* Browser or embedding permissions can restrict native fullscreen. */
    }
  }
}
onMounted(() => {
  dialog.value?.showModal()
  sync()
  document.addEventListener('fullscreenchange', sync)
})
onBeforeUnmount(() => {
  document.removeEventListener('fullscreenchange', sync)
  dialog.value?.close()
  if (enteredFullscreen && document.fullscreenElement) void document.exitFullscreen().catch(() => {})
})
</script>
<template>
  <Teleport to="body"
    ><dialog ref="dialog" class="vd-kiosk" :aria-label="title" @cancel.prevent="emit('close')">
      <header class="vd-toolbar">
        <div>
          <small>{{
            [
              context,
              session?.synthetic ? t(session.simulation === 'fleet-demo' ? 'Canlı demo' : 'Sentetik tekrar') : '',
            ]
              .filter(Boolean)
              .join(' · ')
          }}</small>
          <h1>{{ title }}</h1>
        </div>
        <div class="vd-actions">
          <FeedbackLauncher module="vision"/>
          <slot name="tools" />
          <button type="button"
            v-if="fullscreenAvailable"
            @click="fullscreen"
            :aria-label="t(full ? 'Tam ekrandan çık' : 'Tam ekran')"
            :title="t(full ? 'Tam ekrandan çık' : 'Tam ekran')"
          >
            <component :is="full ? Minimize : Expand" />
          </button>
          <button type="button" @click="emit('close')"><X />{{ t('Kiosktan çık') }}</button>
        </div>
      </header>
      <slot /></dialog
  ></Teleport>
</template>

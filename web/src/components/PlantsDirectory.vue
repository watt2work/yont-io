<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import type { PlatformSite } from '../platform'
import PlantsFleet from '../plants/PlantsFleet.vue'
defineProps<{ sites: PlatformSite[]; loading: boolean; atlasPicker?: boolean }>()
const emit = defineEmits<{ close: []; pick: [site: string, equipment?: string] }>()
const dialog = ref<HTMLDialogElement>()
let opener: HTMLElement | null = null
onMounted(() => {
  opener = document.activeElement instanceof HTMLElement ? document.activeElement : null
  dialog.value?.showModal()
})
onBeforeUnmount(() => {
  dialog.value?.close()
  if (opener?.isConnected) opener.focus({ preventScroll: true })
})
</script>
<template>
  <dialog ref="dialog" class="plants-dialog" aria-labelledby="fleet-plant-title" @cancel.prevent="emit('close')" @click="($event.target === dialog) && emit('close')">
    <PlantsFleet :sites="sites" :loading="loading" :atlas-picker="atlasPicker" @close="emit('close')" @pick="(site, equipment) => emit('pick', site, equipment)" />
  </dialog>
</template>
<style scoped>
.plants-dialog { margin:auto; padding:0; width:min(1070px,calc(100vw - 32px)); max-height:90dvh; color:var(--text); background:var(--panel); border:1px solid var(--control-line); border-radius:12px; box-shadow:0 18px 64px #07102155; overflow:auto; }
.plants-dialog::backdrop { background:#071223aa; }
@media(max-width:720px) { .plants-dialog { width:calc(100vw - 16px); max-height:92dvh; } }
</style>

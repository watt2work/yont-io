<script setup lang="ts">
// The battery storage plant's digital twin. It runs on its own representative plant and scenarios in the browser
// and sends no commands to the plant.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { Asset } from '../../api'
import { useLoad } from '../../context'
import type { StationPin } from '../transformer/scene'
import { readStations, unreadStations } from '../transformer/stations'
import App from './app/App.vue'
import './app/app.css'
import type { TwinFeed } from './app/feed'
// A host screen (the solar plant's battery) may name the site and feed it its power, charge and rack temperature.
// On the Plants page a storage plant's block transformers come as `stations`, each with the block it serves (1-based).
const props = defineProps<{demonstration?:boolean; siteName?:string; feed?:TwinFeed; stations?: Asset[]; blocks?: Record<string, number>; at?: number | null}>()
const route = useRoute(), router = useRouter()
const blockOf = (asset: Asset) => props.blocks?.[asset.id]
const clock = ref(Date.now())
const reads = useLoad(signal => props.stations?.length
  ? readStations(props.stations, props.at ?? clock.value, signal, blockOf) : Promise.resolve([]))
const stations = computed<StationPin[]>(() => reads.data.value ?? unreadStations(props.stations ?? [], blockOf))
function openStation(id: string) {
  void router.replace({ name: 'plants', query: { ...route.query, equipment: id } })
}
let timer: number | undefined
// The verdicts are read again every 15 s, as the transformer view does.
function refresh() {
  if (props.at != null || document.visibilityState !== 'visible' || reads.loading.value) return
  clock.value = Date.now()
  reads.refresh()
}
onMounted(() => { if (props.stations?.length) timer = window.setInterval(refresh, 15000) })
onBeforeUnmount(() => window.clearInterval(timer))
</script>

<template>
  <div class="storage-twin"><App :demonstration="demonstration" :site-name="siteName" :feed="feed" :stations="stations" @station="openStation"/></div>
</template>

<style scoped>
.storage-twin { min-width: 0; border-radius: 10px; overflow: hidden; }
</style>

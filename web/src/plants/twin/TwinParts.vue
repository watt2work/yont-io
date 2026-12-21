<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, provide, ref } from 'vue'
import { ArrowRight, Expand, Minimize } from 'lucide-vue-next'
import { t } from '../../i18n'
import { partCardPlace } from './partCard'
import type { PartCard, PartLinks, PartSignal } from './types'
import './twin.css'
// The "Santral bileşenleri" view every plant shares: the part cards (a list on phones), and a second titled row of
// cards where the plant has one (the HES station auxiliaries), then the part's model beside its detail (name,
// description, related sensors and the plant's own extras), then the plant's relation links and the slot below.
// Strings arrive translated. `caption` and `enlarge` are for models that bring no overlay of their own. A part picked
// in the model shows its card in the detail column, in place of the part's detail (twin/partCard.ts).
const props = defineProps<{ parts: readonly PartCard[]; part: string; title: string; description: string; signalsTitle: string
  signals: readonly PartSignal[]; selected: string; caption?: string; enlarge?: boolean
  extra?: { title: string; parts: readonly PartCard[] }; links?: readonly PartLinks[] }>()
const emit = defineEmits<{ part: [id: string]; select: [id: string] }>()
const view = ref<HTMLElement>(), full = ref(false), pickPlace = ref<HTMLElement>()
const linkRows = computed(() => (props.links ?? []).filter(row => row.parts.length))
provide(partCardPlace, { target: pickPlace, back: () => props.title })
function toggleFull() {
  if (document.fullscreenElement) void document.exitFullscreen()
  else void view.value?.requestFullscreen?.().catch(() => undefined)
}
function onFullscreen() { full.value = !!view.value && document.fullscreenElement === view.value }
onMounted(() => document.addEventListener('fullscreenchange', onFullscreen))
onBeforeUnmount(() => document.removeEventListener('fullscreenchange', onFullscreen))
</script>
<template>
  <section class="twin-parts" :data-part="part">
    <div class="twin-part-sheet" role="group" :aria-label="t('Santral bileşenleri')">
      <button v-for="card in parts" :key="card.id" type="button" :data-part-id="card.id" :aria-pressed="part===card.id" @click="emit('part',card.id)">
        <img v-if="card.image" alt="" :src="card.image" loading="lazy"/><component :is="card.icon" v-else-if="card.icon" :size="18"/><span>{{ card.name }}</span>
      </button>
      <template v-if="extra?.parts.length">
        <h4 class="twin-part-sheet-title">{{ extra.title }}</h4>
        <button v-for="card in extra.parts" :key="card.id" type="button" :data-part-id="card.id" :aria-pressed="part===card.id" @click="emit('part',card.id)">
          <img v-if="card.image" alt="" :src="card.image" loading="lazy"/><component :is="card.icon" v-else-if="card.icon" :size="18"/><span>{{ card.name }}</span>
        </button>
      </template>
    </div>
    <label class="twin-part-picker">{{ t('Seçili bileşen') }}
      <select :value="part" @change="emit('part',($event.target as HTMLSelectElement).value)">
        <option v-for="card in parts" :key="card.id" :value="card.id">{{ card.name }}</option>
        <optgroup v-if="extra?.parts.length" :label="extra.title"><option v-for="card in extra.parts" :key="card.id" :value="card.id">{{ card.name }}</option></optgroup>
      </select>
    </label>
    <div class="twin-part-body">
      <div ref="view" class="twin-part-view">
        <slot name="model"/>
        <button v-if="enlarge" class="twin-part-enlarge" type="button" :aria-label="t(full ? 'Tam ekrandan çık' : 'Bileşen görünümünü tam ekran yap')" :title="t(full ? 'Tam ekrandan çık' : 'Tam ekran')" @click="toggleFull">
          <component :is="full ? Minimize : Expand" :size="16"/></button>
        <p v-if="caption" class="twin-part-caption">{{ caption }}</p>
      </div>
      <div class="twin-part-detail">
        <div ref="pickPlace" class="twin-part-pick"/>
        <h3>{{ title }}</h3><p>{{ description }}</p>
        <h4 v-if="signals.length">{{ signalsTitle }}</h4>
        <div v-if="signals.length" class="twin-part-signals"><button v-for="signal in signals" :key="signal.id" type="button" :data-part-signal="signal.id"
          :aria-pressed="selected===signal.id" @click="emit('select',signal.id)">
          <span><code>{{ signal.tag }}</code>{{ signal.name }}</span><b>{{ signal.value }} <small>{{ signal.unit }}</small></b>
        </button></div>
        <slot name="detail"/>
      </div>
    </div>
    <div v-for="row in linkRows" :key="row.label" class="twin-part-links">
      <span>{{ row.label }}</span>
      <button v-for="link in row.parts" :key="link.id" type="button" @click="emit('part',link.id)">{{ link.name }}<ArrowRight :size="12"/></button>
    </div>
    <slot/>
  </section>
</template>

<script setup lang="ts">
import { defineAsyncComponent, ref } from 'vue'
import TwinMast from './TwinMast.vue'
import TwinReadout from './TwinReadout.vue'
import TwinSensors from './TwinSensors.vue'
import type { TwinModel } from './types'
import type { TourStart } from '../tour/types'
import './twin.css'

const PlantTour = defineAsyncComponent(() => import('../tour/PlantTour.vue'))

// The one frame every plant opens in on the Plants page: masthead, scene panel with the readout
// strip and inspector under it, the sensor panel beside it, and the walk-through tour.
// Plants differ only in the slots: `actions` (extra masthead buttons), `notice`, `scene`, `status` (inspector line), `side` (takes the sensor
// panel's place, e.g. simulation controls) and the default slot under the workbench.
defineProps<{ model: TwinModel }>()
const emit = defineEmits<{ mode: [next: 'telemetry' | 'simulation']; select: [id: string] }>()
const touring = ref(false), start = ref<TourStart>()
/** Opens the tour: where the plant starts it, or at a tag (a component card's "see it in place"). */
function tour(at?: TourStart) { start.value = at; touring.value = true }
defineExpose({ tour })
</script>
<template>
  <section class="twin">
    <TwinMast :icon="model.icon" :name="model.name" :subtitle="model.subtitle" :modes="model.simulation !== undefined" :simulation="!!model.simulation" :history="model.history"
      :tour="model.tour?.title" :atlas="model.atlas" @mode="emit('mode',$event)" @tour="tour()"><slot name="actions"/></TwinMast>
    <slot name="notice"/>
    <div class="twin-workbench" :data-side="!!($slots.side || model.sensors)">
      <div class="twin-visual">
        <slot name="scene"/>
        <TwinReadout v-if="model.inspector" :metrics="model.metrics" :label="model.metricsLabel" :selected="model.inspector.selected"
          :tag="model.inspector.tag" :name="model.inspector.name" :value="model.inspector.value" :unit="model.inspector.unit"
          :note="model.inspector.note" :trend="model.inspector.trend" @select="emit('select',$event)"><slot name="status"/></TwinReadout>
      </div>
      <slot name="side">
        <TwinSensors v-if="model.sensors" :rows="model.sensors.rows" :selected="model.inspector?.selected ?? ''" :ready="model.sensors.ready"
          :footer="model.sensors.footer" @select="emit('select',$event)"/>
      </slot>
    </div>
    <slot/>
    <PlantTour v-if="touring && model.tour" :load="model.tour.load" :values="model.values" :motion="model.tour.motion" :simulated="model.simulated" :start="start"
      @close="touring = false" @inspect="c => { touring = false; emit('select', c) }"/>
  </section>
</template>

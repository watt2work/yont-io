import type { Component } from 'vue'
import type { RouteLocationRaw } from 'vue-router'
import type { TourPlant, Values } from '../tour/types'
export type Metric = { id: string; icon: Component; name: string; value: string; unit: string }
export type SensorRow = { id: string; tag: string; name: string; value: string; unit: string; ready: boolean; title?: string }

// What a plant tells the shared Plants shell (PlantTwin). Strings arrive translated.
// The plant's own scene, simulation and extra panels go in PlantTwin's slots.
export type TwinModel = {
  icon: Component
  name: string
  subtitle: string
  /** Telemetry/simulation switch; leave out for a plant without a simulation. */
  simulation?: boolean
  history: boolean
  /** Whole-plant walk-through: button title and the lazy plant loader. */
  tour?: { title: string; load: () => Promise<TourPlant>; motion?: boolean }
  atlas?: RouteLocationRaw
  /** Live values handed to the tour's tags. */
  values: Values
  simulated: boolean
  metrics: readonly Metric[]
  metricsLabel: string
  /** The chosen sensor shown under the scene; its status line is the `status` slot. */
  inspector?: { selected: string; tag: string; name: string; value: string; unit: string; note?: string; trend?: RouteLocationRaw }
  sensors?: { rows: readonly SensorRow[]; ready: number; footer: string }
}
export type PartCard = { id: string; name: string; image?: string; icon?: Component }
/** A row of links under the parts view: the plant's relations of the chosen card (connected parts, the systems that feed it, what it serves). */
export type PartLinks = { label: string; parts: readonly { id: string; name: string }[] }
export type PartSignal = { id: string; tag: string; name: string; value: string; unit: string }
/** The machine views' pick panel (MachinePick): what the picked part is shown with. */
export type PickScope = 'all' | 'group' | 'only'
export type PickReading = { id: string; tag: string; name: string; value: string; unit: string }

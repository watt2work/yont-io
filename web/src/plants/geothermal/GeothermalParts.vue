<script setup lang="ts">
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import { ArrowDownToLine, ArrowLeftRight, ArrowUpFromLine, Box, ChevronDown, Construction, Container, Cylinder, Droplets, Factory, Fan, Link2, MapPin, Repeat, Wind, Zap } from 'lucide-vue-next'
import { number } from '../../api'
import { t } from '../../i18n'
import TwinParts from '../twin/TwinParts.vue'
import { useCardPictures } from '../twin/cardPictures'
import type { InspectPart } from '../twin/inspect'
import type { PartCard, PartSignal } from '../twin/types'
import type { TwinValues } from '../twin/view'
import { type EquipmentId, equipment, equipmentIds, equipmentParts, isEquipment } from './equipment'
import { type ComponentId, componentOf, components, gedizParts } from './machine'
import { sensors } from './model'

/**
 * The JES "Santral bileşenleri": the turbine-generator set's components (both turbines, the generator, the couplings,
 * the oil unit) as part cards, each shown alone from the set's own model in the shared components view
 * (twin/PartsView.vue), its parts listed beside it; "Kesitte yerinde gör" opens the turbine section on it. Under them
 * the process equipment (geothermal/equipment.ts), each its own scene; "Sahada gör" opens the site where it stands.
 */
const props = defineProps<{ part: ComponentId; selected: string; values: TwinValues; motion: boolean; tags: Readonly<Record<string, string>>
  /** A part picked in the turbine section's card ("Bileşenlerde aç"): picked here on opening. */
  startPick?: string | null
  /** A process equipment card to open on (a station of the ORC cycle). */
  startEquipment?: EquipmentId | null }>()
const emit = defineEmits<{ part: [id: ComponentId]; select: [id: string]; machine: [id: ComponentId, pick: string | null]; site: [view: string] }>()
const PartsView = defineAsyncComponent(() => import('../twin/PartsView.vue'))
const icons: Record<ComponentId, typeof Fan> = { 'turbine-1': Fan, 'turbine-2': Fan, generator: Zap, coupling: Link2, lube: Droplets }
const equipmentIcons: Record<EquipmentId, typeof Fan> = { wells: ArrowUpFromLine, exchangers: ArrowLeftRight, recuperator: Repeat, condensers: Fan,
  receivers: Cylinder, feedpumps: ArrowUpFromLine, ncgvent: Wind, pentane: Container, reinjection: ArrowDownToLine, auxiliaries: Factory, steelwork: Construction }
// A process equipment card takes the view and the detail until a set component is chosen again (it has no place in the page's link).
const aux = ref<EquipmentId | null>(props.startEquipment ?? null)
const detail = computed(() => aux.value ? equipment[aux.value] : components.find(c => c.id === props.part) ?? components[0])
const content = computed(() => aux.value ? equipmentParts(aux.value) : gedizParts)
// The cards' pictures, rendered from the set and from each equipment scene (twin/cardPictures.ts); the icons stand in till then.
const pictures = useCardPictures('gediz-jes', () => [{ content: gedizParts, ids: components.map(c => c.id) },
  ...equipmentIds.map(id => ({ content: equipmentParts(id), ids: [id] }))])
const cards = computed<PartCard[]>(() => components.map(c => ({ id: c.id, name: t(c.name), icon: icons[c.id], image: pictures.value[c.id] })))
const auxCards = computed(() => ({ title: t('Süreç ekipmanı'),
  parts: equipmentIds.map(id => ({ id, name: t(equipment[id].name), icon: equipmentIcons[id], image: pictures.value[id] })) }))
/** A card: a set component goes to the page, a process equipment stays here. */
function choose(id: string) {
  if (isEquipment(id)) { if (aux.value !== id) { aux.value = id; pick.value = null; items.value = [] } return }
  if (aux.value) { aux.value = null; pick.value = null; items.value = [] }
  emit('part', id as ComponentId)
}
const signals = computed<PartSignal[]>(() => detail.value.channels.filter(id => sensors[id]).map(id => ({ id, tag: props.tags[id] ?? sensors[id].tag,
  name: t(sensors[id].name), value: number(props.values[id] ?? null, sensors[id].digits), unit: sensors[id].unit })))
// The model and this panel share one pick: a part of the chosen component, clicked in the model or chosen here.
const pick = ref<string | null>(props.startPick ?? null), items = ref<InspectPart[]>([]), listOpen = ref(false), failed = ref(false)
const pickedName = computed(() => items.value.find(p => p.id === pick.value)?.name)
watch(() => props.part, () => { aux.value = null; if (!items.value.some(p => p.id === pick.value && componentOf(p.group) === props.part)) pick.value = null })
/** A click in the model: a part of another component takes its card. */
function picked(id: string | null) {
  pick.value = id
  if (aux.value) return
  const group = id ? items.value.find(p => p.id === id)?.group : undefined
  const owner = group ? componentOf(group) : undefined
  if (owner && owner !== props.part) emit('part', owner)
}
/** "Kesitte yerinde gör": the turbine section on this component, with the picked part. */
const inPlace = () => emit('machine', props.part, pick.value)
/** "Sahada gör": the site view where the equipment stands. */
const onSite = () => aux.value && emit('site', equipment[aux.value].view)
</script>

<template>
  <TwinParts :aria-label="t('Bileşen incelemesi')" :parts="cards" :extra="auxCards" :part="aux ?? part" :title="t(detail.name)" :description="t(detail.description)"
    :signals-title="t('İlgili sensörler')" :signals="signals" :selected="selected" enlarge
    :caption="failed ? undefined : t('Temsili 3B model · sağ tık sürükle: döndür · sol: kaydır')"
    @part="choose" @select="emit('select', $event)">
    <template #model>
      <p v-if="failed" class="geo-parts-failed" role="status">{{ t('3B grafik kullanılamıyor. Ölçümler sağdaki listede.') }}</p>
      <PartsView v-else :key="aux ?? 'set'" :content="content" :scope="aux ?? part" :values="values" :motion="motion" :tags="tags" :pick="pick"
        @pick="picked" @items="items = $event" @failure="failed = true">
        <template #card>
          <button v-if="aux" class="twin-part-action" type="button" @click="onSite"><MapPin :size="15"/>{{ t('Sahada gör') }}</button>
          <button v-else class="twin-part-action" type="button" @click="inPlace"><Box :size="15"/>{{ t('Kesitte yerinde gör') }}</button>
        </template>
      </PartsView>
    </template>
    <template #detail>
      <template v-if="!failed && items.length > 1">
        <button type="button" class="twin-fold" :aria-expanded="listOpen" @click="listOpen = !listOpen">
          <ChevronDown :size="14"/>{{ t('Bileşenler') }} <small>{{ listOpen ? items.length : pickedName ? t(pickedName) : items.length }}</small>
        </button>
        <div v-show="listOpen" class="twin-chips" role="group" :aria-label="t('Bileşenler')">
          <button type="button" :aria-pressed="!pick" @click="pick = null">{{ t('Tüm grup') }}</button>
          <button v-for="item in items" :key="item.id" type="button" :aria-pressed="pick === item.id" @click="pick = item.id">{{ t(item.name) }}</button>
        </div>
      </template>
      <button v-if="aux" class="twin-part-action" type="button" @click="onSite"><MapPin :size="15"/>{{ t('Sahada gör') }}</button>
      <button v-else class="twin-part-action" type="button" @click="inPlace"><Box :size="15"/>{{ t('Kesitte yerinde gör') }}</button>
    </template>
  </TwinParts>
</template>

<style scoped>
.geo-parts-failed { display:grid; place-items:center; min-height:280px; margin:0; color:var(--dim); }
</style>

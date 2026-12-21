<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, ref, shallowRef, watch } from 'vue'
import { Box, ChevronDown, Footprints } from 'lucide-vue-next'
import { number } from '../../api'
import { t } from '../../i18n'
import { reference, type Channel, type Values } from './model'
import { partIds, parts, type MachinePart, type PartId } from './parts'
import { auxIds, auxiliaries, auxOfItem, feeders, isAux, type AuxId } from './auxiliaries'
import type { ScenarioClock } from './flowMotion'
import { usePartThumbnails } from './partThumbnails'
import { unitComponents } from './components'
import { language } from '../../preferences'
import TwinParts from '../twin/TwinParts.vue'
import type { InspectPart } from '../twin/inspect'
import type { PartsContent } from '../twin/parts'
import type { SiteContent } from '../twin/site'
import type { PartCard, PartLinks, PartSignal } from '../twin/types'

const props = defineProps<{ part:PartId; selected:Channel; values:Values; tags:Record<Channel,string>; simulation:boolean
  design?:string; designFlow:number; animated:boolean; clock?:ScenarioClock
  /** A part picked in the turbine section's card ("Bileşenlerde aç"): picked here on opening. */
  startPick?:string|null
  /** The plant has a machine-hall tour: an auxiliary's card offers to see it in place there. */
  hall?:boolean }>()
const emit = defineEmits<{ part:[PartId]; select:[Channel]; machine:[MachinePart, string|null]; tour:[tag:string] }>()
const SiteView = defineAsyncComponent(() => import('../twin/SiteView.vue'))
const PartsView = defineAsyncComponent(() => import('../twin/PartsView.vue'))
// Every component is shown on the 3D models; the drawings remain for devices without WebGL.
const pictures = import.meta.glob<string>('./media/parts/*.webp',{eager:true,import:'default'})
const picture = (id:PartId) => pictures['./media/parts/'+id+'.webp']
const thumbnails = usePartThumbnails(props.design)
// A station auxiliary (hydro/auxiliaries.ts) is a component of its own, under the machine parts: chosen here, it
// takes the view and the detail until a machine part is chosen again (it has no place in the page's link).
const aux = ref<AuxId|null>(null)
const chosenAux = computed(() => aux.value ? auxiliaries[aux.value] : undefined)
const detail = computed(() => chosenAux.value ?? parts[props.part])
const civil = computed(() => !aux.value && (props.part==='spillway' || props.part==='intake') ? props.part : null)
const machine = computed(() => aux.value || props.part==='spillway' || props.part==='intake' ? null : props.part)
/** What the components view shows: the machine part or the auxiliary. */
const scope = computed(() => aux.value ?? machine.value)
const liveError = ref(false), exteriorError = ref(false)
watch(() => props.design, () => { exteriorError.value = false })
// The models are the shared views with the plant's content: the unit's components and the auxiliaries (twin/PartsView),
// the intake and spillway on the site model or, without one, on the waterway course (twin/SiteView).
const partsContent = shallowRef<PartsContent>(), siteContent = shallowRef<SiteContent>(), courseContent = shallowRef<SiteContent>()
const siteModel = computed(() => !!civil.value && props.design==='yesilirmak-dam' && !exteriorError.value)
const unitOptions = () => ({ designFlow: props.designFlow, showFlow: () => true, clock: () => props.clock })
watch([scope, siteModel, civil], ([m, site, c]) => {
  if (m && !partsContent.value) void import('./machine').then(x => { partsContent.value = x.hydroParts(unitOptions()) })
  if (c && site && !siteContent.value) void import('./yesilirmak/site').then(x => { siteContent.value = x.yesilirmakSite })
  if (c && !site && !courseContent.value) void import('./course').then(x => { courseContent.value = x.hydroCourse(unitOptions()) })
}, { immediate: true })
// The model and this panel share one pick: a component of the chosen part, or an item of the chosen auxiliary
// ('aux:…'), clicked in the model or chosen here. The list folds away.
const pick = ref<string|null>(null), listOpen = ref(false), items = ref<InspectPart[]>([])
const named = (c:{name:string;english:string}) => language.value==='en' ? c.english : c.name
const chips = computed(() => aux.value ? items.value.map(p => ({ id: p.id, name: t(p.name) }))
  : machine.value ? Object.values(unitComponents).filter(c => c.part===machine.value).map(c => ({ id: c.id, name: named(c) })) : [])
const pickedName = computed(() => chips.value.find(c => c.id===pick.value)?.name)
function choosePick(id:string|null) { pick.value = id }
watch(() => props.startPick, id => { if (id) { aux.value = auxOfItem(id) ?? null; choosePick(id) } }, { immediate: true })
/** "Kesitte yerinde gör": the turbine section on this part, with the picked component if it is one of the unit's. */
const inPlace = () => machine.value && emit('machine', machine.value, pick.value && unitComponents[pick.value]?.part===machine.value ? pick.value : null)
/** "Salonda yerinde gör": the machine-hall tour at the auxiliary's tag (the picked item's, if one is picked). */
const pickedAux = computed(() => auxOfItem(pick.value))
const inHall = () => { const id = pickedAux.value ?? aux.value; if (id) emit('tour', auxiliaries[id].tag) }
function picked(id:string|null) {
  pick.value = id
  const c = id ? unitComponents[id] : undefined
  if (c && c.part!==props.part) emit('part', c.part)
}
/** A card or a link: a machine part goes to the page (and its link), an auxiliary stays here. */
function choose(id:string) {
  if (isAux(id)) { if (aux.value!==id) { aux.value = id; pick.value = null } return }
  aux.value = null
  emit('part', id as PartId)
}
// A part chosen elsewhere (the sensor list, the page's link) takes the view back from an auxiliary, unless the
// change came from a reading of the auxiliary's own card.
let ownSelect = false
function select(id:string) { ownSelect = true; emit('select', id as Channel); void nextTick(() => { ownSelect = false }) }
watch(() => props.part, id => {
  if (!ownSelect) aux.value = null
  const c = pick.value ? unitComponents[pick.value] : undefined
  if (c && c.part!==id) pick.value = null
})
const cards = computed<PartCard[]>(() => partIds.map(id => ({ id, name: t(parts[id].name), image: thumbnails.value[id] ?? picture(id) })))
const auxCards = computed(() => ({ title: t('Yardımcı sistemler'), parts: auxIds.map(id => ({ id, name: t(auxiliaries[id].name), image: thumbnails.value[id] })) }))
const signals = computed<PartSignal[]>(() => detail.value.channels.map(id => ({ id, tag: props.tags[id], name: t(reference.sensors[id].tr),
  value: number(props.values[id], reference.sensors[id].digits), unit: reference.sensors[id].unit })))
const link = (id:string) => ({ id, name: t(isAux(id) ? auxiliaries[id].name : parts[id as PartId].name) })
const links = computed<PartLinks[]>(() => chosenAux.value
  ? [{ label: t('Hizmet ettiği'), parts: chosenAux.value.serves.map(link) }]
  : [{ label: t('Bağlı bileşenler'), parts: parts[props.part].connected.map(link) }, { label: t('Bu parçayı besleyen sistemler'), parts: feeders(props.part).map(link) }])
</script>
<template>
  <TwinParts class="hy-inspection" :aria-label="t('Bileşen incelemesi')" :parts="cards" :extra="auxCards" :part="aux ?? part" :title="t(detail.name)" :description="t(detail.description)"
    :signals-title="t(simulation ? 'Hesaplanan değerler' : 'İlgili sensörler')" :signals="signals" :selected="selected" :links="links" enlarge
    :caption="t(liveError ? 'Temsili bileşen kesiti' : siteModel ? 'Saha modeli · sağ tık sürükle: döndür · sol: kaydır' : 'Temsili 3B model · sağ tık sürükle: döndür · sol: kaydır')"
    @part="choose" @select="select">
    <template #model>
      <img v-if="liveError && !aux" :src="picture(part)" :alt="t(detail.name)"/>
      <p v-else-if="liveError" class="hy-no-model">{{ t(detail.name) }}</p>
      <template v-else-if="siteModel"><SiteView v-if="siteContent" key="site" class="hy-exterior" compact :content="siteContent" :shot="civil!" :values="values" @failure="exteriorError=true"/></template>
      <template v-else-if="civil"><SiteView v-if="courseContent" key="course" class="hy-waterway-3d" compact :content="courseContent" :shot="civil" :values="values" :motion="animated"
        :selected="selected" :tags="tags" @select="emit('select',$event as Channel)" @failure="liveError=true"/></template>
      <template v-else><PartsView v-if="partsContent && scope" key="machine" :content="partsContent" :scope="scope" :values="values" :motion="animated" :tags="tags"
        :pick="pick" @pick="picked" @items="items=$event" @failure="liveError=true">
        <template #card>
          <button v-if="pick && unitComponents[pick]" class="twin-part-action" type="button" @click="inPlace"><Box :size="15"/>{{ t('Kesitte yerinde gör') }}</button>
          <button v-else-if="hall && pickedAux" class="twin-part-action" type="button" @click="inHall"><Footprints :size="15"/>{{ t('Salonda yerinde gör') }}</button>
        </template>
      </PartsView></template>
    </template>
    <template #detail>
      <template v-if="scope && !liveError && chips.length > 1">
        <button type="button" class="twin-fold" :aria-expanded="listOpen" @click="listOpen=!listOpen">
          <ChevronDown :size="14"/>{{ t('Bileşenler') }} <small>{{ listOpen ? chips.length : pickedName ?? chips.length }}</small>
        </button>
        <div v-show="listOpen" class="twin-chips" role="group" :aria-label="t('Bileşenler')">
          <button type="button" :aria-pressed="!pick" @click="choosePick(null)">{{ t('Tüm grup') }}</button>
          <button v-for="c in chips" :key="c.id" type="button" :aria-pressed="pick===c.id" @click="choosePick(c.id)">{{ c.name }}</button>
        </div>
      </template>
      <button v-if="machine" class="twin-part-action hy-focus" type="button" @click="inPlace"><Box :size="15"/>{{ t('Kesitte yerinde gör') }}</button>
      <button v-else-if="aux && hall" class="twin-part-action hy-focus" type="button" @click="inHall"><Footprints :size="15"/>{{ t('Salonda yerinde gör') }}</button>
    </template>
    <slot/>
  </TwinParts>
</template>
<style scoped>
.hy-no-model{display:grid;place-items:center;height:100%;margin:0;color:var(--dim);font-size:var(--text-sm)}
</style>

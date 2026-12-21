import { computed, ref } from 'vue'
import type { Box3 } from 'three'
import { t } from '../../i18n'
import { language } from '../../preferences'
import type { InspectPart, Inspection } from './inspect'
import type { PickReading, PickScope } from './types'

/** A part's name, group and note in the user's language: the plant's own English when it gives one, else the messages. */
export const partName = (p: InspectPart) => (language.value === 'en' && p.english ? p.english : t(p.name))
export const partGroup = (p: InspectPart) => p.group.split(' · ').map(item => t(item)).join(' · ')
export const partInfo = (p: InspectPart) => (!p.info ? '' : language.value === 'en' && p.translation ? p.translation : t(p.info))

type View = { stage: () => Inspection | undefined; frameKeep: (box: Box3) => void; wake: (seconds?: number) => void }

/**
 * One picked part and the shared pick panel's state (twin/MachinePick.vue), the same for every plant: shown with
 * everything, with its group or alone; its group taken apart by the panel's explode; framed from where one looks.
 * `base` is what the view shows when nothing narrows it (an assembly in a components view, the whole machine in
 * the section); `whole` frames that. `reading` gives a channel's row in the panel.
 */
export function usePartPick(view: View, options: { reading: (channel: string) => PickReading | undefined; base: () => Iterable<string> | undefined; whole: () => void }) {
  const picked = ref<string | null>(null), scope = ref<PickScope>('all'), spread = ref(0), version = ref(0)
  const part = computed(() => { void version.value; return picked.value ? view.stage()?.parts.get(picked.value) : undefined })
  const name = computed(() => (part.value ? partName(part.value) : ''))
  const group = computed(() => (part.value ? partGroup(part.value) : ''))
  const info = computed(() => (part.value ? partInfo(part.value) : ''))
  const readings = computed<PickReading[]>(() => (part.value?.channels ?? []).flatMap(id => options.reading(id) ?? []))
  /** Visibility, highlight and the group explode from the pick state. */
  function apply(stage = view.stage()) {
    if (!stage) return
    const id = picked.value ?? undefined
    stage.setScope(id && scope.value === 'only' ? [id] : options.base())
    stage.setIsolated(id && scope.value === 'group' ? id : undefined)
    stage.setFocus(id)
    stage.setApartSpread(id && scope.value !== 'only' ? spread.value : 0)
    view.wake()
  }
  function pick(id: string | null) {
    const stage = view.stage()
    if (!stage || id === picked.value) return
    const before = picked.value ? stage.parts.get(picked.value)?.group : undefined
    picked.value = id; version.value++
    if ((id ? stage.parts.get(id)?.group : undefined) !== before) { spread.value = 0; stage.apartFrom(id ?? undefined) }
    apply(stage)
  }
  /** Closes the pick; a view it narrowed or took apart goes back to the whole. */
  function close() { const narrowed = scope.value !== 'all' || spread.value > 0; scope.value = 'all'; pick(null); if (narrowed) options.whole() }
  function frameGroup() { const stage = view.stage(); if (stage && picked.value) view.frameKeep(stage.boundsOf(stage.groupOf(picked.value))) }
  function setScope(next: PickScope) {
    const stage = view.stage(), id = picked.value
    if (!stage || !id) return
    scope.value = next
    if (next === 'only') spread.value = 0
    apply(stage)
    if (next === 'all') options.whole()
    else if (next === 'group') frameGroup()
    else view.frameKeep(stage.boundsOf(new Set([id])))
  }
  function setSpread(amount: number) { spread.value = amount; view.stage()?.setApartSpread(amount); view.wake() }
  return { picked, scope, spread, part, name, group, info, readings, pick, close, setScope, setSpread, frameGroup, apply }
}

import type { InjectionKey, Ref } from 'vue'

/**
 * Where a components view (twin/PartsView.vue) puts a picked part's card: the parts panel's detail column
 * (twin/TwinParts.vue), in place of the part's own detail while the pick lasts, so the card never covers the model.
 * `back` names the part the card goes back to.
 */
export type PartCardPlace = { target: Ref<HTMLElement | undefined>; back: () => string }
export const partCardPlace: InjectionKey<PartCardPlace> = Symbol('partCardPlace')

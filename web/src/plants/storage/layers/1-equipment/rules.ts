import { AUX_MODELS, CONTROL_LOAD_KW, HVAC_MODELS } from './bos'
import { byId } from './catalog'
import { type Plant, ratings } from './plant'

// Layer 1 · Equipment. Configuration rules: what one choice requires of another, so a plant cannot be put together
// in a way that a design review would send back. Some rules derive a quantity (suppression cylinders from the
// container size), some check a pairing (liquid-cooled modules need a chiller). Where the remedy is clear, a rule
// carries it as a fix. The figures are typical design practice for the class, not a standard's text: a project's
// own fire, electrical and controls designs decide.

export type Enclosure = '20ft' | '40ft' | 'cabinet'
/** Container classes: outside length, and the racks of today's dense liquid-cooled designs that fit inside. The
 *  outdoor cabinet of commercial-industrial sites holds one string of modules with its converter and cooling. */
export const ENCLOSURES: Record<Enclosure, { lengthM: number; maxRacks: number }> = {
  '20ft': { lengthM: 6.06, maxRacks: 12 },
  '40ft': { lengthM: 12.19, maxRacks: 24 },
  cabinet: { lengthM: 1.6, maxRacks: 1 },
}
/** Names of the enclosures, in Turkish for `t()`. */
export const ENCLOSURE_LABEL: Record<Enclosure, string> = { '20ft': '20 ft', '40ft': '40 ft', cabinet: 'Dış mekân kabini' }
/** The enclosure a plant is built in: as set, or the smallest one its racks fit. */
export const enclosureOf = (plant: Plant): Enclosure => plant.enclosure ?? (plant.racksPerBlock > ENCLOSURES['20ft'].maxRacks ? '40ft' : '20ft')

/** Least suppression cylinders (or aerosol generators) per container, by agent and size. */
export const MIN_CYLINDERS: Record<Plant['fire']['agent'], Record<Enclosure, number>> = {
  aerosol: { '20ft': 2, '40ft': 4, cabinet: 1 },
  'clean-agent': { '20ft': 2, '40ft': 3, cabinet: 1 },
  'water-mist': { '20ft': 1, '40ft': 2, cabinet: 1 },
}
/** Least deflagration vent panels per container. */
export const MIN_VENTS: Record<Enclosure, number> = { '20ft': 2, '40ft': 4, cabinet: 1 }
/** Agent cylinders (or generators) of a fire model in an enclosure: a cabinet needs half a 20 ft container's. */
export const cylindersIn = (fire: Plant['fire'], enclosure: Enclosure) =>
  enclosure === '20ft' ? fire.cylinders20 : enclosure === '40ft' ? fire.cylinders40 : Math.max(1, Math.ceil(fire.cylinders20 / 2))
/** Feeders a block's distribution board needs: cooling, fire, controls and BMS, lighting, sockets, two spare. */
export const FEEDERS_PER_BLOCK = 7
/** Hours the UPS should carry controls, protection, fire and communications without the auxiliary supply. */
export const UPS_HOURS = 2
/** Plant power from which a second, independent network path is expected, MW. */
export const REDUNDANT_FROM_MW = 10
const POWER_FACTOR = 0.9

export type RuleId =
  | 'racks-fit' | 'fire-cylinders' | 'vent-panels' | 'gas-detection' | 'cooling-match' | 'aux-capacity' | 'ups-power' | 'ups-autonomy'
  | 'feeders' | 'board-current' | 'scada-redundancy'
export type Rule = {
  id: RuleId
  ok: boolean
  /** error: the plant cannot be built so; warning: it can, against usual practice. */
  level: 'error' | 'warning'
  detail: Record<string, number | string>
  /** The plant with the remedy applied, where one is clear. */
  fix?: () => Plant
}

/** Electrical load of one block's own systems, kVA: the larger of cooling and heating, plus controls. */
export function blockAuxKVA(plant: Plant) {
  const hvacKW = Math.max(plant.hvac.coolingKW / Math.max(0.5, plant.hvac.cop), plant.hvac.heatingKW)
  return (hvacKW + CONTROL_LOAD_KW) / POWER_FACTOR
}

/** Quantities that follow from the rules: what a bill of materials would count per block and for the plant. */
export function derivedQuantities(plant: Plant) {
  const enclosure = enclosureOf(plant)
  const cylinders = cylindersIn(plant.fire, enclosure)
  return {
    enclosure,
    cylindersPerBlock: cylinders,
    cylinders: cylinders * plant.blocks,
    ventPanels: plant.fire.ventPanels * plant.blocks,
    auxKVA: blockAuxKVA(plant) * plant.blocks,
    upsKW: CONTROL_LOAD_KW * plant.blocks,
    feeders: FEEDERS_PER_BLOCK,
  }
}

export function configRules(plant: Plant): Rule[] {
  const enclosure = enclosureOf(plant)
  const size = ENCLOSURES[enclosure]
  const q = derivedQuantities(plant)
  const r = ratings(plant)
  const minCyl = MIN_CYLINDERS[plant.fire.agent][enclosure]
  const cylKey = enclosure === '40ft' ? 'cylinders40' : 'cylinders20'
  const wantsChiller = plant.module.cooling === 'liquid'
  const isChiller = plant.hvac.kind === 'chiller'
  const blockKVA = blockAuxKVA(plant)
  const boardA = (blockKVA * 1000) / (Math.sqrt(3) * plant.distribution.voltageV)
  const auxFits = (kva: number, upsKW: number, upsKWh: number) =>
    kva >= q.auxKVA && upsKW >= q.upsKW && upsKWh >= q.upsKW * UPS_HOURS
  const auxFix = () => {
    const model = AUX_MODELS.slice().sort((a, b) => a.transformerKVA - b.transformerKVA).find((m) => auxFits(m.transformerKVA, m.upsKW, m.upsKWh))
    return model ? () => ({ ...plant, aux: byId(AUX_MODELS, model.id) }) : undefined
  }
  return [
    { id: 'racks-fit', level: 'error', ok: plant.racksPerBlock <= size.maxRacks,
      detail: { racks: plant.racksPerBlock, max: size.maxRacks, enclosure },
      fix: plant.racksPerBlock <= ENCLOSURES['20ft'].maxRacks && enclosure === 'cabinet'
        ? () => ({ ...plant, enclosure: '20ft' })
        : plant.racksPerBlock <= ENCLOSURES['40ft'].maxRacks
        ? () => ({ ...plant, enclosure: '40ft' })
        : () => ({ ...plant, racksPerBlock: ENCLOSURES['40ft'].maxRacks, enclosure: '40ft' }) },
    { id: 'fire-cylinders', level: 'error', ok: q.cylindersPerBlock >= minCyl,
      detail: { have: q.cylindersPerBlock, need: minCyl, enclosure, agent: plant.fire.agent },
      fix: () => ({ ...plant, fire: { ...plant.fire, [cylKey]: minCyl } }) },
    { id: 'vent-panels', level: 'error', ok: plant.fire.ventPanels >= MIN_VENTS[enclosure],
      detail: { have: plant.fire.ventPanels, need: MIN_VENTS[enclosure], enclosure },
      fix: () => ({ ...plant, fire: { ...plant.fire, ventPanels: MIN_VENTS[enclosure] } }) },
    { id: 'gas-detection', level: 'warning', ok: plant.fire.gasDetection || plant.cell.chemistry === 'LTO',
      detail: { chemistry: plant.cell.chemistry } },
    { id: 'cooling-match', level: 'error', ok: wantsChiller === isChiller,
      detail: { module: plant.module.cooling, hvac: plant.hvac.kind },
      fix: () => ({ ...plant, hvac: byId(HVAC_MODELS, wantsChiller ? 'chiller-60' : 'air-20') }) },
    { id: 'aux-capacity', level: 'error', ok: plant.aux.transformerKVA >= q.auxKVA,
      detail: { need: q.auxKVA, have: plant.aux.transformerKVA }, fix: auxFix() },
    { id: 'ups-power', level: 'error', ok: plant.aux.upsKW >= q.upsKW,
      detail: { need: q.upsKW, have: plant.aux.upsKW }, fix: auxFix() },
    { id: 'ups-autonomy', level: 'warning', ok: plant.aux.upsKWh >= q.upsKW * UPS_HOURS,
      detail: { hours: q.upsKW ? plant.aux.upsKWh / q.upsKW : 0, need: UPS_HOURS }, fix: auxFix() },
    { id: 'feeders', level: 'warning', ok: plant.distribution.feeders >= FEEDERS_PER_BLOCK,
      detail: { have: plant.distribution.feeders, need: FEEDERS_PER_BLOCK },
      fix: () => ({ ...plant, distribution: { ...plant.distribution, feeders: FEEDERS_PER_BLOCK } }) },
    { id: 'board-current', level: 'error', ok: plant.distribution.ratedA >= boardA,
      detail: { need: boardA, have: plant.distribution.ratedA } },
    { id: 'scada-redundancy', level: 'warning', ok: plant.scada.redundant || r.plantMW < REDUNDANT_FROM_MW,
      detail: { mw: r.plantMW, from: REDUNDANT_FROM_MW } },
  ]
}

// Layer 1 · Equipment. Balance of system (BOS): everything around the batteries and converters that keeps them cool,
// safe, powered and visible. Generic models, typical values for each class; a plant overwrites them from its datasheets.

/** Thermal management of one battery block: a chiller for liquid-cooled racks or an air conditioner for air-cooled ones. */
export type HvacModel = {
  id: string
  label: string
  kind: 'chiller' | 'air'
  /** Cooling capacity at 35 °C outdoor air, kW. */
  coolingKW: number
  /** Coefficient of performance at 35 °C: heat removed per unit of electricity. */
  cop: number
  /** Outdoor temperature above which the capacity starts to fall, and the highest it runs at, °C. */
  derateFromC: number
  maxAmbientC: number
  /** Heater for cold weather, kW. */
  heatingKW: number
}

/** Fire detection and suppression for one block. */
export type FireModel = {
  id: string
  label: string
  /** Off-gas (hydrogen, carbon monoxide) detection gives the earliest warning of a cell venting. */
  gasDetection: boolean
  agent: 'aerosol' | 'clean-agent' | 'water-mist'
  /** Agent cylinders (or generators) needed in a 20 ft and a 40 ft container. */
  cylinders20: number
  cylinders40: number
  /** Deflagration vent panels on the roof. */
  ventPanels: number
}

/** Plant controller and communications. */
export type ScadaModel = {
  id: string
  label: string
  protocol: 'Modbus TCP' | 'IEC 61850' | 'DNP3'
  /** How often each block is read, seconds, and the age after which its data counts as stale. */
  pollS: number
  staleS: number
  /** Two independent network paths. */
  redundant: boolean
}

/** Auxiliary power: the small transformer that feeds the plant's own loads, and the UPS behind controls and safety. */
export type AuxModel = {
  id: string
  label: string
  transformerKVA: number
  /** UPS energy and power for the control, protection, fire and communication loads. */
  upsKWh: number
  upsKW: number
}

/** Low-voltage distribution board inside each block (auxiliary loads, lighting, sockets, HVAC feed). */
export type DistributionModel = {
  id: string
  label: string
  ratedA: number
  voltageV: number
  feeders: number
}

export const HVAC_MODELS: HvacModel[] = [
  { id: 'chiller-60', label: '60 kW sıvı soğutma ünitesi (chiller)', kind: 'chiller', coolingKW: 60, cop: 3.1, derateFromC: 40, maxAmbientC: 55, heatingKW: 8 },
  { id: 'chiller-45', label: '45 kW sıvı soğutma ünitesi (chiller)', kind: 'chiller', coolingKW: 45, cop: 3, derateFromC: 40, maxAmbientC: 55, heatingKW: 6 },
  { id: 'chiller-30', label: '30 kW sıvı soğutma ünitesi (chiller)', kind: 'chiller', coolingKW: 30, cop: 2.9, derateFromC: 40, maxAmbientC: 52, heatingKW: 5 },
  { id: 'chiller-8', label: '8 kW kabin tipi sıvı soğutma ünitesi', kind: 'chiller', coolingKW: 8, cop: 2.8, derateFromC: 40, maxAmbientC: 50, heatingKW: 2 },
  { id: 'air-20', label: '2 × 10 kW kabin klima', kind: 'air', coolingKW: 20, cop: 2.6, derateFromC: 35, maxAmbientC: 50, heatingKW: 4 },
]
export const FIRE_MODELS: FireModel[] = [
  { id: 'aerosol-gas', label: 'Aerosol söndürme, gaz + duman + ısı algılama', gasDetection: true, agent: 'aerosol', cylinders20: 2, cylinders40: 4, ventPanels: 2 },
  { id: 'clean-agent', label: 'Temiz gazlı söndürme, duman + ısı algılama', gasDetection: false, agent: 'clean-agent', cylinders20: 2, cylinders40: 3, ventPanels: 2 },
  { id: 'water-mist', label: 'Su sisi, gaz + duman algılama', gasDetection: true, agent: 'water-mist', cylinders20: 1, cylinders40: 2, ventPanels: 2 },
]
export const SCADA_MODELS: ScadaModel[] = [
  { id: 'iec61850-red', label: 'Tesis kontrolcüsü, IEC 61850, çift ağ', protocol: 'IEC 61850', pollS: 1, staleS: 30, redundant: true },
  { id: 'modbus', label: 'Tesis kontrolcüsü, Modbus TCP', protocol: 'Modbus TCP', pollS: 2, staleS: 60, redundant: false },
  { id: 'dnp3', label: 'Uzak terminal birimi, DNP3', protocol: 'DNP3', pollS: 5, staleS: 120, redundant: false },
]
export const AUX_MODELS: AuxModel[] = [
  { id: 'aux-400', label: '400 kVA yardımcı trafo, 20 kWh UPS', transformerKVA: 400, upsKWh: 20, upsKW: 15 },
  { id: 'aux-250', label: '250 kVA yardımcı trafo, 10 kWh UPS', transformerKVA: 250, upsKWh: 10, upsKW: 10 },
  { id: 'aux-cab', label: 'Kabin içi yardımcı besleme, 3 kWh UPS', transformerKVA: 10, upsKWh: 3, upsKW: 1.5 },
  { id: 'aux-630', label: '630 kVA yardımcı trafo, 40 kWh UPS', transformerKVA: 630, upsKWh: 40, upsKW: 25 },
  { id: 'aux-2500', label: '2 × 1250 kVA yardımcı trafo, 240 kWh UPS (şebeke ölçekli saha)', transformerKVA: 2500, upsKWh: 240, upsKW: 120 },
]
export const DISTRIBUTION_MODELS: DistributionModel[] = [
  { id: 'dist-250', label: '250 A dağıtım panosu', ratedA: 250, voltageV: 400, feeders: 12 },
  { id: 'dist-32', label: '32 A kabin dağıtım panosu', ratedA: 32, voltageV: 400, feeders: 7 },
  { id: 'dist-160', label: '160 A dağıtım panosu', ratedA: 160, voltageV: 400, feeders: 8 },
]

/** Control, protection, fire and communication loads of one block that the UPS carries, kW. */
export const CONTROL_LOAD_KW = 1.2

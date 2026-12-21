import { Vector3 } from 'three'
import type { PartsContent } from '../twin/parts'
import { pipelineStage, type PipelineStage, sensor } from './machine'

/**
 * The Gediz JES process equipment round the turbine-generator ("Süreç ekipmanı", under the set's components): each
 * a scene of its own from the plants pipeline (plants/jes/*.py, opened where its inside matters), shown whole in the
 * shared components view (twin/PartsView.vue). Strings are message keys; the scenes' part names and notes come
 * from the GLBs.
 */
export type EquipmentId = 'wells' | 'exchangers' | 'recuperator' | 'condensers' | 'receivers' | 'feedpumps' | 'ncgvent' | 'pentane' | 'reinjection'
  | 'auxiliaries' | 'steelwork'
type Equipment = {
  name: string; description: string
  /** Its readings (geothermal/model.ts channels). */
  channels: string[]
  /** The site view's viewpoint it stands in ("Sahada gör"). */
  view: string
  /** Room round it in the components view, where a long scene seen from its end needs more. */
  fill?: number
}

/** In the order the brine and the pentane go round the plant. */
export const equipment: Record<EquipmentId, Equipment> = {
  wells: { name: 'Üretim kuyusu', view: 'well', channels: ['well_1_flow', 'well_1_wellhead_pressure', 'well_1_wellhead_temperature'],
    description: "Rezervuardaki brine'ı yüzeye getiren üretim kuyusu: kuyu başı vanaları, bodrum, muhafaza boruları ve seperatör. Üç kuyu aynı düzende; model Kuyu 1'i gösterir." },
  exchangers: { name: 'Eşanjörler', view: 'exchangers', fill: 1.45,
    channels: ['brine_supply_flow', 'brine_supply_temperature', 'brine_supply_pressure', 'exchanger_differential_pressure'],
    description: "Brine'ın ısısını n-pentana veren eşanjörler: her kademede bir buharlaştırıcı ve ön ısıtıcılar. Brine buharlaştırıcılardan sonra ön ısıtıcılardan geçip reenjeksiyona gider." },
  recuperator: { name: 'Reküperatör I', view: 'turbine', channels: ['turbine_1_working_fluid_flow'],
    description: "Türbin I egzozunun kalan ısısını kondensere giden buhardan alıp eşanjörlere dönen sıvı pentana veren reküperatör." },
  condensers: { name: 'Hava soğutmalı kondenser II', view: 'condenser',
    channels: ['condenser_2_condensing_pressure', 'condenser_2_condensate_temperature', 'condenser_2_fan_speed'],
    description: "Kademe II'nin hava soğutmalı kondenseri: türbin egzozu eğik boru demetlerinde yoğuşur, altındaki fanlar dış havayı demetlerden geçirir. Fanlar ölçülen fan hızıyla döner." },
  receivers: { name: 'Kondensat tankları', view: 'condenser', channels: ['condenser_1_condensate_temperature', 'condenser_2_condensate_temperature'],
    description: 'Kondenserlerden gelen sıvı pentanın toplandığı iki tank; besleme pompaları emişini buradan alır. Tank II açık kesitlidir.' },
  feedpumps: { name: 'Besleme pompaları', view: 'plant', channels: ['turbine_1_working_fluid_flow', 'turbine_2_working_fluid_flow', 'auxiliary_power'],
    description: 'Sıvı pentanı kademe basıncına çıkaran dikey çok kademeli (can tipi) besleme pompaları; her kademenin çalışan pompası gösterilir.' },
  ncgvent: { name: 'Gaz tahliyesi', view: 'exchangers', channels: [],
    description: 'Çevrimde biriken yoğuşmayan gazların atıldığı tahliye: buharlaştırıcı II üstündeki kap, kontrol vanası ve boru ucu.' },
  pentane: { name: 'n-Pentan deposu', view: 'plant', channels: [],
    description: 'Çevrimin akışkanını saklayan ve eksilen pentanı tamamlayan depo; tanker dolum noktası ve yangın sistemiyle.' },
  reinjection: { name: 'Reenjeksiyon pompaları', view: 'overview', channels: ['reinjection_temperature', 'auxiliary_power'],
    description: "Eşanjörlerden çıkan soğumuş brine'ı reenjeksiyon kuyularına basan üç santrifüj pompa." },
  auxiliaries: { name: 'Yardımcı sistemler', view: 'overview', channels: ['auxiliary_power'],
    description: 'Güney çit boyundaki yardımcı saha: yangın suyu tankı, pompa binası ve hidrantlar; elektrik binası, iç ihtiyaç trafosu ve dizel jeneratör; basınçlı hava kompresörleri ve pentan deposunun yanındaki buhar geri kazanım ünitesi.' },
  steelwork: { name: 'Boru rafı ve sundurma', view: 'turbine', channels: [],
    description: 'Boru rafı ve türbin sundurması: sahadaki boruları ve kablo tavalarını taşıyan çelik raf ile türbin-jeneratörün üstündeki açık yanlı sundurma ve gezer köprü vinci.' },
}
export const equipmentIds = Object.keys(equipment) as EquipmentId[]
export const isEquipment = (id: string): id is EquipmentId => Object.hasOwn(equipment, id)

const contents = new Map<EquipmentId, PartsContent<PipelineStage>>()
/** One equipment scene as the components view's content: the whole scene is its scope. */
export function equipmentParts(id: EquipmentId) {
  let content = contents.get(id)
  if (content) return content
  let side: Vector3 | undefined
  const url = `${import.meta.env.BASE_URL}plants/geothermal/gediz/${id}.glb`
  content = {
    async load(renderer, repaint, signal) {
      const stage = await pipelineStage(url, { channelsOf: () => equipment[id].channels }, renderer, repaint, signal)
      side = stage.side
      return stage
    },
    scope: () => () => true,
    // Framed from the scene's own overview: the opened side of a cut tank or pump faces the eye.
    frameOf: () => side && { side, fill: equipment[id].fill ?? 1.1 },
    sensor, label: 'Etkileşimli 3B bileşen görünümü', loading: 'Ekipman yükleniyor…',
    side: new Vector3(.95, .55, 1.15), background: '#1d2a36', camera: { fov: 35, near: .05, far: 600 }, shadows: true,
  }
  contents.set(id, content)
  return content
}

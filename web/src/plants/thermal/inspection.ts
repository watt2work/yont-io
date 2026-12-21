import type { EquipmentId } from './equipment'
import type { Position } from './layout'
import type { Signal } from './model'

export type AssemblyView = 'closed' | 'section' | 'exploded'
export type FeatureView = {
  name: string
  point: Position
  direction: Position
  distance: number
  separate?: boolean
}
export type InspectionPart = {
  feature: FeatureView
  id: string
  name: string
  detail: string
  offset: Position
  instruments: Partial<Record<Signal, Position>>
  related?: Signal[]
}

// Local coordinates are in each equipment model's frame, before moving its parts apart.
export const parts: Record<EquipmentId, InspectionPart[]> = {
  gas: [
    {id:'filter', feature:{name:'Filtre kaseti pileleri', point:[-5.55,.15,.8], direction:[.45,.18,1], distance:3.8}, name:'Emiş filtresi', detail:'Pileli filtreler havayı tutucu kasetlerden kompresör girişine geçirir. İki taraftaki basınç farkı filtrenin yükünü gösterir.',
      offset:[-2.8,0,0], instruments:{inlet_filter_dp:[-5.25,.9,1.07], intake_air_temperature:[-6.35,.18,.82]}},
    {id:'compressor', feature:{name:'Rotor ve stator sıraları', point:[-2.40,.32,.55], direction:[.94,.34,1], distance:3.8}, name:'Kompresör', detail:'Dönen kanat sıraları havaya enerji verir. Sabit kanatlar havayı bir sonraki kademeye yönlendirir. Çıkıştaki basınç ve sıcaklık birlikte izlenir.',
      offset:[-.85,0,0], instruments:{compressor_discharge_pressure:[-.95,.82,.65], compressor_discharge_temperature:[-.65,.58,.85]}},
    {id:'combustor', feature:{name:'Delikli yanma gömleği', point:[.50,.15,.96], direction:[-.53,.26,1], distance:2.75}, name:'Yanma odası', detail:'Yakıt dağıtım halkası çevredeki yanma tüplerini besler. Tüplerden çıkan sıcak gaz türbinin ilk kademesine yönelir.',
      offset:[.75,.85,0], instruments:{fuel_gas_flow:[.7,1.43,.4]}},
    {id:'hot-section', feature:{name:'Türbin diski ve kanatları', point:[3.16,.28,.67], direction:[.76,.33,1], distance:3.95}, name:'Gaz türbini kademeleri', detail:'Sıcak gaz, kanatlı çarklarda genişler ve mile iş aktarır. Son kademeden çıkan gaz atık ısı kazanına girer.',
      offset:[2.75,0,0], instruments:{gt_exhaust_temperature:[4.95,.6,.9], gt_gross_power:[4.15,0,.38]}},
  ],
  hrsg: [
    {id:'economizer', feature:{name:'Kanatçıklı borular', point:[3.22,.18,1.04], direction:[.45,.23,1], distance:3.55}, name:'Ekonomizer', detail:'Soğuk uçtaki boru demeti, bacaya giden gazdan besi suyuna ısı aktarır. Giriş suyu sıcaklığı ve debisi bu tarafta okunur.',
      offset:[2.2,0,0], instruments:{feedwater_inlet_temperature:[4.67,-1,.85], feedwater_flow:[4.85,-1.25,.92], stack_temperature:[5.28,1.65,-.38]}},
    {id:'evaporator', feature:{name:'Yükseltici borular', point:[.12,1.74,-.85], direction:[.38,1,.30], distance:3.65}, name:'Buharlaştırıcı', detail:'Boru demetinde ısınan su ve buhar karışımı yükseltici borularla tambura ulaşır. Bu bölümün çevrimdeki karşılığı tambur basıncıyla izlenir.',
      offset:[0,-.12,.78], instruments:{}, related:['drum_pressure']},
    {id:'drum', feature:{name:'Tambur içi ayırıcılar', point:[.1,2.57,-.10], direction:[.42,.18,1], distance:3.1}, name:'Buhar tamburu', detail:'Tamburda su ve buhar ayrılır. Ayırıcılar buhar yolunda, iniş boruları ise su tarafındadır.',
      offset:[0,2.0,-.28], instruments:{drum_pressure:[.12,3.03,.22]}},
    {id:'superheater', feature:{name:'Buhar kolektörü', point:[-3.32,1.73,.88], direction:[-.38,.38,1], distance:3.9}, name:'Kızdırıcı', detail:'Sıcak uçtaki askılı borular tamburdan gelen buharı kızdırır. Ana buhar hattında basınç ve sıcaklık izlenir.',
      offset:[-2.15,0,0], instruments:{main_steam_temperature:[-3.65,1.9,.65], main_steam_pressure:[-3.03,2.1,.72]}},
  ],
  steam: [
    {id:'admission', feature:{name:'Giriş hattı flanşları', point:[-5.55,1.60,.12], direction:[-.63,.4,1], distance:3.4}, name:'Buhar girişi', detail:'Ana buhar hattı ve giriş gövdesi buharı ilk kanat sırasına taşır. Giriş debisi ile ana buhar sıcaklığı bu bölümde okunur.',
      offset:[-2.65,.75,0], instruments:{steam_flow:[-5.05,1.68,.25], main_steam_temperature:[-5.95,1.8,.15]}},
    {id:'expansion', feature:{name:'Son kademe kanatları', point:[-.47,.37,.62], direction:[.88,.24,1], distance:4.0, separate:true}, name:'Genişleme kademeleri', detail:'Artan kanat boyu, genişleyen buhar için daha büyük bir geçiş alanı sağlar. Son kademenin altındaki çıkış kondenser yönündedir.',
      offset:[-.85,0,0], instruments:{}, related:['st_gross_power']},
    {id:'coupling', feature:{name:'Kaplin ve yatak burcu', point:[.88,.05,.06], direction:[.45,.24,1], distance:2.65, separate:true}, name:'Mil kaplini', detail:'Cıvatalı kaplin türbin milini jeneratör rotoruna bağlar. İlişkili brüt güç etiketi bu mil hattının elektrik çıkışını gösterir.',
      offset:[.66,0,.25], instruments:{}, related:['st_gross_power']},
    {id:'generator', feature:{name:'Stator sacları ve sargı başları', point:[2.62,.40,.15], direction:[-.68,.32,1], distance:3.65}, name:'Jeneratör', detail:'Rotor, sabit stator sargılarının içinde döner. Bakır sargı başları ve bağlantı kutusu kesitte görülebilir. Net çıkış ve iç tüketim ünite sayaçlarından gelir.',
      offset:[2.55,0,0], instruments:{active_power:[4.1,1.47,.5], auxiliary_power:[4.87,1.45,.48], st_gross_power:[3.83,1.73,.1]}},
  ],
  cooling: [
    {id:'shell', feature:{name:'Buhar boynu ve gövde', point:[-2.7,1.48,-.1], direction:[.45,.75,1], distance:3.65}, name:'Buhar girişi ve gövde', detail:'Türbin egzozu üst boyundan gövdeye girer. Buhar boruların dışında yoğuşur ve yoğuşuk su alttaki haznede toplanır.',
      offset:[-.85,1.45,-.55], instruments:{condenser_pressure:[-2.58,1.62,.4]}},
    {id:'bundle', feature:{name:'Boru aynası ve boru ağızları', point:[2.74,.10,0], direction:[1,.32,.52], distance:3.5, separate:true}, name:'Boru demeti', detail:'Soğutma suyu ince boruların içinden geçer. Boru aynaları iki akışkanı ayrı tutar. Giriş ve çıkış sıcaklıkları su tarafının iki ucundaki ölçümlerdir.',
      offset:[-1.85,.05,.64], instruments:{}, related:['cooling_water_inlet_temperature','cooling_water_outlet_temperature']},
    {id:'water-box', feature:{name:'Su kutusu bölmesi', point:[3.56,.15,.37], direction:[.67,.38,1], distance:3.7}, name:'Bölmeli su kutusu', detail:'Su kutusundaki bölme giriş ve dönüş yollarını ayırır. Alt bağlantıdan giren su demetten geçerek üst bağlantıya döner.',
      offset:[2.35,.20,.35], instruments:{cooling_water_inlet_temperature:[3.77,-.62,1.12], cooling_water_outlet_temperature:[3.77,.68,1.12]}},
    {id:'pump', feature:{name:'Pompa çarkı ve salyangoz', point:[4.22,-1.12,1.41], direction:[-1,.33,.63], distance:2.45, separate:true}, name:'Sirkülasyon pompası', detail:'Elektrik motoru çarkı döndürür. Spiral pompa gövdesi soğutma suyunu giriş hattına taşır. Devrenin debisi bu hattan izlenir.',
      offset:[2.9,-.06,1.15], instruments:{cooling_water_flow:[4.74,-.93,1.46]}},
  ],
}

export function partSignals(part: InspectionPart): Signal[] {
  return (Object.keys(part.instruments) as Signal[]).concat(part.related ?? [])
}

export function partForSignal(assembly: EquipmentId, signal: Signal, preferred?: string) {
  const options = parts[assembly]
  return options.find(part => part.id===preferred && partSignals(part).includes(signal))
    || options.find(part => part.instruments[signal]) || options[0]
}

// A related meter can be mounted on another component, for example the generator
// meter linked from its coupling. Its leader follows the instrumented part.
export function instrumentLocation(id: EquipmentId, signal: Signal) {
  for (const spec of parts[id]) {
    const point = spec.instruments[signal]
    if (point) return {owner:spec.id, point}
  }
}

import type { Channel } from './model'

export type PartId = 'intake' | 'penstock' | 'distributor' | 'runner' | 'draft' | 'spillway' | 'bearing' | 'generator'
export type MachinePart = Exclude<PartId, 'intake' | 'spillway'>
type Part = {
  name: string; english: string; description: string; translation: string
  channels: Channel[]; connected: PartId[]
}

export const parts: Record<PartId, Part> = {
  intake: {
    name: 'Su alma ızgarası', english: 'Intake trash rack',
    description: 'Izgara, su cebri boruya girmeden önce sürüntüyü tutar. Birikme senaryosunda aynı kanat açıklığında türbine ulaşan debiyi karşılaştırabilirsiniz.',
    translation: 'The rack intercepts debris before water enters the penstock. In the buildup scenario, compare turbine flow at the same vane opening.',
    channels: ['headwater_level','turbine_flow'], connected: ['penstock','spillway'],
  },
  penstock: {
    name: 'Cebri boru', english: 'Penstock',
    description: 'Basınçlı su boru ve flanşlardan salyangoz gövdeye ulaşır. Ağırlıklı kolla kapanan kelebek giriş vanası türbini borudan ayırır; sökme parçası vananın çıkarılmasına, bypass hattı açılmadan önce basıncın dengelenmesine yarar. Simülasyonda borunun yük kaybı debinin karesiyle değişir.',
    translation: 'The pipe and flanges carry pressurized water to the spiral casing. A counterweight-closed butterfly inlet valve isolates the turbine from the pipe; the dismantling joint lets the valve be removed and the bypass balances pressure before it opens. The simulation varies pipe head loss with the square of flow.',
    channels: ['penstock_pressure','turbine_flow','net_head'], connected: ['intake','distributor'],
  },
  distributor: {
    name: 'Dağıtıcı ve ayar kanatları', english: 'Distributor and guide vanes',
    description: 'Ayar çemberine bağlı kanatlar, suyun çarka girişini düzenler. Açıklık ile türbin debisi birlikte izlenebilir.',
    translation: 'Vanes linked to the operating ring regulate the water entering the runner. Compare their opening with turbine discharge.',
    channels: ['guide_vane_position','turbine_flow'], connected: ['penstock','runner'],
  },
  runner: {
    name: 'Francis çarkı', english: 'Francis runner',
    description: 'Su, taç ile dış bant arasındaki eğri kanatlara çevreden girer ve mil doğrultusunda çıkar. Debi ile net düşü, çarka gelen hidrolik gücü belirler.',
    translation: 'Water enters the curved passages between the crown and band from the outside and leaves along the shaft axis. Discharge and net head determine the hydraulic power at the runner.',
    channels: ['net_head','turbine_flow','active_power'], connected: ['distributor','draft','bearing'],
  },
  draft: {
    name: 'Emme borusu', english: 'Draft tube',
    description: 'Çark çıkışındaki akım dirsekten geçerek genişleyen kesitte yavaşlar. Mansap kotunun yükselmesi, memba kotu sabitken brüt düşüyü azaltır.',
    translation: 'Water leaving the runner slows as the elbow widens toward the tailrace. At constant headwater level, rising tailwater reduces gross head.',
    channels: ['tailwater_level','net_head','turbine_flow'], connected: ['runner','spillway'],
  },
  spillway: {
    name: 'Dolusavak', english: 'Spillway',
    description: 'Dolusavak suyu türbinden geçmeden mansaba taşır. Yüksek su senaryosunda türbin debisi ile savak debisini ayrı ayrı izleyebilirsiniz.',
    translation: 'The spillway routes water past the turbine to the tailrace. In the high-inflow scenario, track turbine flow and spill discharge separately.',
    channels: ['spillway_flow','headwater_level','tailwater_level'], connected: ['intake','draft'],
  },
  bearing: {
    name: 'Mil ve yatak grubu', english: 'Shaft and bearings',
    description: 'Kılavuz yatak mili merkezler, itme yatağının pabuçları eksenel yükü taşır. Ünitenin yatak sıcaklığı yük değişimiyle birlikte izlenebilir.',
    translation: 'The guide bearing centers the shaft and the thrust pads carry axial load. Compare unit bearing temperature with changes in load.',
    channels: ['bearing_temperature','active_power'], connected: ['runner','generator'],
  },
  generator: {
    name: 'Rotor ve stator', english: 'Rotor and stator',
    description: 'Ortak mil rotoru döndürür. Rotorun manyetik alanı stator sargılarında gerilim indükler. Aktif güç ölçümü ünitenin elektrik çıkışını gösterir.',
    translation: 'The common shaft turns the rotor. Its magnetic field induces voltage in the stator windings. The active power reading reports the unit’s electrical output.',
    channels: ['active_power','bearing_temperature'], connected: ['bearing','runner'],
  },
}
export const partIds = Object.keys(parts) as PartId[]
export const machineParts = partIds.filter((id): id is MachinePart => id !== 'intake' && id !== 'spillway')
const primaryPart: Record<Channel,PartId> = {
  headwater_level: 'intake', turbine_flow: 'penstock', penstock_pressure: 'penstock', net_head: 'runner',
  guide_vane_position: 'distributor', active_power: 'generator', bearing_temperature: 'bearing',
  tailwater_level: 'draft', spillway_flow: 'spillway',
}
export function partFor(channel:Channel, current?:PartId) {
  return current && parts[current].channels.includes(channel) ? current : primaryPart[channel]
}

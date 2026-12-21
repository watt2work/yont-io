import type { Object3D } from 'three'
import type { MachinePart } from './parts'

/** A named piece of the plant Francis unit (60 MW, ≈90 m head, 250 rpm, 10.5 kV), inside one machine part. */
export type UnitComponent = { id: string; part: MachinePart; name: string; english: string; info: string; translation: string }
type Entry = Omit<UnitComponent, 'id'>

const catalogue = {
  // Penstock: inlet pipe and the main inlet valve with its fittings.
  'inlet-pipe': {
    part: 'penstock', name: 'Giriş borusu', english: 'Inlet pipe',
    info: 'Cebri borunun santral içindeki son bölümü, Ø2,8 m çelik boru. Flanşları vanayı ve sökme parçasını boruya bağlar.',
    translation: 'The last length of penstock inside the plant, a Ø2.8 m steel pipe. Its flanges join it to the inlet valve and the dismantling joint.',
  },
  'inlet-valve': {
    part: 'penstock', name: 'Ana giriş vanası (kelebek)', english: 'Main inlet valve (butterfly)',
    info: 'Gövde içindeki disk yatay mil üzerinde döner: açıkken akışa paralel durur, kapalıyken türbini cebri borudan ayırır. Ünite durunca veya acil kapamada kapanır.',
    translation: 'A disc inside the body turns on a horizontal shaft: edge-on to the flow when open, across the bore when closed, isolating the turbine from the penstock. It closes when the unit stops or trips.',
  },
  'valve-trunnions': {
    part: 'penstock', name: 'Vana mil yatakları', english: 'Valve trunnion bearings',
    info: 'Disk milini gövdenin iki yanında taşıyan yataklar. Tahrik tarafındaki mil ucu ağırlık kolunu taşır.',
    translation: 'Bearings on both sides of the body carry the disc shaft. The drive-side shaft end carries the counterweight lever.',
  },
  counterweight: {
    part: 'penstock', name: 'Ağırlık kolu ve karşı ağırlık', english: 'Counterweight lever',
    info: 'Mile bağlı kol, ucundaki çelik plakaların ağırlığıyla vanayı kapatır. Yağ basıncı kesilse de vana kendiliğinden kapanır.',
    translation: 'A lever on the shaft closes the valve under the weight of the steel plates at its end, so the valve still closes if oil pressure is lost.',
  },
  'valve-servomotor': {
    part: 'penstock', name: 'Vana servomotoru', english: 'Valve servomotor',
    info: 'Yağ basınçlı silindir kolu kaldırarak vanayı açar ve kapanışını frenler. Arka gözü gövde flanşına kaynaklı çatal mesnede pimlidir.',
    translation: 'An oil cylinder lifts the lever to open the valve and damps its closing. Its rear eye is pinned to a fork bracket welded to the body flange.',
  },
  'limit-switch': {
    part: 'penstock', name: 'Konum şalter kutusu', english: 'Limit switch box',
    info: 'Mil ucuna kaplinle bağlı kutu, vananın açık ve kapalı konumlarını kumanda sistemine bildirir; kapaktaki gösterge konumu yerinde gösterir.',
    translation: 'Coupled to the shaft end, the box signals the valve’s open and closed positions to the control system; the dial on its cover shows the position locally.',
  },
  'dismantling-joint': {
    part: 'penstock', name: 'Sökme parçası', english: 'Dismantling joint',
    info: 'Kayar contalı flanşlı manşon, vana ile boru arasındaki boşluğu alır. Gergi çubukları basınç kuvvetini taşır; gevşetilince vana yerinden çıkarılabilir.',
    translation: 'A flanged sleeve with a sliding gland takes up the gap between valve and pipe. Tie rods carry the pressure thrust; once they are slackened the valve can be lifted out.',
  },
  bypass: {
    part: 'penstock', name: 'Bypass hattı ve vanaları', english: 'Bypass line and valves',
    info: 'Vananın iki yanını birleştiren küçük boru; elle kumandalı ayırma vanası ve motorlu doldurma vanası taşır. Ana vana açılmadan önce salyangozu doldurup basıncı dengeler.',
    translation: 'A small pipe joining both sides of the valve, with a hand isolating valve and a motorised filling valve. It fills the spiral casing and balances pressure before the main valve opens.',
  },
  // Distributor: casing, stay ring and the guide vane gear.
  'spiral-casing': {
    part: 'distributor', name: 'Salyangoz gövde', english: 'Spiral casing',
    info: 'Kesiti suyun yolu boyunca daralan kaynaklı çelik gövde, suyu çarkın çevresine eşit dağıtır. Kütle betonuna gömülüdür.',
    translation: 'A welded steel casing whose section narrows along the water’s path spreads the flow evenly round the runner. It is embedded in mass concrete.',
  },
  'stay-ring': {
    part: 'distributor', name: 'Sabit çember ve sabit kanatlar', english: 'Stay ring and stay vanes',
    info: 'Salyangozun kaynaklandığı üst ve alt çember, aralarındaki profilli sabit kanatlarla birleşir. Su basıncını taşır ve akımı ayar kanatlarına yöneltir.',
    translation: 'Upper and lower rings, to which the casing is welded, joined by profiled stay vanes. They carry the water pressure and turn the flow toward the guide vanes.',
  },
  'guide-vanes': {
    part: 'distributor', name: 'Ayar kanatları', english: 'Guide vanes',
    info: 'Kanatların açıklığı çarka giren debiyi ayarlar. Her kanat, kapaktan yukarı uzanan mili üzerinde döner.',
    translation: 'Their opening sets the flow into the runner. Each vane turns on a stem that rises through the head cover.',
  },
  'regulating-ring': {
    part: 'distributor', name: 'Ayar çemberi', english: 'Regulating ring',
    info: 'Kapak üzerindeki destek çemberinde dönen çember, bütün ayar kanatlarını birlikte hareket ettirir.',
    translation: 'Turning on its support ring above the head cover, it moves all the guide vanes together.',
  },
  'gate-linkage': {
    part: 'distributor', name: 'Kanat kolları ve bağlantı çubukları', english: 'Gate levers and links',
    info: 'Her kanat milindeki kol, bir bağlantı çubuğuyla ayar çemberine pimlidir; çember döndükçe bütün kanatlar aynı açıda döner.',
    translation: 'A lever on each vane stem is pinned through a link to the regulating ring; as the ring turns, every vane turns by the same angle.',
  },
  'guide-vane-servomotors': {
    part: 'distributor', name: 'Ayar kanadı servomotorları', english: 'Guide vane servomotors',
    info: 'Türbin çukuru tabanındaki iki yağ silindiri, regülatörün komutuyla ayar çemberini döndürür.',
    translation: 'Two oil cylinders on the turbine pit floor turn the regulating ring on the governor’s command.',
  },
  'head-cover': {
    part: 'distributor', name: 'Türbin kapağı', english: 'Head cover',
    info: 'Çarkın üstünü kapatan, sabit çembere cıvatalı nervürlü kapak. Ayar kanadı millerinin üst yataklarını ve mil sızdırmazlığını taşır.',
    translation: 'The ribbed cover over the runner, bolted to the stay ring. It holds the upper bearings of the guide vane stems and the shaft seal.',
  },
  'shaft-seal': {
    part: 'distributor', name: 'Mil sızdırmazlığı', english: 'Shaft seal',
    info: 'Milin kapaktan geçtiği yerdeki salmastra yuvası ve baskı bileziği, suyun türbin çukuruna kaçmasını önler.',
    translation: 'The seal housing and gland ring where the shaft passes through the head cover keep water out of the turbine pit.',
  },
  // Runner.
  runner: {
    part: 'runner', name: 'Francis çarkı', english: 'Francis runner',
    info: 'Taç ile bant arasındaki 13 eğri kanat, suyun enerjisini 250 d/dk’da mile aktarır. Bant üzerindeki ağırlık parçası çarkı dengeler.',
    translation: 'Thirteen curved blades between crown and band pass the water’s energy to the shaft at 250 rpm. The weight on the band balances the runner.',
  },
  // Draft tube.
  'discharge-ring': {
    part: 'draft', name: 'Çark bileziği', english: 'Discharge ring',
    info: 'Alt çemberden emme borusu boğazına uzanan çelik bilezik; çark bandını dar bir aralıkla sarar.',
    translation: 'The steel ring from the bottom ring to the draft tube throat; it surrounds the runner band with a narrow clearance.',
  },
  'draft-cone': {
    part: 'draft', name: 'Emme borusu konisi', english: 'Draft tube cone',
    info: 'Çark çıkışından aşağı genişleyen düşey bölüm. Suyu yavaşlatarak hız enerjisinin bir kısmını düşü olarak geri kazanır.',
    translation: 'The vertical section widening below the runner outlet. Slowing the water recovers part of its velocity energy as head.',
  },
  'draft-elbow': {
    part: 'draft', name: 'Emme borusu dirseği', english: 'Draft tube elbow',
    info: 'Akımı düşeyden yataya çeviren dirsek; kesit yuvarlaktan yassı dikdörtgene geçer. Takviye bilezikleri betona gömülü saç kaplamayı sağlamlaştırır.',
    translation: 'The bend that turns the flow from vertical to horizontal as the section changes from round to a flat rectangle. Stiffening rings brace the steel liner in the concrete.',
  },
  'draft-outlet': {
    part: 'draft', name: 'Emme borusu çıkışı', english: 'Draft tube outlet',
    info: 'Kuyruksuyu kanalına açılan, genişleyen yatay bölüm (difüzör). Buradaki basıncı mansap kotu belirler.',
    translation: 'The widening horizontal diffuser that opens into the tailrace. The tailwater level sets the pressure here.',
  },
  // Shaft and bearings.
  'main-shaft': {
    part: 'bearing', name: 'Ana mil', english: 'Main shaft',
    info: 'Çarktan generatör rotoruna uzanan dövme çelik mil, türbin torkunu rotora iletir.',
    translation: 'The forged steel shaft from the runner to the generator rotor carries the turbine torque.',
  },
  'shaft-coupling': {
    part: 'bearing', name: 'Mil kaplini', english: 'Shaft coupling',
    info: 'Türbin ve generatör millerini birleştiren flanşlı kaplin; 12 cıvata torku taşır.',
    translation: 'The flanged coupling joining the turbine and generator shafts; twelve bolts carry the torque.',
  },
  'turbine-guide-bearing': {
    part: 'bearing', name: 'Türbin kılavuz yatağı', english: 'Turbine guide bearing',
    info: 'Kapak üzerindeki yağ kazanında, mili çarkın hemen üstünde ortalayan radyal yatak.',
    translation: 'A radial bearing in an oil pot on the head cover, centring the shaft just above the runner.',
  },
  'bearing-bracket': {
    part: 'bearing', name: 'Yatak taşıyıcı konisi', english: 'Bearing support cone',
    info: 'İtme yatağını kapağa oturtan nervürlü çelik koni. Dönen kısımların ağırlığını ve su itmesini kapak üzerinden betona aktarır.',
    translation: 'The ribbed steel cone seating the thrust bearing on the head cover. It passes the rotating weight and hydraulic thrust through the cover to the concrete.',
  },
  'thrust-bearing': {
    part: 'bearing', name: 'İtme yatağı', english: 'Thrust bearing',
    info: 'Mile bağlı itme bileziği, yağ içindeki 8 pabucun üzerinde döner. Pabuçlar rotor, mil ve çarkın ağırlığını ve su itmesini taşır.',
    translation: 'The thrust collar on the shaft runs on eight pads in oil. The pads carry the weight of rotor, shaft and runner and the hydraulic thrust.',
  },
  'oil-bath': {
    part: 'bearing', name: 'Yağ banyosu', english: 'Oil bath',
    info: 'İtme pabuçlarını yağ içinde tutan bölünmüş döküm kazan ve kapağı. Yağ hattı yağı soğutma ve süzme için dolaştırır.',
    translation: 'The split cast housing and cover that keep the thrust pads in oil. The oil line circulates the oil for cooling and filtering.',
  },
  // Generator.
  'stator-frame': {
    part: 'generator', name: 'Stator gövdesi', english: 'Stator frame',
    info: 'Stator nüvesini taşıyan kaynaklı çelik gövde; dış yüzündeki nervürler onu rijitleştirir.',
    translation: 'The welded steel barrel that holds the stator core; ribs on its outside stiffen it.',
  },
  'stator-feet': {
    part: 'generator', name: 'Stator ayakları', english: 'Stator feet',
    info: 'Gövde, ankrajlı taban plakalarına oturan ayaklarla generatör döşemesine basar. Radyal kamalar ısınan gövdenin merkezde kalarak genleşmesine izin verir.',
    translation: 'The frame stands on feet on anchored sole plates in the generator floor. Radial keys let it grow when warm while keeping it centred.',
  },
  'stator-core': {
    part: 'generator', name: 'Stator nüvesi', english: 'Stator core',
    info: 'Havalandırma kanallarıyla bölünmüş ince elektrik sacı paketi; oluklarında stator sargısı yer alır.',
    translation: 'A stack of thin electrical steel sheets split by ventilation ducts; its slots hold the stator winding.',
  },
  'stator-winding': {
    part: 'generator', name: 'Stator sargısı', english: 'Stator winding',
    info: 'Oluklardaki bobin kenarlarında geçen kutupların alanı 10,5 kV gerilim indükler; alın bağlantıları ve faz baraları bobinleri birleştirir.',
    translation: 'The passing poles induce 10.5 kV in the coil sides in the slots; end turns and phase rings join the coils.',
  },
  'rotor-rim': {
    part: 'generator', name: 'Rotor jantı', english: 'Rotor rim',
    info: 'Kutupları taşıyan, saclardan istiflenmiş halka; uç plakaları paketi sıkar. Kütlesi ünitenin dönme ataletini sağlar.',
    translation: 'The ring stacked from punched steel sheet that carries the poles, clamped by end plates. Its mass gives the unit its rotating inertia.',
  },
  'rotor-poles': {
    part: 'generator', name: 'Rotor kutupları', english: 'Rotor poles',
    info: '24 çıkık kutup, uyarma akımı taşıyan bakır bobinleriyle dönen manyetik alanı oluşturur; 250 d/dk’da 50 Hz verir.',
    translation: 'Twenty-four salient poles with copper field coils carrying the excitation current make the rotating field; at 250 rpm they give 50 Hz.',
  },
  'rotor-spider': {
    part: 'generator', name: 'Rotor göbeği', english: 'Rotor spider',
    info: 'Mil göbeğinden janta uzanan kaynaklı kollar, rotorun torkunu ve ağırlığını mile aktarır.',
    translation: 'Welded arms from the shaft hub to the rim pass the rotor’s torque and weight to the shaft.',
  },
  'air-coolers': {
    part: 'generator', name: 'Hava-su soğutucuları', english: 'Air-water coolers',
    info: 'Gövde çevresindeki soğutucular, generatör içinde dolaşan havayı suyla soğutur. Soğutma suyu döşemeden gelen borularla girer ve çıkar.',
    translation: 'Coolers round the frame cool the air circulating inside the generator with water, which is fed and drained through pipes from the floor.',
  },
  'upper-bracket': {
    part: 'generator', name: 'Üst taşıyıcı ve kılavuz yatak', english: 'Upper bracket and guide bearing',
    info: 'Stator gövdesine cıvatalı I-kiriş kollar, ortadaki göbekte milin üst ucunu ortalayan kılavuz yatağı taşır.',
    translation: 'I-beam arms bolted to the stator frame carry, in their central hub, the guide bearing that centres the top of the shaft.',
  },
  'slip-rings': {
    part: 'generator', name: 'Bilezikler ve fırçalar', english: 'Slip rings and brushes',
    info: 'Mil ucundaki iki bakır bilezik, karbon fırçalar üzerinden kutup bobinlerine uyarma akımını iletir.',
    translation: 'Two copper rings at the top of the shaft take the excitation current to the field coils through carbon brushes.',
  },
  'slip-ring-hood': {
    part: 'generator', name: 'Bilezik muhafazası', english: 'Slip-ring hood',
    info: 'Bilezik ve fırçaları tozdan ve temastan koruyan sac muhafaza; muayene kapağı ve havalandırma panjuru vardır.',
    translation: 'The sheet-metal hood that keeps dust and hands off the slip rings and brushes, with an inspection door and a louvred vent.',
  },
  'terminal-box': {
    part: 'generator', name: 'Çıkış uçları kutusu', english: 'Terminal box',
    info: 'Stator sargısının 10,5 kV çıkış uçları bu kutudan çıkar ve kablo kanalıyla döşemenin altına iner.',
    translation: 'The 10.5 kV leads of the stator winding leave through this box and run down a conduit below the floor.',
  },
  'top-deck': {
    part: 'generator', name: 'Üst platform ve korkuluk', english: 'Top deck and railing',
    info: 'Üst taşıyıcı kolları üzerindeki baklava desenli sac platform; sarı korkuluk bakım sırasında kenarı korur.',
    translation: 'The chequer-plate deck on the upper bracket arms; the yellow railing guards its edge during maintenance.',
  },
  'access-ladder': {
    part: 'generator', name: 'Erişim merdiveni', english: 'Access ladder',
    info: 'Salon döşemesinden üst platforma çıkan, stator gövdesine bağlı merdiven.',
    translation: 'The ladder from the hall floor to the top deck, braced to the stator frame.',
  },
} satisfies Record<string, Entry>

export type ComponentId = keyof typeof catalogue
/** The named components of the plant unit, by id. */
export const unitComponents: Record<string, UnitComponent> = Object.fromEntries(
  Object.entries(catalogue).map(([id, entry]) => [id, { id, ...entry } as UnitComponent]),
)
/** The component an object belongs to: the nearest `userData.component` on it or its parents (none if marked `noPick`). */
export function componentOf(object: Object3D): UnitComponent | undefined {
  if (object.userData.noPick) return undefined
  for (let o: Object3D | null = object; o; o = o.parent) {
    const id = o.userData.component as string | undefined
    if (id) return unitComponents[id]
  }
  return undefined
}

import { batchCounts, derivedQuantities, identityOf, type Plant, ratings, templateById, templateDeviations, unitAddress } from '../1-equipment'
import { cRate, dod, efc, lifeEstimate, rte, soe, soh } from '../3-calc'

// Layer 5 · Knowledge. The basic battery concepts, each with a definition, its formula, a worked example on the chosen
// plant, and what it means to the four people who meet it: the owner-operator, the installer, the field operator and
// the engineer.
export type Text = { tr: string; en: string }
export type Viewer = 'owner' | 'installer' | 'field' | 'engineer'
export type Concept = {
  id: string
  title: Text
  short: Text
  formula?: string
  example?: (plant: Plant) => Text
  views: Record<Viewer, Text>
}

const n = (value: number, digits = 1) => value.toFixed(digits)
const both = (tr: string, en: string): Text => ({ tr, en })

export const VIEWERS: { id: Viewer; title: Text }[] = [
  { id: 'owner', title: both('İşletmeci', 'Owner-operator') },
  { id: 'installer', title: both('Kurulumcu', 'Installer') },
  { id: 'field', title: both('Saha operatörü', 'Field operator') },
  { id: 'engineer', title: both('Mühendis', 'Engineer') },
]

export const CONCEPTS: Concept[] = [
  {
    id: 'power-energy',
    title: both('Güç (kW) ve enerji (kWh)', 'Power (kW) and energy (kWh)'),
    short: both(
      'Güç, bir anda verilen ya da alınan akıştır; enerji, bu akışın zamanla toplamıdır. Bir batarya iki sayıyla anılır: 10 MW / 20 MWh, 10 MW gücü 2 saat boyunca verebilir demektir.',
      'Power is the flow at one moment; energy is that flow added up over time. A battery is quoted with both: 10 MW / 20 MWh can deliver 10 MW for 2 hours.'),
    formula: 'E [MWh] = P [MW] × t [h]',
    example: (p) => {
      const r = ratings(p)
      return both(`Seçili tesis: ${n(r.plantMW)} MW / ${n(r.plantMWh)} MWh, yani tam güçte yaklaşık ${n(r.durationH)} saat.`,
        `Chosen plant: ${n(r.plantMW)} MW / ${n(r.plantMWh)} MWh, about ${n(r.durationH)} hours at full power.`)
    },
    views: {
      owner: both('Gelir çoğunlukla enerjiden (MWh) gelir; şebeke hizmetleri ise güce (MW) ödenir. İkisinin oranı iş modelini belirler.',
        'Arbitrage earns on energy (MWh); grid services pay for power (MW). Their ratio sets the business case.'),
      installer: both('PCS, trafo ve kablolar güce göre; hücre sayısı ve alan enerjiye göre boyutlanır.',
        'PCS, transformers and cables are sized for power; cell count and footprint for energy.'),
      field: both('Ekranda MW anlık durumu, MWh ise kalan yedeği gösterir.', 'On screen, MW is what happens now; MWh is what is left.'),
      engineer: both('Nominal ve kullanılabilir enerji farklıdır; sözleşmede hangi sayaçta ve hangi SOC penceresinde ölçüldüğü yazılmalıdır.',
        'Nameplate and usable energy differ; the contract must state at which meter and within which SOC window it is measured.'),
    },
  },
  {
    id: 'soc',
    title: both('SOC · doluluk oranı', 'SOC · state of charge'),
    short: both('Bataryadaki yükün, o anki tam kapasiteye oranı. %0 boş, %100 dolu. BMS bunu akım sayarak ve gerilimden düzelterek tahmin eder.',
      'The charge in the battery as a share of its present full capacity. 0 % is empty, 100 % full. The BMS estimates it by counting current and correcting from voltage.'),
    formula: 'SOC = Q_kalan / Q_tam × 100',
    views: {
      owner: both('Planlanan satış ve hizmetler SOC penceresine sığmalıdır; pencere dışı her saat kayıptır.',
        'Planned sales and services must fit the SOC window; every hour outside it is lost.'),
      installer: both('Devreye almada BMS’in SOC kalibrasyonu tam şarj ve tam deşarj çevrimiyle doğrulanır.',
        'At commissioning, the BMS SOC calibration is verified with a full charge and discharge cycle.'),
      field: both('Raflar arasında SOC farkı birkaç puanı geçiyorsa dengeleme ya da arıza vardır; kayda geçirin.',
        'An SOC spread of more than a few points between racks means balancing or a fault; log it.'),
      engineer: both('LFP’nin düz gerilim eğrisi SOC tahminini zorlaştırır; periyodik tam şarj kalibrasyonu gerekir.',
        'LFP’s flat voltage curve makes SOC hard to estimate; periodic full-charge recalibration is needed.'),
    },
  },
  {
    id: 'soh',
    title: both('SOH · sağlık durumu', 'SOH · state of health'),
    short: both('Bugünkü tam kapasitenin, ilk günkü kapasiteye oranı. Batarya yaşlandıkça düşer; çoğu garantide ömür sonu %70’tir.',
      'Today’s full capacity as a share of the starting capacity. It falls as the battery ages; most warranties set end of life at 70 %.'),
    formula: 'SOH = E_ölçülen / E_başlangıç × 100',
    example: (p) => {
      const start = ratings(p).plantMWh
      return both(`Yıllık testte ${n(start * 0.94)} MWh ölçülürse SOH = %${n(soh(start * 0.94, start))}.`,
        `If the annual test measures ${n(start * 0.94)} MWh, SOH = ${n(soh(start * 0.94, start))} %.`)
    },
    views: {
      owner: both('SOH düştükçe satılabilir enerji azalır; kapasite artırımı planı buna göre yapılır.',
        'As SOH falls, saleable energy falls; augmentation is planned around it.'),
      installer: both('Başlangıç kapasite testi (SAT) SOH’nin referansıdır; koşulları tutanağa yazılır.',
        'The initial capacity test (SAT) is the SOH reference; its conditions go into the record.'),
      field: both('Yıllık kapasite testini aynı sıcaklık ve aynı güçte tekrarlayın; yoksa sonuçlar karşılaştırılamaz.',
        'Repeat the annual capacity test at the same temperature and power, or the results cannot be compared.'),
      engineer: both('BMS’in SOH tahmini ile sayaçtaki enerji testi ayrı tutulur; garanti talepleri test sonucuna dayanır.',
        'Keep the BMS SOH estimate apart from the metered energy test; warranty claims rest on the test.'),
    },
  },
  {
    id: 'soe',
    title: both('SOE · enerji durumu', 'SOE · state of energy'),
    short: both('Şu an çekilebilecek enerji, MWh olarak. SOC ve SOH birlikte belirler.', 'The energy that can be drawn now, in MWh. SOC and SOH set it together.'),
    formula: 'SOE = E_nominal × SOH × SOC',
    example: (p) => {
      const value = soe(60, 95, ratings(p).plantMWh)
      return both(`SOC %60, SOH %95 iken: ${n(value)} MWh.`, `At 60 % SOC and 95 % SOH: ${n(value)} MWh.`)
    },
    views: {
      owner: both('Teklif verilen enerji SOE’den fazla olamaz.', 'Energy offered cannot exceed SOE.'),
      installer: both('EMS’e hem SOC hem SOE sinyali bağlanır.', 'Both SOC and SOE signals are wired to the EMS.'),
      field: both('Planlı bakımda kalan enerji SOE’den okunur.', 'During planned work, read the remaining energy from SOE.'),
      engineer: both('SOE, kayıplar ve iç ihtiyaç düşülmeden önceki değerdir; sayaçtaki değer daha düşüktür.',
        'SOE is before losses and auxiliary load; the value at the meter is lower.'),
    },
  },
  {
    id: 'dod',
    title: both('DoD · deşarj derinliği', 'DoD · depth of discharge'),
    short: both('Bir çevrimde kullanılan kapasite payı. %90’dan %10’a inmek %80 DoD’dir. Derin çevrimler ömrü kısaltır.',
      'The share of capacity used in one cycle. Going from 90 % to 10 % is 80 % DoD. Deep cycles shorten life.'),
    formula: 'DoD = SOC_başlangıç − SOC_bitiş',
    example: () => both(`%95’ten %5’e: DoD = %${n(dod(95, 5), 0)}.`, `From 95 % to 5 %: DoD = ${n(dod(95, 5), 0)} %.`),
    views: {
      owner: both('Garantideki çevrim sayısı belirli bir DoD için verilir; daha derin kullanım garantiyi tüketir.',
        'The warranted cycle count is given for a set DoD; deeper use spends the warranty faster.'),
      installer: both('BMS ve EMS’teki SOC sınırları garantideki DoD’ye göre ayarlanır.', 'SOC limits in the BMS and EMS are set to the warranted DoD.'),
      field: both('SOC sınırlarının değiştirilmesi kayıt ve onay ister.', 'Changing SOC limits needs a record and approval.'),
      engineer: both('Ömür modeli DoD, C-oranı ve sıcaklığı birlikte ele alır.', 'The life model takes DoD, C-rate and temperature together.'),
    },
  },
  {
    id: 'c-rate',
    title: both('C-oranı', 'C-rate'),
    short: both('Gücün enerjiye oranı. 1C bataryayı 1 saatte, 0,5C 2 saatte boşaltır. Yüksek C daha çok ısı ve daha hızlı yaşlanma demektir.',
      'Power divided by energy. 1C empties the battery in 1 hour, 0.5C in 2 hours. Higher C means more heat and faster ageing.'),
    formula: 'C = P / E',
    example: (p) => {
      const r = ratings(p)
      return both(`${n(r.plantMW)} MW / ${n(r.plantMWh)} MWh = ${n(cRate(r.plantMW, r.plantMWh), 2)} C; hücre sınırı ${n(p.cell.maxC, 2)} C.`,
        `${n(r.plantMW)} MW / ${n(r.plantMWh)} MWh = ${n(cRate(r.plantMW, r.plantMWh), 2)} C; cell limit ${n(p.cell.maxC, 2)} C.`)
    },
    views: {
      owner: both('2 ve 4 saatlik sistemler farklı pazarlara hizmet eder; C-oranı bunu belirler.', '2- and 4-hour systems serve different markets; the C-rate sets which.'),
      installer: both('Soğutma kapasitesi en yüksek C-oranına göre seçilir.', 'Cooling is sized for the highest C-rate.'),
      field: both('Yüksek güçte raf sıcaklığı yükselir; alarm eşiklerini izleyin.', 'At high power rack temperature rises; watch the alarm thresholds.'),
      engineer: both('Hücrenin sürekli C sınırı sistemin anma C-oranının üstünde olmalıdır.', 'The cell’s continuous C limit must sit above the system’s rated C-rate.'),
    },
  },
  {
    id: 'rte',
    title: both('Çevrim verimi (RTE)', 'Round-trip efficiency (RTE)'),
    short: both('Geri verilen enerjinin alınan enerjiye oranı. Hücre, PCS, trafo kayıpları ve iç ihtiyaç bu oranı düşürür; tipik değer sayaçta %82–88.',
      'Energy returned over energy taken in. Cell, PCS and transformer losses and the auxiliary load lower it; typically 82–88 % at the meter.'),
    formula: 'RTE = E_deşarj / E_şarj × 100',
    example: () => both(`10 MWh alıp 8,6 MWh verirse RTE = %${n(rte(8.6, 10))}.`, `Taking 10 MWh and returning 8.6 MWh gives RTE = ${n(rte(8.6, 10))} %.`),
    views: {
      owner: both('Her puan verim, arbitraj marjından doğrudan düşer.', 'Every point of efficiency comes straight off the arbitrage margin.'),
      installer: both('Garanti verimin hangi sayaçta ve iç ihtiyaç dahil mi ölçüldüğü sözleşmede yazılır.',
        'The contract states at which meter the warranted efficiency is measured and whether auxiliary load is included.'),
      field: both('Klima ve pompalar sıcak günlerde iç ihtiyacı artırır; verim düşüşünün ilk nedeni budur.',
        'Air conditioning and pumps raise auxiliary load on hot days; it is the first cause of a drop in efficiency.'),
      engineer: both('Kayıplar ayrı ayrı izlenir: hücre (iç direnç), PCS, trafo (boşta ve yükte), kablolar ve iç ihtiyaç.',
        'Losses are tracked one by one: cells (internal resistance), PCS, transformer (no-load and load), cables and auxiliary load.'),
    },
  },
  {
    id: 'cycles',
    title: both('Eşdeğer tam çevrim ve ömür', 'Equivalent full cycles and life'),
    short: both('Deşarj edilen toplam enerjinin nominal enerjiye bölümü. Yarım çevrimler toplanarak sayılır. Ömür hem çevrime hem takvime bağlıdır.',
      'Total discharged energy divided by nameplate energy; partial cycles add up. Life depends on both cycles and calendar time.'),
    formula: 'EFC = ΣE_deşarj / E_nominal',
    example: (p) => {
      const r = ratings(p)
      return both(`Yılda ${n(r.plantMWh * 365, 0)} MWh deşarj = ${n(efc(r.plantMWh * 365, r.plantMWh), 0)} çevrim; günde 1 çevrimle tahmini ömür ${n(lifeEstimate(p.cell, 1))} yıl.`,
        `${n(r.plantMWh * 365, 0)} MWh discharged a year = ${n(efc(r.plantMWh * 365, r.plantMWh), 0)} cycles; at one cycle a day the estimated life is ${n(lifeEstimate(p.cell, 1))} years.`)
    },
    views: {
      owner: both('Garantiler genellikle “X yıl veya Y çevrim, hangisi önce dolarsa” şeklindedir.', 'Warranties usually read “X years or Y cycles, whichever comes first”.'),
      installer: both('Sayaç ve BMS çevrim sayaçları devreye almada sıfırlanır ve tutanağa yazılır.', 'Meter and BMS cycle counters are zeroed at commissioning and recorded.'),
      field: both('Aylık raporda EFC ve ortalama raf sıcaklığı birlikte verilir.', 'The monthly report gives EFC together with average rack temperature.'),
      engineer: both('Takvim yaşlanması sıcaklık ve ortalama SOC ile hızlanır; yüksek SOC’de beklemek de yaşlandırır.',
        'Calendar ageing speeds up with temperature and average SOC; resting at high SOC ages cells too.'),
    },
  },
  {
    id: 'balancing',
    title: both('Hücre dengeleme', 'Cell balancing'),
    short: both('Seri bağlı hücrelerin gerilimlerini eşit tutma işi. En zayıf hücre bütün dizinin kapasitesini sınırlar.',
      'Keeping the voltages of series cells equal. The weakest cell limits the whole string.'),
    views: {
      owner: both('Dengesizlik kullanılabilir enerjiyi sessizce azaltır.', 'Imbalance quietly reduces usable energy.'),
      installer: both('Devreye almada hücre gerilim farkı (ΔV) ölçülür ve kabul sınırıyla karşılaştırılır.',
        'At commissioning the cell voltage spread (ΔV) is measured and compared with the acceptance limit.'),
      field: both('Bir modülde ΔV sürekli büyüyorsa modül değişimi gündeme gelir.', 'If ΔV keeps growing in one module, its replacement is due.'),
      engineer: both('Pasif dengeleme fazlayı ısıya çevirir; aktif dengeleme enerjiyi hücreler arasında taşır.',
        'Passive balancing turns the excess into heat; active balancing moves energy between cells.'),
    },
  },
  {
    id: 'bms-pcs-ems',
    title: both('BMS, PCS ve EMS', 'BMS, PCS and EMS'),
    short: both('BMS hücreleri izler ve korur; PCS DC’yi AC’ye çevirir ve gücü ayarlar; EMS ne zaman ne kadar şarj ve deşarj yapılacağına karar verir.',
      'The BMS watches and protects the cells; the PCS converts DC to AC and sets the power; the EMS decides when and how much to charge and discharge.'),
    views: {
      owner: both('Gelir stratejisi EMS’te çalışır; BMS ve PCS sınırları bu stratejinin çerçevesidir.', 'The revenue strategy runs in the EMS; BMS and PCS limits frame it.'),
      installer: both('Üçünün haberleşmesi (Modbus, IEC 61850) devreye almada uçtan uca test edilir.', 'Communication between the three (Modbus, IEC 61850) is tested end to end at commissioning.'),
      field: both('Alarm hangi katmandan geliyorsa ilk müdahale oradan başlar: hücre alarmı BMS’ten, şebeke alarmı PCS’ten.',
        'Start where the alarm comes from: cell alarms from the BMS, grid alarms from the PCS.'),
      engineer: both('Koruma önceliği: BMS kontaktörü açar, PCS durur, EMS planı günceller.', 'Protection order: the BMS opens its contactors, the PCS stops, the EMS updates the plan.'),
    },
  },
  {
    id: 'safety',
    title: both('Termal kaçak ve güvenlik', 'Thermal runaway and safety'),
    short: both('Bir hücrenin kendi kendini ısıtarak kontrolsüz yanması. Algılama (gaz, duman, sıcaklık), havalandırma, söndürme ve hücreler arası yayılımın durdurulması birlikte ele alınır.',
      'A cell heating itself into an uncontrolled fire. Detection (gas, smoke, heat), ventilation, suppression and stopping spread between cells are handled together.'),
    views: {
      owner: both('Sigorta ve izinler yangın stratejisine bağlıdır; acil durum planı yerel itfaiye ile paylaşılır.',
        'Insurance and permits depend on the fire strategy; the emergency plan is shared with the local fire service.'),
      installer: both('Kabinler arası mesafe, patlama tahliye panelleri ve yangın algılama devreye almada test edilir.',
        'Spacing between cabinets, explosion vents and fire detection are tested at commissioning.'),
      field: both('Gaz alarmında kabine yaklaşılmaz, kapı açılmaz; acil durum prosedürü uygulanır.',
        'On a gas alarm, do not approach the cabinet or open its door; follow the emergency procedure.'),
      engineer: both('LFP kimyası NMC’ye göre daha geç ve daha az enerjiyle kaçağa girer, ama gaz riski yine vardır.',
        'LFP goes into runaway later and with less energy than NMC, but the gas hazard remains.'),
    },
  },
  {
    id: 'augmentation',
    title: both('Kapasite artırımı', 'Augmentation'),
    short: both('Yaşlanan bataryanın enerjisini sözleşme seviyesinde tutmak için zamanla yeni modül ya da raf eklemek.',
      'Adding modules or racks over time to keep an ageing battery’s energy at the contracted level.'),
    views: {
      owner: both('İlk yatırımda fazla kurulum mu, ileride ek mi daha ucuz, finansal modelde karşılaştırılır.',
        'Whether to overbuild at the start or add later is compared in the financial model.'),
      installer: both('Ek raflar için yer, kablo ve PCS DC aralığında pay bırakılır.', 'Room, cabling and PCS DC window margin are left for extra racks.'),
      field: both('Eski ve yeni modüller aynı dizide karıştırılmaz.', 'Old and new modules are not mixed in one string.'),
      engineer: both('Yeni rafların gerilimi eski rafların gerilim penceresine uymalıdır.', 'The new racks’ voltage must match the old racks’ window.'),
    },
  },
  {
    id: 'bos',
    title: both('BOS · yardımcı sistemler', 'BOS · balance of system'),
    short: both('Batarya ve dönüştürücü dışındaki her şey: soğutma, yangın algılama ve söndürme, SCADA ve haberleşme, yardımcı güç ve UPS, dağıtım panoları. Bataryayı serin, güvenli, beslenmiş ve görünür tutar.',
      'Everything besides the batteries and converters: cooling, fire detection and suppression, SCADA and communications, auxiliary power and UPS, distribution boards. It keeps the battery cool, safe, powered and visible.'),
    example: (p) => {
      const q = derivedQuantities(p)
      return both(`Seçili tesis: ${q.enclosure === 'cabinet' ? 'dış mekân kabini' : `${q.enclosure === '20ft' ? '20' : '40'} ft kabin`} başına ${q.cylindersPerBlock} söndürücü tüp, toplam ${q.cylinders}; blokların kendi tüketimi yaklaşık ${n(q.auxKVA, 0)} kVA.`,
        `Chosen plant: ${q.cylindersPerBlock} suppression cylinders per ${q.enclosure === 'cabinet' ? 'outdoor cabinet' : `${q.enclosure === '20ft' ? '20' : '40'} ft enclosure`}, ${q.cylinders} in all; the blocks’ own load is about ${n(q.auxKVA, 0)} kVA.`)
    },
    views: {
      owner: both('Arızaların ve duruşların önemli bir kısmı hücreden değil BOS’tan gelir; bakım sözleşmesi BOS’u da kapsamalıdır.',
        'Much of the downtime comes from the BOS, not the cells; the service contract must cover it too.'),
      installer: both('Soğutma, yangın ve yardımcı güç devreye almada ayrı ayrı ve birlikte (yangın senaryosunda soğutmanın durması gibi) test edilir.',
        'Cooling, fire and auxiliary power are tested one by one and together at commissioning (cooling stopping on a fire signal, for example).'),
      field: both('Soğutma ünitesi ya da yardımcı güç arızası, hücre alarmından önce gelir; BOS alarmları erken uyarıdır.',
        'A cooling unit or auxiliary supply fault comes before a cell alarm; BOS alarms are the early warning.'),
      engineer: both('Yardımcı yük tesisin verimini düşürür; sıcak iklimde soğutmanın elektrik tüketimi çevrim verimini birkaç puan etkiler.',
        'The auxiliary load lowers plant efficiency; in a hot climate cooling power moves round-trip efficiency by a few points.'),
    },
  },
  {
    id: 'battery-passport',
    title: both('Batarya pasaportu', 'Battery passport'),
    short: both('Bir bataryanın kimliğini, malzemesini, karbon ayak izini ve kullanım geçmişini (sağlık, çevrim, olumsuz olaylar) taşıyan dijital kayıt. AB’de 2 kWh üstü sanayi bataryaları için 2023/1542 sayılı yönetmelikle zorunlu hâle geliyor.',
      'A digital record of a battery’s identity, materials, carbon footprint and use (health, cycles, negative events). In the EU, Regulation 2023/1542 makes it mandatory for industrial batteries over 2 kWh.'),
    example: (p) => {
      const r = ratings(p)
      return both(`Seçili tesisin pasaportu ${n(r.plantMWh)} MWh anma enerjisi ve ${p.cell.cycles} anma çevrimiyle başlar; sağlık ve çevrim sayısı kullanım boyunca güncellenir.`,
        `The chosen plant’s passport starts at ${n(r.plantMWh)} MWh rated energy and ${p.cell.cycles} rated cycles; health and cycle count are updated through its life.`)
    },
    views: {
      owner: both('İkinci el satış, ikinci ömür ve geri dönüşümde değeri pasaporttaki sağlık ve olay kaydı belirler.',
        'For resale, second life and recycling, the passport’s health and event record sets the value.'),
      installer: both('Kurulumda her modülün seri numarası ve yeri pasaporta bağlanır; değişen modül de kaydedilir.',
        'At installation each module’s serial number and place are tied to the passport; a replaced module is recorded too.'),
      field: both('Olumsuz olaylar (aşırı sıcaklık, derin deşarj, yangın alarmı) onay ve notla kayda geçer; pasaport bunlardan beslenir.',
        'Negative events (overheating, deep discharge, fire alarms) are logged with acknowledgement and a note; the passport is fed from them.'),
      engineer: both('Sağlık tanımı ve ölçüm yöntemi yönetmeliğin ekleriyle uyumlu olmalı; ikizdeki alan grupları güncel metinle doğrulanmalıdır.',
        'The health definition and measurement method must match the regulation’s annexes; the twin’s field groups must be checked against the current text.'),
    },
  },
  {
    id: 'change-management',
    title: both('Değişiklik yönetimi', 'Change management'),
    short: both('Kanıtlanmış bir tasarımdan her sapmanın bilinçli, gerekçeli ve kayıtlı yapılması: ne değişti, kim değiştirdi, ne zaman ve neden. Tesis bir şablondan başlar; sapmalar görünür kalır.',
      'Making every departure from a proven design a conscious, reasoned and recorded one: what changed, who, when and why. A plant starts from a template and its deviations stay visible.'),
    example: (p) => {
      const template = templateById(p.template)
      if (!template) return both('Seçili tesis bir şablondan başlamadı; her seçim serbest ve kayıt altında.', 'The chosen plant did not start from a template; every choice is free and logged.')
      const count = templateDeviations(p, template.make()).length
      return both(`Seçili tesis “${template.label}” şablonundan başladı; şu an ${count} sapma var.`, `The chosen plant started from the “${template.label}” template and now has ${count} deviations.`)
    },
    views: {
      owner: both('Onaysız değişiklik garanti ve sigorta kapsamını riske atar; değişiklik kaydı denetimde kanıttır.',
        'An unapproved change puts warranty and insurance cover at risk; the change log is the evidence at audit.'),
      installer: both('Sahada yapılan her ikame (farklı model, farklı revizyon) projeye geri yazılır; “as-built” belge buradan çıkar.',
        'Every substitution on site (another model, another revision) is written back to the project; the as-built documents come from it.'),
      field: both('Bir birimi değiştirirken eski ve yeni birimin kimliği ile nedeni servis kaydına girilir.',
        'When a unit is replaced, the old and new identities and the reason go into the service record.'),
      engineer: both('Bir değişikliğin etkisi önce kurallar ve uyumluluk kontrolleriyle denetlenir, sonra onaylanır; geri dönüş yolu bilinir.',
        'A change’s effect is checked against the rules and compatibility checks first, then approved; the way back is known.'),
    },
  },
  {
    id: 'digital-thread',
    title: both('Dijital iplik', 'Digital thread'),
    short: both('Bir birimin tasarımdan üretime, kurulumdan işletmeye ve servise kadar bütün kayıtlarının tek bir kimlik üzerinden birbirine bağlanması. Bir alarmdan geriye, hangi parti ve revizyondan geldiğine ulaşılır.',
      'Linking every record of a unit, from design to production, installation, operation and service, through one identity. From an alarm you can trace back to the batch and revision it came from.'),
    example: (p) => {
      const place = { kind: 'module' as const, block: 1, rack: 1, module: 1 }
      const id = identityOf(p, place)
      return both(`${unitAddress(place)} adresindeki modül: seri ${id.serial}, parti ${id.batch}, revizyon ${id.revision}. Alarm, servis ve pasaport kayıtları bu kimliğe bağlanır.`,
        `The module at ${unitAddress(place)}: serial ${id.serial}, batch ${id.batch}, revision ${id.revision}. Alarms, service and passport records hang on this identity.`)
    },
    views: {
      owner: both('Bir sorunun bir partiye mi yoksa sahaya mı ait olduğu hızla ayrılır; tedarikçiyle görüşme veriye dayanır.',
        'Whether a problem belongs to a batch or to the site is told apart quickly; talks with the supplier rest on data.'),
      installer: both('Teslim alınan her birimin seri numarası yerleştirildiği adresle eşlenir; eşleme eksikse iplik kopar.',
        'Every unit received is matched to the address it goes in; a missing match breaks the thread.'),
      field: both('Alarm panelinde alarmları partiye ya da revizyona göre gruplayarak tekrarlayan bir kökü görebilirsiniz.',
        'Grouping alarms by batch or revision in the alarm panel shows a recurring root.'),
      engineer: both('Kimlik anahtarı (seri no) bütün sistemlerde aynı olmalı; PLM, ERP ve saha kayıtları bu anahtarla birleşir.',
        'The identity key (serial number) must be the same in every system; PLM, ERP and field records join on it.'),
    },
  },
  {
    id: 'containment',
    title: both('Sınırlama (containment) önlemleri', 'Containment actions'),
    short: both('Bir hatanın kökü bulunana kadar yayılmasını durdurmak için alınan geçici önlemler: şüpheli partiyi bekletmek, sahadaki birimleri incelemek, gerekirse karantinaya almak. Kalıcı düzeltme ayrıca yapılır.',
      'Temporary measures that stop a defect spreading until its root is found: holding the suspect batch, inspecting the units in the field, quarantining them if needed. The permanent fix comes separately.'),
    example: (p) => {
      const last = batchCounts(p).modules.at(-1)
      return last
        ? both(`Seçili tesiste ${last.id} partisinden (rev. ${last.revision}) ${last.units} modül var; bu partiye bir sınırlama kararı bu kadar birimi kapsar.`,
          `The chosen plant has ${last.units} modules from batch ${last.id} (rev. ${last.revision}); a containment decision on it covers that many units.`)
        : both('Seçili tesiste parti kaydı yok.', 'The chosen plant has no batch record.')
    },
    views: {
      owner: both('Sınırlama gücü ya da enerjiyi geçici olarak düşürebilir; sözleşme yükümlülükleri ve tedarikçi sorumluluğu birlikte değerlendirilir.',
        'Containment may lower power or energy for a time; contract obligations and supplier liability are weighed together.'),
      installer: both('Bekletilen partiden birim kurulmaz; depodaki birimler etiketlenir ve ayrılır.',
        'No unit from a held batch is installed; units in stock are tagged and set apart.'),
      field: both('İnceleme listesi parti ve adrese göre çıkar; her inceleme sonucu servis kaydına girilir.',
        'The inspection list comes out by batch and address; each result goes into the service record.'),
      engineer: both('Sınırlamanın kapsamı veriyle sınırlanır: aynı partinin diğer birimlerinde de aynı belirti var mı, yoksa tek bir blokta mı?',
        'The scope is bounded by data: do other units of the same batch show the same sign, or is it all in one block?'),
    },
  },
]

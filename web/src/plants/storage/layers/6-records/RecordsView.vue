<script setup lang="ts">
import { computed, ref } from 'vue'
import { number } from '../../format'
import { language, t } from '../../i18n'
import { BOS_ROLES, identityOf, type Plant, type UnitPlace, unitAddress } from '../1-equipment'
import type { AlarmKind, UsageData } from '../3-calc'
import ApprovalView from './ApprovalView.vue'
import { bomCompare } from './bom'
import GenealogyView from './GenealogyView.vue'
import { passportDocument, passportFileName } from './passport'
import RootCauseView from './RootCauseView.vue'
import SupplyRiskView from './SupplyRiskView.vue'
import { acknowledge, addService, eventOrder, type RecordBook, SERVICE_KINDS, type ServiceKind, setWhy } from './records'

// Layer 6 screen: the plant's records. Events and alarms with acknowledgement, the service history of each unit,
// and the change log. Whoever is named at the top signs what is entered here.
const plant = defineModel<Plant>('plant', { required: true })
const book = defineModel<RecordBook>('book', { required: true })
const operator = defineModel<string>('operator', { required: true })
/** Usage data from the calculations layer, for the battery passport. */
const props = defineProps<{ usage: UsageData }>()

const when = (iso: string) => new Date(iso).toLocaleString(language.value === 'en' ? 'en-GB' : 'tr-TR', { dateStyle: 'short', timeStyle: 'short' })
const now = () => new Date().toISOString()
const who = computed(() => operator.value.trim() || t('Bilinmiyor'))

// Events: open and unacknowledged first.
const openOnly = ref(false)
const events = computed(() => eventOrder(book.value.events).filter((event) => !openOnly.value || !event.clearedAt))
const unacked = computed(() => book.value.events.filter((event) => !event.ack && !event.clearedAt).length)
const kindName = (kind: AlarmKind) => ({
  'hot-cell': t('Isınan hücre'), 'weak-cell': t('Hücre gerilimi sapıyor'), cooling: t('Raf soğutma arızası'), 'pcs-heat': t('PCS aşırı ısınma'),
  'hvac-fail': t('Soğutma ünitesi durdu'), 'hvac-capacity': t('Soğutma kapasitesi yetersiz'), fire: t('Yangın sistemi alarmı'),
  'comms-loss': t('Haberleşme kesildi'), 'aux-loss': t('Yardımcı güç kesildi'),
})[kind] ?? kind
const ackNote = ref<Record<string, string>>({})
function ack(id: string) { book.value = acknowledge(book.value, id, who.value, now(), ackNote.value[id]?.trim() || undefined) }
const valueText = (value: number, unit: string) => `${number(value, unit === 'V' ? 3 : unit === '°C' || unit === '%' ? 1 : 0)} ${unit === 'min' ? t('dk') : unit}`

// Service: pick the unit, say what was done; a replacement takes the fitted unit's identity.
type PlaceKind = UnitPlace['kind']
const placeKinds: PlaceKind[] = ['rack', 'module', ...BOS_ROLES]
const placeKind = ref<PlaceKind>('module')
const pBlock = ref(1), pRack = ref(1), pModule = ref(1)
const kindLabel = (kind: PlaceKind) => ({
  rack: t('Raf'), module: t('Modül'), pcs: t('PCS'), hvac: t('Soğutma ünitesi'), fire: t('Yangın sistemi'), scada: t('SCADA'), aux: t('Yardımcı güç'), distribution: t('Dağıtım panosu'),
})[kind]
const clamp = (v: number, max: number) => Math.min(Math.max(1, Math.round(v) || 1), Math.max(1, max))
const place = computed<UnitPlace>(() => {
  const block = clamp(pBlock.value, placeKind.value === 'scada' || placeKind.value === 'aux' ? 1 : plant.value.blocks)
  if (placeKind.value === 'rack' || placeKind.value === 'module')
    return { kind: placeKind.value, block, rack: clamp(pRack.value, plant.value.racksPerBlock), module: clamp(pModule.value, plant.value.rack.modules) }
  return { kind: placeKind.value, block }
})
const address = computed(() => unitAddress(place.value))
const identity = computed(() => identityOf(plant.value, place.value))
const serviceKind = ref<ServiceKind>('inspection')
const serviceName = (kind: ServiceKind) => ({
  inspection: t('Muayene'), repair: t('Onarım'), replacement: t('Değişim'), firmware: t('Yazılım güncellemesi'), cleaning: t('Temizlik'),
})[kind]
const serviceDate = ref(new Date().toISOString().slice(0, 10))
const note = ref('')
const fitted = ref({ serial: '', batch: '', revision: '' })
const canSave = computed(() => note.value.trim().length > 0 && (serviceKind.value !== 'replacement' || fitted.value.serial.trim().length > 0))
function saveService() {
  if (!canSave.value) return
  const at = new Date(`${serviceDate.value}T12:00:00`).toISOString()
  const result = addService(book.value, plant.value, place.value, {
    at, who: who.value, kind: serviceKind.value, note: note.value.trim(),
    ...(serviceKind.value === 'replacement' ? { fitted: { serial: fitted.value.serial.trim(), batch: fitted.value.batch.trim(), revision: fitted.value.revision.trim() } } : {}),
  })
  book.value = result.book
  if (result.plant !== plant.value) plant.value = result.plant
  note.value = ''
  fitted.value = { serial: '', batch: '', revision: '' }
}
const serviceFilter = ref('')
const service = computed(() => {
  const f = serviceFilter.value.trim().toUpperCase()
  return [...book.value.service].filter((entry) => !f || entry.unit.includes(f)).sort((a, b) => b.at.localeCompare(a.at))
})

// Design BOM against service BOM: by batch and revision for each kind, then the units that differ.
const bom = computed(() => bomCompare(plant.value, book.value))
const bomGroups = computed(() => bom.value.groups.filter((group) => group.units > 0))
const identityText = (id: { serial: string; batch: string; revision: string }) =>
  `${id.serial}${id.batch !== '—' ? ` · ${id.batch}` : ''} · ${t('Rev.')} ${id.revision}`
const delta = (line: { design: number; service: number }) => line.service - line.design
// Changes: newest first, a page at a time.
const shown = ref(50)
const changes = computed(() => [...book.value.changes].reverse().slice(0, shown.value))
function why(id: string, value: string) { book.value = setWhy(book.value, id, value.trim()) }
// Battery passport: the usage figures at a glance and the whole document as a JSON file.
const passportKpis = computed(() => {
  const u = props.usage
  return [
    { label: t('Sağlık (SOH)'), value: `${number(u.stateOfHealth.sohPct, 1)} %` },
    { label: t('Kalan kapasite'), value: `${number(u.stateOfHealth.remainingMWh, 1)} / ${number(u.stateOfHealth.ratedMWh, 1)} MWh` },
    { label: t('Eşdeğer tam çevrim'), value: `${number(u.throughput.equivalentCycles, 0)} / ${number(u.throughput.ratedCycles, 0)}` },
    { label: t('Çevrim verimi (RTE)'), value: u.throughput.roundTripPct === null ? '—' : `${number(u.throughput.roundTripPct, 1)} %` },
    { label: t('Aşırı sıcaklıkta geçen süre'), value: `${number(u.temperature.hoursCold + u.temperature.hoursHot, 1)} ${t('sa')}` },
    { label: t('Sınır dışı sıcaklıkta şarj'), value: `${number(u.temperature.chargingOutsideH, 1)} ${t('sa')}` },
    { label: t('Olumsuz olay'), value: `${u.negativeEvents.count} (${t('{n} kritik', { n: u.negativeEvents.critical })})` },
    { label: t('Kayıt süresi'), value: `${number(u.logSpanH, 1)} ${t('sa')}` },
  ]
})
function downloadPassport() {
  const at = now()
  const doc = passportDocument(plant.value, props.usage, book.value, at)
  const url = URL.createObjectURL(new Blob([JSON.stringify(doc, null, 2)], { type: 'application/json' }))
  const link = document.createElement('a')
  link.href = url
  link.download = passportFileName(plant.value, at)
  link.click()
  URL.revokeObjectURL(url)
}
const short = (text?: string) => (text === undefined ? '—' : text.length > 40 ? `${text.slice(0, 40)}…` : text)
// Catalogue names and default texts in a change are shown in the reader's language; typed values as typed.
const inReaderLanguage = (text?: string) => (text === undefined ? undefined : t(text))
</script>

<template>
  <section class="layer records">
    <header class="layer-head">
      <h2>{{ t('Kayıtlar') }}</h2>
      <p>{{ t('Tesisin hafızası: olay ve alarm geçmişi (onaylı), birim birim bakım ve servis geçmişi, değişiklik kaydı (ne, kim, ne zaman, neden). Kayıtlar bu tarayıcıda tutulur.') }}</p>
    </header>
    <div class="form">
      <label>{{ t('Kayıt yapan') }}<input :value="t(operator)" :placeholder="t('Ad ya da görev')" @input="operator = ($event.target as HTMLInputElement).value"></label>
      <p class="note">{{ t('Ekipman sayfasındaki her değişiklik buraya kendiliğinden yazılır; nedenini sonradan ekleyebilirsiniz.') }}</p>
    </div>

    <section class="panel block" :aria-label="t('Batarya pasaportu')">
      <header><h3>{{ t('Batarya pasaportu') }}</h3>
        <button type="button" class="primary push" @click="downloadPassport">{{ t('Pasaport verisini indir (JSON)') }}</button></header>
      <p class="note">{{ t('Kimlik (ekipman), parçaların geldiği partiler ve değişen birimler, kullanım verisi (sağlık, çevrim, sıcaklık ve doluluk kayıtları), olumsuz olaylar ve servis geçmişi tek dosyada. Kullanım kayıtları son simülasyon çalışmasından gelir.') }}</p>
      <dl class="kpis"><div v-for="kpi in passportKpis" :key="kpi.label"><dt>{{ kpi.label }}</dt><dd>{{ kpi.value }}</dd></div></dl>
      <p class="note small">{{ t('Alan grupları AB 2023/1542 Ek XIII madde 4 (kullanımdan doğan veriler: çevrim sayısı, olumsuz olaylar, düzenli izlenen değerler) ve Ek VII (sağlık durumu parametreleri) okumasına göredir; resmî bir pasaport biçimi değildir. Madde eşlemesi yönetmeliğin güncel konsolide metniyle doğrulanmalıdır.') }}</p>
    </section>

    <section class="panel block" :aria-label="t('Olay ve alarm geçmişi')">
      <header><h3>{{ t('Olay ve alarm geçmişi') }}</h3>
        <span class="chip" :class="{ hot: unacked }">{{ t('{n} onay bekliyor', { n: unacked }) }}</span>
        <label class="check"><input v-model="openOnly" type="checkbox">{{ t('Yalnız süren olaylar') }}</label></header>
      <p v-if="!events.length" class="note">{{ t('Kayıtlı olay yok. 3B sahada bir arıza senaryosu seçin ya da simülasyonu oynatın.') }}</p>
      <div v-else class="scroll">
        <table>
          <thead><tr><th>{{ t('Seviye') }}</th><th>{{ t('Olay') }}</th><th>{{ t('Birim') }}</th><th>{{ t('Değer') }}</th><th>{{ t('Başladı') }}</th><th>{{ t('Bitti') }}</th><th>{{ t('Onay') }}</th></tr></thead>
          <tbody>
            <tr v-for="event in events.slice(0, 200)" :key="event.id" :class="{ open: !event.clearedAt }">
              <td><span class="level" :class="event.level">{{ event.level === 'critical' ? t('Kritik') : t('Uyarı') }}</span></td>
              <td>{{ kindName(event.kind) }}</td>
              <td class="mono">{{ event.unit }}</td>
              <td class="num">{{ valueText(event.value, event.valueUnit) }}</td>
              <td>{{ when(event.raisedAt) }}<small v-if="event.simClock">{{ event.simClock }}</small></td>
              <td>{{ event.clearedAt ? when(event.clearedAt) : t('sürüyor') }}</td>
              <td>
                <span v-if="event.ack">{{ t(event.ack.by) }} · {{ when(event.ack.at) }}<small v-if="event.ack.note">{{ event.ack.note }}</small></span>
                <span v-else class="ack"><input v-model="ackNote[event.id]" :placeholder="t('Not (isteğe bağlı)')" :aria-label="t('Onay notu')">
                  <button type="button" class="ghost" @click="ack(event.id)">{{ t('Onayla') }}</button></span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <GenealogyView v-model:book="book" :plant="plant" :who="who"/>

    <RootCauseView v-model:book="book" :plant="plant" :who="who"/>

    <SupplyRiskView v-model:book="book" :plant="plant" :who="who"/>

    <section class="panel block" :aria-label="t('Tasarım BOM ve servis BOM')">
      <header><h3>{{ t('Tasarım BOM ve servis BOM') }}</h3>
        <span class="chip" :class="{ hot: bom.changed }">{{ t('{c} / {u} birim tasarımdan farklı', { c: bom.changed, u: bom.units }) }}</span></header>
      <p class="note">{{ t('Tasarım: üretim kaydının her yere koyduğu birim (kurulum sırasıyla partiler, parti ya da rol başına revizyon). Serviste: bugün orada duran birim; serviste değiştirilen her birim kendi kimliğiyle sayılır.') }}</p>
      <div class="scroll">
        <table class="bom">
          <thead><tr><th>{{ t('Birim türü') }}</th><th>{{ t('Parti') }}</th><th>{{ t('Revizyon') }}</th><th class="num">{{ t('Tasarım') }}</th><th class="num">{{ t('Serviste') }}</th><th class="num">{{ t('Fark') }}</th></tr></thead>
          <tbody>
            <template v-for="group in bomGroups" :key="group.kind">
              <tr v-for="(line, i) in group.lines" :key="`${line.batch}|${line.revision}`" :class="{ first: i === 0 }">
                <td><template v-if="i === 0"><strong>{{ kindLabel(group.kind) }}</strong><small>{{ t('{n} birim', { n: group.units }) }}<template v-if="group.changed"> · {{ t('{n} değişti', { n: group.changed }) }}</template></small></template></td>
                <td class="mono">{{ line.batch }}</td><td class="mono">{{ line.revision }}</td>
                <td class="num">{{ line.design }}</td><td class="num">{{ line.service }}</td>
                <td class="num" :class="{ up: delta(line) > 0, down: delta(line) < 0 }">{{ delta(line) > 0 ? `+${delta(line)}` : delta(line) || '—' }}</td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
      <h4>{{ t('Tasarımdan farklı birimler') }}</h4>
      <p v-if="!bom.changes.length" class="note">{{ t('Bütün birimler tasarımdaki gibi. Bir değişim servis kaydı girildiğinde burada görünür.') }}</p>
      <div v-else class="scroll">
        <table>
          <thead><tr><th>{{ t('Birim') }}</th><th>{{ t('Tasarım') }}</th><th>{{ t('Serviste') }}</th><th>{{ t('Değişim') }}</th></tr></thead>
          <tbody>
            <tr v-for="change in bom.changes" :key="change.address"><td class="mono">{{ change.address }}</td>
              <td class="mono">{{ identityText(change.design) }}</td>
              <td class="mono" :class="{ rev: change.design.revision !== change.service.revision }">{{ identityText(change.service) }}
                <small v-if="change.design.revision !== change.service.revision">{{ t('revizyon farklı') }}</small></td>
              <td><template v-if="change.visit">{{ when(change.visit.at) }} · {{ t(change.visit.who) }}<small>{{ change.visit.note }}</small></template>
                <template v-else>{{ t('Elle girilmiş kimlik') }}</template></td></tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="panel block" :aria-label="t('Bakım ve servis geçmişi')">
      <header><h3>{{ t('Bakım ve servis geçmişi') }}</h3></header>
      <div class="service-form">
        <label>{{ t('Birim türü') }}<select v-model="placeKind"><option v-for="kind in placeKinds" :key="kind" :value="kind">{{ kindLabel(kind) }}</option></select></label>
        <label v-if="placeKind !== 'scada' && placeKind !== 'aux'">{{ t('Blok') }}<input v-model.number="pBlock" type="number" min="1" :max="plant.blocks"></label>
        <label v-if="placeKind === 'rack' || placeKind === 'module'">{{ t('Raf') }}<input v-model.number="pRack" type="number" min="1" :max="plant.racksPerBlock"></label>
        <label v-if="placeKind === 'module'">{{ t('Modül') }}<input v-model.number="pModule" type="number" min="1" :max="plant.rack.modules"></label>
        <label>{{ t('İşlem') }}<select v-model="serviceKind"><option v-for="kind in SERVICE_KINDS" :key="kind" :value="kind">{{ serviceName(kind) }}</option></select></label>
        <label>{{ t('Tarih') }}<input v-model="serviceDate" type="date"></label>
        <label class="wide">{{ t('Ne yapıldı') }}<input v-model="note" :placeholder="t('Bulgu ve yapılan iş')"></label>
        <template v-if="serviceKind === 'replacement'">
          <label>{{ t('Takılan birimin seri no') }}<input v-model="fitted.serial"></label>
          <label>{{ t('Parti') }}<input v-model="fitted.batch"></label>
          <label>{{ t('Revizyon') }}<input v-model="fitted.revision"></label>
        </template>
      </div>
      <p class="note"><span class="mono">{{ address }}</span> · {{ t('Seri no') }} {{ identity.serial }}<template v-if="identity.batch !== '—'"> · {{ t('Parti') }} {{ identity.batch }}</template> · {{ t('Revizyon') }} {{ identity.revision }}</p>
      <div><button type="button" class="primary" :disabled="!canSave" @click="saveService">{{ t('Servis kaydı ekle') }}</button></div>
      <label class="filter">{{ t('Birime göre süz') }}<input v-model="serviceFilter" placeholder="B1-R03"></label>
      <p v-if="!service.length" class="note">{{ t('Servis kaydı yok.') }}</p>
      <div v-else class="scroll">
        <table>
          <thead><tr><th>{{ t('Tarih') }}</th><th>{{ t('Birim') }}</th><th>{{ t('İşlem') }}</th><th>{{ t('Ne yapıldı') }}</th><th>{{ t('Kim') }}</th><th>{{ t('Değişim') }}</th></tr></thead>
          <tbody>
            <tr v-for="entry in service" :key="entry.id"><td>{{ when(entry.at) }}</td><td class="mono">{{ entry.unit }}</td><td>{{ serviceName(entry.kind) }}</td><td>{{ t(entry.note) }}</td><td>{{ t(entry.who) }}</td>
              <td><template v-if="entry.removed">{{ entry.removed.serial }} → {{ entry.fitted?.serial }}</template></td></tr>
          </tbody>
        </table>
      </div>
    </section>

    <ApprovalView v-model:plant="plant" v-model:book="book" :who="who"/>

    <section class="panel block" :aria-label="t('Değişiklik kaydı')">
      <header><h3>{{ t('Değişiklik kaydı') }}</h3><span class="chip">{{ book.changes.length }}</span></header>
      <p v-if="!changes.length" class="note">{{ t('Değişiklik yok. Ekipman sayfasında bir değer değiştirin.') }}</p>
      <div v-else class="scroll">
        <table>
          <thead><tr><th>{{ t('Ne zaman') }}</th><th>{{ t('Kim') }}</th><th>{{ t('Ne') }}</th><th>{{ t('Önce') }}</th><th>{{ t('Sonra') }}</th><th>{{ t('Neden') }}</th></tr></thead>
          <tbody>
            <tr v-for="entry in changes" :key="entry.id"><td>{{ when(entry.at) }}</td><td>{{ t(entry.who) }}</td><td class="mono">{{ entry.what }}</td>
              <td :title="inReaderLanguage(entry.from)">{{ short(inReaderLanguage(entry.from)) }}</td><td :title="inReaderLanguage(entry.to)">{{ short(inReaderLanguage(entry.to)) }}</td>
              <td><input :value="entry.why" :placeholder="t('Neden?')" :aria-label="t('Neden')" @change="why(entry.id, ($event.target as HTMLInputElement).value)"></td></tr>
          </tbody>
        </table>
      </div>
      <button v-if="book.changes.length > shown" type="button" class="ghost" @click="shown += 50">{{ t('Daha fazla göster') }}</button>
    </section>
  </section>
</template>

<style scoped>
.form { display:grid; grid-template-columns:minmax(200px, 320px) 1fr; align-items:end; gap:12px; padding:14px; border:1px solid var(--line); border-radius:var(--radius); background:var(--panel); box-shadow:var(--shadow); }
.note { margin:0; color:var(--dim); font-size:var(--text-sm); }
.block { display:grid; gap:10px; padding:14px; }
.block header { display:flex; flex-wrap:wrap; align-items:center; gap:10px; }
.block h3 { margin:0; font-size:var(--text-md); }
.chip.hot { border-color:var(--danger, #dc2626); color:var(--danger, #dc2626); }
.check { display:flex; flex-direction:row; align-items:center; gap:6px; margin-left:auto; font-size:var(--text-sm); }
.check input { width:auto; height:auto; margin:0; }
.scroll { overflow:auto; max-height:420px; }
table { width:100%; border-collapse:collapse; font-size:var(--text-sm); }
th { position:sticky; top:0; padding:4px 10px 6px 0; background:var(--panel); color:var(--dim); font-size:var(--text-xs); font-weight:600; text-align:left; }
td { padding:5px 10px 5px 0; border-top:1px solid var(--line); vertical-align:top; }
td small { display:block; color:var(--faint); font-size:var(--text-xs); }
tr.open td { background:color-mix(in srgb, var(--amber) 9%, transparent); }
.num { font-variant-numeric:tabular-nums; white-space:nowrap; }
.mono { font-family:ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size:var(--text-xs); white-space:nowrap; }
.level { font-size:var(--text-xs); font-weight:600; }
.level.critical { color:var(--danger, #dc2626); }
.level.warning { color:var(--warning, #b45309); }
.ack { display:flex; gap:6px; }
.ack input { min-width:120px; }
.service-form { display:grid; grid-template-columns:repeat(auto-fill, minmax(150px, 1fr)); gap:10px; }
.service-form .wide { grid-column:span 2; }
.filter { max-width:240px; }
.push { margin-left:auto; }
.kpis { display:flex; flex-wrap:wrap; gap:6px 28px; margin:0; }
.kpis div { display:grid; }
.kpis dt { color:var(--faint); font-size:var(--text-xs); }
.kpis dd { margin:0; font-size:16px; font-weight:650; font-variant-numeric:tabular-nums; }
.small { font-size:var(--text-xs); }
td input { width:100%; min-width:140px; }
.primary:disabled, .ghost:disabled { opacity:.45; cursor:default; }
.block h4 { margin:4px 0 0; font-size:var(--text-sm); }
.bom tr.first td { border-top:1px solid var(--line-strong, #cfd6dd); }
.bom tr:not(.first) td { border-top-color:transparent; }
td.up { color:var(--accent, #257de0); font-weight:600; }
td.down { color:var(--dim); }
td.rev { color:var(--warning, #b45309); }
</style>

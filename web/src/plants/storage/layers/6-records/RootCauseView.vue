<script setup lang="ts">
import { computed, ref, shallowRef } from 'vue'
import { number } from '../../format'
import { language, t } from '../../i18n'
import type { Plant } from '../1-equipment'
import type { GroupBy, IdentityGroup } from '../3-calc'
import { exampleGenealogyCsv, parseGenealogyCsv, processFinding } from './genealogy'
import type { RecordBook } from './records'
import {
  type ContainmentStep, closeContainment, exampleFaultBook, type Fault, openContainment, openStepsFor, rootCauseGroups, suggestedSteps, unitsOfGroup,
} from './rootcause'

// Layer 6 screen: faults in the records grouped by batch or revision, and containment steps opened from a group as
// notes. The example records can be tried without touching the plant's own.
const props = defineProps<{ plant: Plant; who: string }>()
const book = defineModel<RecordBook>('book', { required: true })

const by = ref<GroupBy>('batch')
const demo = ref(false)
// The example records come with an example genealogy, so the process comparison can be tried as well.
const demoBook = shallowRef<RecordBook>({
  ...exampleFaultBook(),
  genealogy: { importedAt: '2026-04-30T00:00:00.000Z', who: t('Örnek'), file: 'ornek-soy-agaci.csv', steps: parseGenealogyCsv(exampleGenealogyCsv(props.plant)).steps },
})
const active = computed({
  get: () => (demo.value ? demoBook.value : book.value),
  set: (value: RecordBook) => { if (demo.value) demoBook.value = value; else book.value = value },
})
const groups = computed(() => rootCauseGroups(props.plant, active.value, by.value))
const picked = ref<string | null>(null)
const group = computed(() => groups.value.find((item) => item.key === picked.value) ?? null)
const note = ref('')
const closeNote = ref<Record<string, string>>({})
const now = () => new Date().toISOString()
const when = (iso: string) => new Date(iso).toLocaleDateString(language.value === 'en' ? 'en-GB' : 'tr-TR')

const familyName = (family: string) => ({
  module: t('Modül'), rack: t('Raf'), pcs: t('PCS'), hvac: t('Soğutma ünitesi'), fire: t('Yangın sistemi'), scada: t('SCADA'), aux: t('Yardımcı güç'),
  distribution: t('Dağıtım panosu'),
})[family] ?? family
const groupName = (g: Pick<IdentityGroup<Fault>, 'family' | 'batch' | 'revision'>) => [familyName(g.family), g.batch, t('rev. {r}', { r: g.revision })].filter(Boolean).join(' · ')
const stepName = (step: ContainmentStep) => ({ hold: t('Partiyi beklet'), inspect: t('Birimleri incele'), quarantine: t('Karantinaya al') })[step]
const stepWhat = (step: ContainmentStep) => ({
  hold: t('Depodaki ve yoldaki birimler kurulmaz, etiketlenir; tedarikçiye bildirilir.'),
  inspect: t('Sahadaki birimler listeye göre incelenir; sonuçlar servis kaydına girer.'),
  quarantine: t('Birimler devreden çıkarılır ya da güçleri sınırlanır; kök bulunana kadar kullanılmaz.'),
})[step]
const lift = (g: IdentityGroup<Fault>) => (g.lift === null ? '—' : g.lift === Number.POSITIVE_INFINITY ? t('yalnız bu grupta') : `×${number(g.lift, 1)}`)
const openFor = computed(() => (group.value ? openStepsFor(active.value, group.value) : []))
const suggested = computed(() => (group.value ? suggestedSteps(group.value) : []))
function open(step: ContainmentStep) {
  if (!group.value) return
  active.value = openContainment(active.value, props.plant, group.value, step, props.who, now(), note.value.trim())
  note.value = ''
}
function close(id: string) { active.value = closeContainment(active.value, id, props.who, now(), closeNote.value[id]?.trim() || undefined) }
const notes = computed(() => [...(active.value.containment ?? [])].sort((a, b) => Number(!!a.closed) - Number(!!b.closed) || b.at.localeCompare(a.at)))
function setDemo(on: boolean) { demo.value = on; picked.value = null }
// The process history of the group's faulty units against the rest of its batch or revision, from the genealogy.
const process = computed(() => {
  const g = group.value, genealogy = active.value.genealogy
  if (!g || !genealogy) return null
  return processFinding(props.plant, genealogy, g.items.map((fault) => fault.unit), unitsOfGroup(props.plant, g))
})
const standing = computed(() => process.value?.stations.filter((row) => row.stands) ?? [])
const apart = computed(() => process.value?.params.filter((row) => row.apart) ?? [])
const rangeText = (r: { min: number; max: number }) => (r.min === r.max ? number(r.min, 1) : `${number(r.min, 1)}–${number(r.max, 1)}`)
</script>

<template>
  <section class="panel block root" :aria-label="t('Kök neden yardımcısı')">
    <header><h3>{{ t('Kök neden yardımcısı') }}</h3>
      <fieldset class="modes" :aria-label="t('Grupla')">
        <button type="button" :aria-pressed="by === 'batch'" @click="by = 'batch'">{{ t('Parti') }}</button>
        <button type="button" :aria-pressed="by === 'revision'" @click="by = 'revision'">{{ t('Revizyon') }}</button>
      </fieldset>
      <label class="demo"><input type="checkbox" :checked="demo" @change="setDemo(($event.target as HTMLInputElement).checked)"> {{ t('Örnek kayıtlarla dene') }}</label>
    </header>
    <p class="hint">{{ t('Olaylar ile onarım ve değişim kayıtları, birimin geldiği partiye ya da revizyona göre toplanır. Diğerlerinden belirgin biçimde sık arızalanan grup öne çıkar; bir gruptan sınırlama adımlarını not olarak açabilirsiniz.') }}
      <strong v-if="demo">{{ t('Örnek kayıtlar tesisin kendi kayıtlarına yazılmaz.') }}</strong></p>

    <p v-if="!groups.length" class="hint">{{ t('Birime bağlı arıza kaydı yok.') }}</p>
    <table v-else>
      <thead><tr><th>{{ t('Grup') }}</th><th>{{ t('Arıza') }}</th><th>{{ t('Birim') }}</th><th>{{ t('Diğerlerine göre') }}</th><th>{{ t('Bloklar') }}</th></tr></thead>
      <tbody>
        <tr v-for="g in groups" :key="g.key" :aria-selected="picked === g.key" @click="picked = picked === g.key ? null : g.key">
          <td><button type="button" class="link">{{ groupName(g) }}</button></td>
          <td>{{ g.items.length }}<span v-if="g.items.some((f) => f.critical)" class="crit" :title="t('Kritik olay var')"> !</span></td>
          <td>{{ g.units }} / {{ g.population }}</td>
          <td :data-strong="g.concentrated || undefined">{{ lift(g) }}</td>
          <td>{{ g.blocks.join(', ') }}<span v-if="g.oneBlock" class="site" :title="t('Partiler bloklara kurulum sırasıyla dağılır; tek bloktaki yığılma soğutma ya da besleme gibi bir saha nedeninden de gelebilir.')"> ◇</span></td>
        </tr>
      </tbody>
    </table>

    <div v-if="group" class="steps">
      <p class="lead">
        <strong>{{ groupName(group) }}</strong> ·
        <template v-if="group.concentrated && !group.oneBlock">{{ t('Arıza bu grupta diğerlerinden belirgin biçimde sık ve birden çok blokta: kök partide ya da revizyonda olabilir.') }}</template>
        <template v-else-if="group.oneBlock">{{ t('Arızalar tek blokta: önce saha nedenini (soğutma, besleme) eleyin.') }}</template>
        <template v-else>{{ t('Belirgin bir yığılma yok; birimleri tek tek inceleyin.') }}</template>
      </p>
      <div class="process">
        <strong>{{ t('Üretim süreci') }}</strong>
        <p v-if="!process" class="hint">{{ t('Soy ağacı yüklenince arızalı birimlerin geçtiği istasyonlar ve ölçülen değerler partinin geri kalanıyla burada karşılaştırılır.') }}</p>
        <p v-else-if="!process.faultyCovered" class="hint">{{ t('Arızalı birimlerin soy ağacında kaydı yok.') }}</p>
        <template v-else>
          <p class="hint">{{ t('{f} arızalı birim ve gruptaki toplam {n} birimin soy ağacı var.', { f: process.faultyCovered, n: process.covered }) }}</p>
          <ul v-if="standing.length || apart.length" class="found">
            <li v-for="row in standing" :key="`${row.step}|${row.station}`">{{ t('{f} arızalı birimin {a} tanesi {step} işleminde {station} istasyonundan geçmiş; bu istasyonda arıza payı adımın genelinin ×{l} katı.', { f: process.faultyCovered, a: row.faulty, step: row.step, station: row.station, l: number(row.lift ?? 0, 1) }) }}</li>
            <li v-for="row in apart" :key="`${row.step}|${row.param}`">{{ t('{step} · {param}: arızalılarda {f}, diğerlerinde {o}; aralıklar örtüşmüyor.', { step: row.step, param: row.param, f: rangeText(row.faulty), o: rangeText(row.others) }) }}</li>
          </ul>
          <p v-else class="hint">{{ t('Arızalı birimlerde öne çıkan ortak bir istasyon ya da değer aralığı yok.') }}</p>
          <details><summary>{{ t('İstasyon dökümü') }}</summary>
            <table class="small-table">
              <thead><tr><th>{{ t('İşlem') }}</th><th>{{ t('İstasyon') }}</th><th>{{ t('Birim') }}</th><th>{{ t('Arızalı') }}</th></tr></thead>
              <tbody><tr v-for="row in process.stations" :key="`${row.step}|${row.station}`" :data-strong="row.stands || undefined"><td>{{ row.step }}</td><td>{{ row.station }}</td><td>{{ row.units }}</td><td>{{ row.faulty }}</td></tr></tbody>
            </table>
          </details>
        </template>
      </div>
      <label>{{ t('Not') }}<input v-model="note" :placeholder="t('ör. tedarikçiye bildirildi, 8D açıldı')"></label>
      <ul>
        <li v-for="step in (['hold', 'inspect', 'quarantine'] as ContainmentStep[])" :key="step" :data-suggested="suggested.includes(step) || undefined">
          <div><strong>{{ stepName(step) }} <span v-if="suggested.includes(step)" class="tag" :title="t('önerilen')" :aria-label="t('önerilen')">●</span></strong><small>{{ stepWhat(step) }}</small></div>
          <button type="button" :disabled="openFor.some((e) => e.step === step)" @click="open(step)">
            {{ openFor.some((e) => e.step === step) ? t('Açık') : t('Not aç') }}</button>
        </li>
      </ul>
    </div>

    <template v-if="notes.length">
      <h4>{{ t('Sınırlama notları') }}</h4>
      <ul class="notes">
        <li v-for="entry in notes" :key="entry.id" :data-closed="!!entry.closed || undefined">
          <div>
            <strong>{{ stepName(entry.step) }} · {{ groupName(entry) }}</strong>
            <small>{{ t('{n} birim', { n: entry.units.length }) }} · {{ t(entry.who) }} · {{ when(entry.at) }}<template v-if="entry.note"> · {{ entry.note }}</template></small>
            <small v-if="entry.closed">{{ t('Kapatıldı: {by}, {at}', { by: t(entry.closed.by), at: when(entry.closed.at) }) }}<template v-if="entry.closed.note"> · {{ entry.closed.note }}</template></small>
            <details><summary>{{ t('Birimler') }}</summary><p class="units">{{ entry.units.join(', ') }}</p></details>
          </div>
          <div v-if="!entry.closed" class="close">
            <input v-model="closeNote[entry.id]" :placeholder="t('Sonuç')" :aria-label="t('Sonuç')">
            <button type="button" @click="close(entry.id)">{{ t('Kapat') }}</button>
          </div>
        </li>
      </ul>
    </template>
  </section>
</template>

<style scoped>
.root header { display:flex; flex-wrap:wrap; gap:10px; align-items:center; }
.modes { display:inline-flex; min-width:0; padding:0; border:1px solid var(--line, #e2e6ea); border-radius:5px; overflow:hidden; }
.modes button { padding:2px 8px; border:0; border-radius:0; background:transparent; font-size:var(--text-xs, 11.5px); }
.modes button + button { border-left:1px solid var(--line, #e2e6ea); }
.modes button[aria-pressed=true] { background:var(--tint, #edf3fd); color:var(--accent, #257de0); font-weight:600; }
.demo { display:inline-flex; gap:4px; align-items:center; margin-left:auto; font-size:var(--text-xs, 11.5px); }
.demo input { width:auto; }
.hint { margin:0; color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); }
table { width:100%; border-collapse:collapse; font-size:var(--text-sm, 12.5px); font-variant-numeric:tabular-nums; }
th, td { padding:4px 10px 4px 0; text-align:left; border-bottom:1px solid var(--line, #e2e6ea); }
th { color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); font-weight:600; }
tbody tr { cursor:pointer; }
tbody tr[aria-selected=true] { background:var(--tint, #edf3fd); }
td[data-strong] { color:#b45309; font-weight:650; }
.link { padding:0; border:0; background:none; color:inherit; font:inherit; text-align:left; }
.crit { color:#dc2626; font-weight:700; }
.site { color:var(--dim, #5f6b78); cursor:help; }
.steps { display:grid; gap:8px; padding:10px; border:1px solid var(--line, #e2e6ea); border-radius:var(--radius, 6px); }
.lead { margin:0; font-size:var(--text-sm, 12.5px); }
.steps ul, .notes { display:grid; gap:6px; margin:0; padding:0; list-style:none; }
.steps li, .notes li { display:flex; gap:10px; align-items:center; justify-content:space-between; padding:6px 10px; border:1px solid var(--line, #e2e6ea); border-radius:6px; font-size:var(--text-sm, 12.5px); }
.steps li[data-suggested] { --tone:var(--amber); border-color:color-mix(in srgb, var(--tone) 45%, var(--line, #e2e6ea)); background:color-mix(in srgb, var(--tone) 9%, var(--panel, #fff)); }
.steps li div, .notes li > div:first-child { display:grid; gap:2px; }
.steps small, .notes small { color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); }
.tag { color:#d97706; font-size:8px; vertical-align:middle; cursor:help; }
.notes li[data-closed] { opacity:.7; }
.units { margin:4px 0 0; font-size:var(--text-xs, 11.5px); word-break:break-word; }
.close { display:flex; gap:6px; align-items:center; }
.close input { width:140px; }
h4 { margin:4px 0 0; font-size:var(--text-sm, 12.5px); }
.process { display:grid; gap:4px; padding:8px 10px; border-radius:6px; background:var(--soft, #f6f8fa); font-size:var(--text-sm, 12.5px); }
.found { margin:0; padding-left:18px; color:#92400e; font-size:var(--text-sm, 12.5px); }
.small-table tbody tr { cursor:default; }
.small-table tr[data-strong] td { color:#b45309; font-weight:650; }
</style>

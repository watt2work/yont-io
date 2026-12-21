<script setup lang="ts">
import { computed, ref, shallowRef, watch } from 'vue'
import { number } from '../format'
import Icon from '../Icon.vue'
import { language, t } from '../i18n'
import type { Plant } from '../layers/1-equipment'
import { B04_DUTY, B04_NEAR_DUTY, CASE_IDS, caseMonth, caseTime, type CaseId, type CasePerformance, type CaseResult, casePerformance, runCase } from '../layers/3-calc'
import LineChart from '../layers/3-calc/LineChart.vue'
import {
  actionText, batchConditionText, fireConditionText, fireHealthyText, leadText, secondsText, caseAdvice, caseCard, caseQuestion, monthsText, caseReport, caseTitle, caseView, checkText, warnText, conditionText, libraryCard, minutesText, peakText, placeText, signalText, valueText,
} from './case-cards'
import { restore, save } from './storage'

// Operator cases: each one a question a shift would ask, run on the twin's model of the user's plant. The page shows
// why the alarm matters, the evidence with its ids, the checks made on it and the advice, then the team's decision,
// and last the case's library card with the performance measured on the twin and the report to download.
// The advice comes from rules for now; a local language model writes it once one is connected, citing the same ids.
const props = defineProps<{ plant: Plant; operator: string }>()
const emit = defineEmits<{ open: [result: CaseResult] }>()
const picked = defineModel<CaseId>('picked', { default: 'B01' })

// One run per plant and case; a run takes a fraction of a second. The performance belongs to the run and goes with it.
const result = shallowRef<CaseResult | null>(null)
const performance = shallowRef<CasePerformance | null>(null)
watch([() => props.plant, picked], () => { result.value = runCase(picked.value, props.plant); performance.value = null }, { immediate: true, deep: true })

const view = computed(() => (result.value ? caseView(language.value, result.value) : null))
const advice = computed(() => (result.value ? caseAdvice(language.value, result.value) : null))
const card = computed(() => (result.value ? caseCard(language.value, result.value) : null))
// The charts share the case's time axis: minutes from the start, a tick every quarter hour, read as the case's clock;
// a case read over months (B07) ticks every quarter year and reads as months.
const axis = computed(() => {
  const now = result.value
  if (!now) return null
  const months = now.trace.unit === 'month'
  const xs = months ? now.trace.tS : now.trace.tS.map((s) => s / 60)
  const last = xs[xs.length - 1]
  const every = months ? 3 : last > 720 ? 180 : last > 120 ? 30 : 15
  const label = months ? (x: number) => caseMonth(x) : (m: number) => caseTime(now, m * 60)
  return { xs, label, ticks: [0, ...Array.from({ length: Math.floor(last / every) }, (_, i) => (i + 1) * every)].filter((m) => m <= last) }
})
const hover = ref<number | null>(null)

// The performance takes a second or two of runs, so it is measured when asked for, after the button shows it is busy.
const measuring = ref(false)
function measure() {
  measuring.value = true
  window.setTimeout(() => { if (result.value) performance.value = casePerformance(result.value.id, props.plant); measuring.value = false }, 30)
}
function download(name: string, text: string, type: string) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([text], { type }))
  link.download = name
  link.click()
  URL.revokeObjectURL(link.href)
}
const report = (lang: 'tr' | 'en') => result.value && download(`${result.value.id}-${lang}.md`, caseReport(lang, result.value, performance.value), 'text/markdown')
const exportCard = () => result.value && download(`${result.value.id}-card.json`, `${JSON.stringify(libraryCard(result.value), null, 2)}\n`, 'application/json')

// The team's decision on the advice, kept in this browser with who decided and when.
type Decision = { verdict: 'accepted' | 'rejected'; by: string; at: string }
const decisions = ref<Record<string, Decision>>(restore('case-decisions', {}))
watch(decisions, (value) => save('case-decisions', value), { deep: true })
const decision = computed(() => decisions.value[picked.value] ?? null)
function decide(verdict: Decision['verdict']) {
  decisions.value = { ...decisions.value, [picked.value]: { verdict, by: props.operator.trim() || t('Operatör'), at: new Date().toISOString() } }
}
function undo() {
  const { [picked.value]: _, ...rest } = decisions.value
  decisions.value = rest
}
const when = (iso: string) => new Date(iso).toLocaleString(language.value === 'en' ? 'en-GB' : 'tr-TR', { dateStyle: 'short', timeStyle: 'short' })
</script>

<template>
  <section class="layer cases">
    <header class="layer-head">
      <h2>{{ t('İşletme vakaları') }}</h2>
      <p>{{ t('Her vaka ikizin modelinde koşulur: tesis sağlıklı başlar, bir arıza ortaya çıkar ve izleme sisteminin göreceği ölçümlerden bir karar paketi çıkar. Öneri şimdilik kurallardan gelir; kararı ekip verir.') }}</p>
    </header>
    <div class="cases-grid">
      <nav class="case-list" :aria-label="t('Vakalar')">
        <button v-for="id in CASE_IDS" :key="id" type="button" :aria-current="picked === id ? 'true' : undefined" @click="picked = id">
          <strong>{{ id }} · {{ caseTitle(language, id) }}</strong><span>{{ caseQuestion(language, id) }}</span>
        </button>
      </nav>
      <article v-if="result && view && axis && advice && card" class="case">
        <header class="case-head">
          <p class="eyebrow">{{ result.id }} · {{ placeText(language, result.place) }} · {{ t('Sentetik vaka, ikizin modeli') }}</p>
          <h3>{{ caseQuestion(language, result.id) }}</h3>
          <p>{{ view.text }}</p>
          <div class="case-actions">
            <button type="button" class="primary" @click="emit('open', result)"><Icon name="xray"/>{{ t('İkizde aç') }}</button>
          </div>
        </header>

        <section class="case-step">
          <h4><span>1</span>{{ t('Neden bu alarmı inceliyoruz?') }}</h4>
          <dl class="case-stats">
            <div v-for="stat in view.stats" :key="stat.label"><dt>{{ stat.label }}</dt><dd>{{ stat.value }} <small v-if="stat.unit">{{ stat.unit }}</small></dd><span class="refs">{{ stat.refs }}</span></div>
          </dl>
          <LineChart v-for="chart in view.charts" :key="chart.title" v-model:hover="hover" :title="chart.title" :unit="chart.unit" :xs="axis.xs" :series="chart.series" :min="chart.min" :max="chart.max"
            :x-ticks="axis.ticks" :x-label="axis.label" :refs="chart.refs" :y-step="chart.step" :tick-digits="chart.step < 1 ? 1 : 0" :digits="chart.digits ?? 1"/>
        </section>

        <section class="case-step">
          <h4><span>2</span>{{ t('Nasıl inceliyoruz?') }}</h4>
          <div class="table-wrap">
            <table class="readings">
              <caption class="sr-only">{{ t('Ölçüm paketi') }}</caption>
              <thead><tr><th>ID</th><th>{{ result.trace.unit === 'month' ? t('Ay') : t('Saat') }}</th><th>{{ t('Ölçüm') }}</th><th>{{ t('Yer') }}</th><th class="num">{{ t('Değer') }}</th><th>{{ t('Kalite') }}</th></tr></thead>
              <tbody>
                <tr v-for="reading in result.readings" :key="reading.id">
                  <td><code>{{ reading.id }}</code></td><td>{{ caseTime(result, reading.tS) }}</td><td>{{ signalText(language, reading.signal) }}</td><td>{{ placeText(language, reading.at) }}</td>
                  <td class="num">{{ valueText(language, reading) }}</td><td><span class="quality" :title="t('Ölçüm kalitesi iyi')">{{ reading.quality === 'good' ? t('iyi') : reading.quality }}</span></td>
                </tr>
              </tbody>
            </table>
          </div>
          <ul class="checks">
            <li v-for="check in result.checks" :key="check.kind" :data-holds="check.holds">
              <strong>{{ checkText(language, check, result.id).q }}</strong><span>{{ checkText(language, check, result.id).a }}</span>
              <span class="refs">{{ check.refs.join(' · ') }}</span>
            </li>
          </ul>
        </section>

        <section class="case-step">
          <h4><span>3</span>{{ t('Ne sonuç çıktı?') }}</h4>
          <div class="advice" :data-level="advice.level ?? 'none'">
            <p class="advice-source"><Icon name="info" :size="14"/>{{ t('Ön değerlendirme · kural tabanlı. SantralPilot AI bağlandığında yerel model aynı ölçüm kimliklerine dayanarak yazar.') }}</p>
            <p>{{ advice.finding }}</p>
            <p class="advice-step"><strong>{{ t('Öneri') }}:</strong> {{ advice.step }}</p>
            <dl class="routing">
              <div><dt>{{ t('İnceleme kuyruğu') }}</dt><dd>{{ advice.queue }}</dd></div>
              <div v-if="advice.notifyShift"><dt>{{ advice.shift.label }}</dt><dd>{{ advice.shift.text }}</dd></div>
            </dl>
          </div>
          <div class="decision">
            <template v-if="decision">
              <p :data-verdict="decision.verdict"><Icon :name="decision.verdict === 'accepted' ? 'check' : 'close'" :size="14"/>
                {{ decision.verdict === 'accepted' ? t('Öneri onaylandı') : t('Öneri reddedildi') }} · {{ decision.by }} · {{ when(decision.at) }}</p>
              <button type="button" class="ghost" @click="undo">{{ t('Kararı geri al') }}</button>
            </template>
            <template v-else>
              <span class="dim">{{ t('Kararı ekip verir:') }}</span>
              <button type="button" class="primary" @click="decide('accepted')">{{ t('Öneriyi onayla') }}</button>
              <button type="button" class="ghost" @click="decide('rejected')">{{ t('Reddet') }}</button>
            </template>
          </div>
        </section>

        <section class="case-step">
          <h4><span>4</span>{{ t('Vaka kartı') }}</h4>
          <p class="dim">{{ t('Vaka kütüphanesine girecek kart: ekipman, belirti, yöntem, test ve değer. Performans ikizin modelinde ölçülür.') }}</p>
          <dl class="card-fields">
            <div><dt>{{ t('Belirti') }}</dt><dd>{{ card.symptom }}</dd></div>
            <div><dt>{{ t('Ekipman') }}</dt><dd>{{ card.component }}</dd></div>
            <div><dt>{{ t('Nerede geçerli') }}</dt><dd>{{ card.applicability }}</dd></div>
            <div><dt>{{ t('Sinyaller') }}</dt><dd><ul class="signal-chips"><li v-for="signal in card.signals" :key="signal">{{ signal }}</li></ul></dd></div>
            <div><dt>{{ t('Yöntem') }}</dt><dd>{{ card.method }}</dd></div>
            <div><dt>{{ t('Test') }}</dt><dd>{{ card.test }}</dd></div>
            <div><dt>{{ t('Yorum') }}</dt><dd>{{ card.interpretation }}</dd></div>
            <div><dt>{{ t('Eksik kanıt') }}</dt><dd>{{ card.gap }}</dd></div>
            <div><dt>{{ t('Ölçülebilecek değer') }}</dt><dd>{{ card.value }}</dd></div>
          </dl>
          <div class="performance">
            <h5>{{ t('İkizde ölçülen performans') }}</h5>
            <template v-if="performance">
              <template v-if="performance.fire">
                <div class="table-wrap">
                  <table class="readings">
                    <caption>{{ t('Vent eden hücre: yangın sistemine göre · yayılma ikizin runaway modelinden') }}</caption>
                    <thead><tr><th>{{ t('Yangın sistemi') }}</th><th class="num">{{ t('Ventten alarma') }}</th><th class="num">{{ t('Runaway’e kalan süre') }}</th><th class="num">{{ t('Bir saatte runaway’deki hücre') }}</th><th class="num">{{ t('Modül / raf') }}</th></tr></thead>
                    <tbody><tr v-for="row in performance.fire.faulty" :key="JSON.stringify(row.condition)"><td>{{ fireConditionText(language, row.condition) }}</td>
                      <td class="num">{{ secondsText(language, row.alarmAfterVentS) }}</td><td class="num">{{ leadText(language, row.leadMin) }}</td><td class="num">{{ row.cells60 }}</td><td class="num">{{ row.modules60 }} / {{ row.racks60 }}</td></tr></tbody>
                  </table>
                </div>
                <div class="table-wrap">
                  <table class="readings">
                    <caption>{{ t('Vent eden hücre yok') }}</caption>
                    <thead><tr><th>{{ t('Koşul') }}</th><th class="num">{{ t('Yanlış acil durum') }}</th><th>{{ t('Öneri') }}</th></tr></thead>
                    <tbody><tr v-for="row in performance.fire.healthy" :key="row.label"><td>{{ fireHealthyText(language, row.label) }}</td><td class="num">{{ row.alarms }}</td><td>{{ actionText(language, row.action) }}</td></tr></tbody>
                  </table>
                </div>
              </template>
              <template v-else-if="performance.batch">
                <div class="table-wrap">
                  <table class="readings">
                    <caption>{{ t('Kusurlu parti: devreye almadan sonra, 18 ay · — : parti işaretlenmedi') }}</caption>
                    <thead><tr><th>{{ t('Koşul') }}</th><th class="num">{{ t('İlk arıza') }}</th><th class="num">{{ t('Parti işaretlendi') }}</th><th class="num">{{ t('O ana kadar arızalı') }}</th><th class="num">{{ t('Aylık kayıp') }}</th><th>{{ t('Öneri') }}</th></tr></thead>
                    <tbody><tr v-for="row in performance.batch.faulty" :key="`${row.condition.defectEtaMonths}/${row.condition.oneBlock}`"><td>{{ batchConditionText(language, row.condition) }}</td>
                      <td class="num">{{ monthsText(language, row.firstMonth) }}</td><td class="num">{{ monthsText(language, row.flagMonth) }}</td><td class="num">{{ t('{n} modül', { n: row.failedAtFlag }) }}</td>
                      <td class="num">{{ number(row.lostMWh, 0) }} MWh</td><td>{{ actionText(language, row.action) }}</td></tr></tbody>
                  </table>
                </div>
                <div class="table-wrap">
                  <table class="readings">
                    <caption>{{ t('Kusurlu parti yok; bir blok daha sıcak çalışıyor') }}</caption>
                    <thead><tr><th>{{ t('Koşul') }}</th><th class="num">{{ t('Süre') }}</th><th class="num">{{ t('En büyük oran farkı') }}</th><th class="num">{{ t('Yanlış parti önerisi') }}</th><th>{{ t('Sondaki öneri') }}</th></tr></thead>
                    <tbody><tr v-for="row in performance.batch.healthy" :key="`${row.condition.warmK}/${row.condition.months}`"><td>{{ batchConditionText(language, row.condition) }}</td>
                      <td class="num">{{ t('{m} ay', { m: row.condition.months }) }}</td><td class="num">{{ number(row.peakLift, 1) }}×</td><td class="num">{{ row.flaggedMonths }}</td><td>{{ actionText(language, row.action) }}</td></tr></tbody>
                  </table>
                </div>
              </template>
              <div v-else-if="result.id === 'B04'" class="table-wrap">
                <table class="readings">
                  <caption>{{ t('Garantinin dışında çalışan tesis (günde {c} çevrim, {t} °C hücre), %100’den tam deşarj: geçen yıla göre', { c: number(B04_DUTY.cyclesPerDay, 1), t: number(B04_DUTY.cellTempC, 0) }) }}</caption>
                  <thead><tr><th>{{ t('Koşul') }}</th><th class="num">{{ t('Enerji düşüşü') }}</th><th class="num">{{ t('Aylık kayıp') }}</th><th>{{ t('Öneri') }}</th></tr></thead>
                  <tbody><tr v-for="row in performance.faulty" :key="row.condition.share"><td>{{ conditionText(language, result.id, row.condition) }}</td><td class="num">%{{ number(row.dropPct ?? 0, 1) }}</td>
                    <td class="num">{{ number(row.lostMWh, 0) }} MWh</td><td>{{ actionText(language, row.action) }}</td></tr></tbody>
                </table>
              </div>
              <div v-else class="table-wrap">
                <table class="readings">
                  <caption>{{ result.id === 'B03' ? t('Zayıf hücreli raf, %90’dan deşarj: deşarj başladıktan sonra') : t('Arızalı koşular: arıza başladıktan sonra') }}<template v-if="result.id === 'B02'"> · {{ t('— : şarj ya da deşarj bitene kadar güç kısılmadı') }}</template><template v-if="result.id === 'B05'"> · {{ t('— : kritik sıcaklığa ulaşılmadı; kayıp 0: bu güçte kısıt yok') }}</template><template v-if="result.id === 'B03'"> · {{ t('— : raf deşarjın sonuna kadar çalıştı') }}</template><template v-if="result.id === 'B08'"> · {{ t('uyarı: günün saati; kayıp: bir ayda fazla tüketim') }}</template></caption>
                  <thead><tr><th>{{ t('Koşul') }}</th><th class="num">{{ t('Uyarı') }}</th><th class="num">{{ t('Kritik') }}</th><th v-if="result.id !== 'B01'" class="num">{{ t('Kayıp enerji') }}</th><th>{{ t('Öneri') }}</th></tr></thead>
                  <tbody><tr v-for="row in performance.faulty" :key="`${row.condition.share}/${row.condition.ambientC}`"><td>{{ conditionText(language, result.id, row.condition) }}</td><td class="num">{{ warnText(language, result.id, row.warnMin) }}</td>
                    <td class="num">{{ minutesText(language, row.criticalMin) }}</td><td v-if="result.id !== 'B01'" class="num">{{ number(row.lostMWh * 1000, 0) }} kWh</td><td>{{ actionText(language, row.action) }}</td></tr></tbody>
                </table>
              </div>
              <div v-if="!performance.batch && !performance.fire" class="table-wrap">
                <table class="readings">
                  <caption>{{ result.id === 'B02' ? t('Bütün soğutma üniteleri çalışırken') : result.id === 'B05' ? t('Bütün PCS fanları çalışırken (45 °C’de PCS’ler birlikte derate eder)') : result.id === 'B08' ? t('Bütün soğutma üniteleri temizken: en büyük fark, bir bloğun soğutma gücü diğerlerine göre') : result.id === 'B03' ? t('Sağlıklı tesis, boşalana kadar deşarj') : result.id === 'B04' ? t('Garanti varsayımına yakın çalışan tesis (günde {c} çevrim, {t} °C hücre)', { c: number(B04_NEAR_DUTY.cyclesPerDay, 1), t: number(B04_NEAR_DUTY.cellTempC, 0) }) : t('Arızasız koşular') }}</caption>
                  <thead><tr><th>{{ t('Koşul') }}</th><th class="num">{{ t('Süre') }}</th><th class="num">{{ result.id === 'B02' ? t('En sıcak hücre') : result.id === 'B04' ? t('Beklenen eğriden fark') : t('En büyük fark') }}</th><th class="num">{{ t('Yanlış alarm') }}</th></tr></thead>
                  <tbody><tr v-for="row in performance.healthy" :key="`${row.condition.share}/${row.condition.ambientC}`"><td>{{ conditionText(language, result.id, row.condition) }}</td><td class="num">{{ t('{h} sa', { h: number(row.hours, 1) }) }}</td>
                    <td class="num">{{ peakText(language, row) }}</td><td class="num">{{ row.alarms }}</td></tr></tbody>
                </table>
              </div>
            </template>
            <button v-else type="button" class="ghost" :disabled="measuring" @click="measure">{{ measuring ? t('Ölçülüyor…') : t('Performansı ikizde ölç') }}</button>
          </div>
          <div class="case-downloads">
            <button type="button" class="ghost" @click="report('tr')">{{ t('Raporu indir (Türkçe)') }}</button>
            <button type="button" class="ghost" @click="report('en')">{{ t('Raporu indir (İngilizce)') }}</button>
            <button type="button" class="ghost" @click="exportCard">{{ t('Kartı indir (JSON)') }}</button>
          </div>
        </section>
      </article>
    </div>
  </section>
</template>

<style scoped>
.cases-grid { display: grid; grid-template-columns: 250px minmax(0, 1fr); gap: 14px; align-items: start; }
.case-list { display: grid; gap: 8px; }
.case-list button { display: grid; gap: 3px; padding: 10px 12px; border: 1px solid var(--line); border-radius: var(--radius); background: var(--panel); text-align: left; cursor: pointer; box-shadow: var(--shadow); }
.case-list button:hover { background: var(--hover); }
.case-list button[aria-current] { border-color: var(--accent); background: var(--tint); }
.case-list strong { font-size: var(--text-md); }
.case-list span { color: var(--dim); font-size: var(--text-sm); line-height: 1.4; }
.case { --series-1: #257de0; --series-2: #f47230; --series-3: #00b894; display: grid; gap: 14px; }
.case-head, .case-step { padding: 14px 16px; border: 1px solid var(--line); border-radius: var(--radius); background: var(--panel); box-shadow: var(--shadow); }
.case-head h3 { margin: 2px 0 6px; font-size: 19px; letter-spacing: -.01em; }
.case-head p { max-width: 80ch; margin: 0; color: var(--dim); font-size: var(--text-md); line-height: 1.5; }
.case-head .eyebrow { color: var(--faint); font-size: var(--text-xs); font-weight: 600; letter-spacing: .02em; }
.case-actions { margin-top: 12px; }
.case-actions .primary { display: inline-flex; align-items: center; gap: 7px; }
.case-step { display: grid; gap: 12px; }
.case-step h4 { display: flex; align-items: center; gap: 8px; margin: 0; font-size: var(--text-md); }
.case-step h4 span { display: grid; place-items: center; width: 22px; height: 22px; border-radius: 50%; background: var(--tint); color: var(--accent); font-size: var(--text-xs); }
.case-stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 10px; margin: 0; }
.case-stats > div { display: grid; gap: 2px; padding: 10px 12px; border: 1px solid var(--line); border-radius: 8px; }
.case-stats dt { color: var(--dim); font-size: var(--text-sm); }
.case-stats dd { margin: 0; font-size: 21px; font-weight: 650; font-variant-numeric: tabular-nums; }
.case-stats small { color: var(--dim); font-size: var(--text-sm); font-weight: 500; }
.refs { color: var(--faint); font-family: ui-monospace, "Cascadia Mono", monospace; font-size: var(--text-xs); }
.table-wrap { overflow-x: auto; }
.readings { width: 100%; border-collapse: collapse; font-size: var(--text-sm); }
.readings th { padding: 6px 8px; border-bottom: 1px solid var(--line-strong); color: var(--dim); font-weight: 600; text-align: left; white-space: nowrap; }
.readings td { padding: 6px 8px; border-bottom: 1px solid var(--line); }
.readings .num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.readings code { color: var(--accent); font-weight: 600; }
.quality { color: var(--success); font-size: var(--text-xs); font-weight: 600; }
.checks { display: grid; gap: 8px; margin: 0; padding: 0; list-style: none; }
.checks li { display: grid; gap: 2px; padding: 8px 12px; border-left: 3px solid var(--line-strong); background: var(--hover); border-radius: 0 6px 6px 0; font-size: var(--text-sm); }
.checks li[data-holds=true] { border-left-color: var(--amber); }
.checks span { color: var(--dim); line-height: 1.45; }
.advice { display: grid; gap: 8px; padding: 12px 14px; border: 1px solid var(--line); border-left: 4px solid var(--accent); border-radius: 8px; font-size: var(--text-md); line-height: 1.5; }
.advice[data-level=critical] { border-left-color: var(--danger); }
.advice[data-level=warning] { border-left-color: var(--amber); }
.advice p { margin: 0; }
.advice-source { display: flex; align-items: center; gap: 6px; color: var(--faint); font-size: var(--text-xs); }
.routing { display: flex; flex-wrap: wrap; gap: 6px 24px; margin: 4px 0 0; font-size: var(--text-sm); }
.routing dt { color: var(--faint); font-size: var(--text-xs); }
.routing dd { margin: 0; font-weight: 600; }
.decision { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.decision p { display: inline-flex; align-items: center; gap: 6px; margin: 0; font-size: var(--text-sm); font-weight: 600; }
.decision p[data-verdict=accepted] { color: var(--success); }
.decision p[data-verdict=rejected] { color: var(--danger); }
.card-fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 260px), 1fr)); gap: 10px 18px; margin: 0; }
.card-fields > div { padding-left: 10px; border-left: 2px solid var(--line); }
.card-fields dt { color: var(--faint); font-size: var(--text-xs); font-weight: 600; }
.card-fields dd { margin: 2px 0 0; font-size: var(--text-sm); line-height: 1.5; }
.signal-chips { display: flex; flex-wrap: wrap; gap: 5px; margin: 0; padding: 0; list-style: none; }
.signal-chips li { padding: 2px 7px; border: 1px solid var(--line); border-radius: 5px; font-size: var(--text-xs); }
.performance { display: grid; gap: 8px; justify-items: start; }
.performance h5 { margin: 0; font-size: var(--text-sm); }
.performance .table-wrap { width: 100%; }
.readings caption { padding-bottom: 4px; color: var(--dim); font-size: var(--text-xs); text-align: left; }
.case-downloads { display: flex; flex-wrap: wrap; gap: 8px; }
@media (max-width: 900px) { .cases-grid { grid-template-columns: 1fr; } }
</style>

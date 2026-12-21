<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { energy, number } from '../format'
import { t } from '../i18n'
import Icon from '../Icon.vue'
import { type Plant, ratings, templateById } from '../layers/1-equipment'
import { EMS_PRESETS, emsPreset } from '../layers/3-calc'
import EmsPanel from '../layers/3-calc/EmsPanel.vue'
import { FIELD_DAY } from './field-day'
import ModeFigure from './ModeFigure.vue'
import { CHAPTER_TITLE, CHAPTERS, coupling, EMS_TOUR, FIELD_GAP, SCALE_STOPS, SENSOR_STORIES, SOLUTIONS, STEPS, TOUR_SOLUTIONS, whatIf } from './presentation'

// The presentation tour. Everything is told on the main stage, where people look: the step's title and sentence sit
// on the stage itself, over the 3D scene where the scene is the subject or as a full stage of its own where it is
// not. A slim bar along the bottom carries only the controls.
const props = defineProps<{ index: number; plant: Plant; own: Plant; blocks: number; curtain?: boolean }>()
const emit = defineEmits<{ phase: [value: number]; go: [index: number]; close: [] }>()

const step = computed(() => STEPS[props.index])
const chapterNo = computed(() => CHAPTERS.indexOf(step.value.chapter))
const firstOf = (chapter: number) => STEPS.findIndex((item) => item.chapter === CHAPTERS[chapter])
const last = computed(() => props.index === STEPS.length - 1)
const shownMWh = computed(() => ratings(props.plant).plantMWh)
/** Energy as a headline: a large site to two figures (400 MWh, not 401 MWh), a small one to three. */
function headline(mwh: number) {
  const v = Number(mwh.toPrecision(mwh >= 100 ? 2 : 3))
  return v < 1 ? `${number(v * 1000, 0)} kWh` : `${number(v, v >= 100 ? 0 : 1)} MWh`
}
const title = computed(() => t(step.value.title, { e: headline(shownMWh.value) }))
/** Chapters drawn over the 3D scene; the others cover it with a stage of their own. */
const SCENE = ['scale', 'xray', 'drill', 'scada']
const onScene = computed(() => SCENE.includes(step.value.chapter))

// Beats: the stops inside a step. Arrows, the buttons and auto-play move through them before the next step. The tour
// starts playing on its own, so its opening is not lost while the presenter finds the controls.
const auto = ref(true)
const phase = ref(0)
const beats = computed(() => step.value.beats ?? [{}])
// A stop may set its own time: the ones passed through on the way are short, the one to read is long.
const stepMs = computed(() => beats.value[phase.value]?.ms ?? (beats.value.length > 1 ? (step.value.chapter === 'modes' ? 7000 : 5000) : 11000))
function focus(n: number) {
  phase.value = n
  emit('phase', n)
}
watch(() => props.index, () => focus(0), { flush: 'sync' })
let timer = 0
watch([() => props.index, auto, phase], () => {
  clearTimeout(timer)
  if (!auto.value || (last.value && phase.value + 1 >= beats.value.length)) return
  timer = window.setTimeout(() => {
    if (phase.value + 1 < beats.value.length) focus(phase.value + 1)
    else emit('go', props.index + 1)
  }, stepMs.value)
}, { immediate: true })
function navigate(direction: 1 | -1) {
  auto.value = false
  const target = phase.value + direction
  if (target >= 0 && target < beats.value.length) focus(target)
  else if (STEPS[props.index + direction]) emit('go', props.index + direction)
}
function onKey(event: KeyboardEvent) {
  if ((event.target as HTMLElement)?.closest('input, select, textarea')) return
  if (event.key === 'ArrowRight') navigate(1)
  else if (event.key === 'ArrowLeft') navigate(-1)
  else if (event.key === 'Escape') emit('close')
}
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => { clearTimeout(timer); window.removeEventListener('keydown', onKey) })

// ——— Scale: a bar that fills as the plant grows, on a logarithmic energy axis from 100 kWh to 1 GWh. ———
const along = (mwh: number) => Math.min(100, Math.max(0, ((Math.log10(mwh) + 1) / 4) * 100))
const stops = SCALE_STOPS.map((id) => ({ id, mwh: ratings(templateById(id)!.make()).plantMWh }))
const SCALE_NAME: Record<string, string> = { 'cabinet-215': 'Tek kabin', 'air-20ft-ci': 'Sanayi tesisi', 'utility-200': 'Şebeke ölçekli saha' }

// ——— Solutions, and the EMS page's presets behind them ———
const shownSolutions = TOUR_SOLUTIONS.map((id) => SOLUTIONS.find((item) => item.id === id)!)
const solution = computed(() => shownSolutions[Math.min(phase.value, shownSolutions.length - 1)])
const presetNo = computed(() => Math.min(phase.value, EMS_TOUR.length - 1))
const emsSettings = computed(() => emsPreset(EMS_TOUR[presetNo.value], ratings(props.plant).plantMW))

// ——— Measured and worked out: the rack at the end of the x-ray, the transformer on its own step. ———
const sensors = computed(() => SENSOR_STORIES[step.value.chapter === 'xray' ? 0 : 1])

// ——— Coupling: the same afternoon with and without block 1's cooling; the simulation waits a moment so the stage paints first. ———
const couple = shallowRef<ReturnType<typeof coupling> | null>(null)
watch(() => step.value.chapter, (chapter) => {
  if (chapter !== 'coupling' || couple.value) return
  window.setTimeout(() => { couple.value = coupling() }, 60)
}, { immediate: true })
const affected = computed(() => {
  const c = couple.value
  if (!c) return []
  return [
    { icon: 'shield', sys: 'BMS', what: t('Akımı kısar'), value: t('{c} °C üstünde', { c: c.chargeDerateC }) },
    { icon: 'flow', sys: 'PCS', what: t('İstenen gücü veremez'), value: t('{m} dk boyunca', { m: number(c.fault.limitedMin, 0) }) },
    { icon: 'sliders', sys: 'EMS', what: t('Planı eksik kalır'), value: t('Şarjda {e} eksik', { e: energy(Math.max(0, c.ok.chargedMWh - c.fault.chargedMWh), 2) }) },
  ] as const
})

// ——— What-if: a larger converter tried on the plant. ———
const CHECK_LABEL: Record<string, string> = {
  'dc-window': 'DC gerilim aralığı', 'c-rate': 'Hücre C-oranı', transformer: 'Trafo gücü', 'lv-match': 'AG gerilimi uyumu', 'hv-level': 'OG seviyesi',
}
const what = computed(() => (step.value.chapter === 'whatif' ? whatIf(props.plant) : null))
function checkDetail(key: string, d: Record<string, number>) {
  if (key === 'dc-window') return t('Raf {a}–{b} V · PCS {c}–{d} V', { a: number(d.rackMin, 0), b: number(d.rackMax, 0), c: number(d.pcsMin, 0), d: number(d.pcsMax, 0) })
  if (key === 'c-rate') return t('{c} C · hücre sınırı {m} C', { c: number(d.cRate, 2), m: number(d.maxC, 2) })
  if (key === 'transformer') return t('Gereken {n} kVA · trafo {h} kVA', { n: number(d.need, 0), h: number(d.have, 0) })
  if (key === 'lv-match') return t('Trafo AG {a} V · PCS AC {b} V', { a: number(d.trafoLV, 0), b: number(d.pcsAC, 0) })
  return t('{v} kV', { v: number(d.hv, 1) })
}
const failing = computed(() => what.value?.after.filter((check) => !check.ok) ?? [])

// ——— Field: a saved day of the demo plant against the model, beside the SCADA room. ———
const field = FIELD_DAY
const X0 = 64, X1 = 790, SOC_TOP = 30, SOC_BOTTOM = 190, P_MID = 286, P_HALF = 44
const xOf = (tS: number) => X0 + (tS / 86400) * (X1 - X0)
const chart = (() => {
  const rows = field.rows
  const ySoc = (soc: number) => SOC_BOTTOM - (soc / 100) * (SOC_BOTTOM - SOC_TOP)
  const top = Math.max(...rows.map((row) => Math.abs(row.powerMW)), .1)
  const yP = (mw: number) => P_MID - (mw / top) * P_HALF
  const line = (key: 'field' | 'model') => {
    let d = '', open = false
    for (const row of rows) {
      const v = row[key]
      if (v === null) { open = false; continue }
      d += `${open ? 'L' : 'M'}${xOf(row.tS).toFixed(1)} ${ySoc(v).toFixed(1)}`
      open = true
    }
    return d
  }
  const area = `M${X0} ${P_MID}` + rows.map((row) => `L${xOf(row.tS).toFixed(1)} ${yP(row.powerMW).toFixed(1)}`).join('') + `L${X1} ${P_MID}Z`
  return { field: line('field'), model: line('model'), area, top, ySoc }
})()
</script>

<template>
  <!-- ——— Over the scene ——— -->
  <div v-if="step.chapter === 'scale'" class="over at-top">
    <div class="scale-bar">
      <div class="scale-now"><strong>{{ headline(shownMWh) }}</strong><span>{{ t(SCALE_NAME[step.plant] ?? '') }}</span></div>
      <div class="scale-track">
        <i class="scale-fill" :style="{ width: along(shownMWh) + '%' }"/>
        <span v-for="stop in stops" :key="stop.id" class="scale-stop" :style="{ left: along(stop.mwh) + '%' }" :data-on="stop.mwh <= shownMWh * 1.01 || undefined">
          <b>{{ headline(stop.mwh) }}</b>
        </span>
      </div>
      <div class="scale-ticks"><span>100 kWh</span><span>1 MWh</span><span>10 MWh</span><span>100 MWh</span><span>1 GWh</span></div>
      <p :key="index" class="scale-text">{{ t(step.text) }}</p>
    </div>
  </div>

  <header v-if="onScene && step.chapter !== 'scale'" :key="'h' + index" class="over at-head">
    <div class="head-card">
      <small>{{ t(CHAPTER_TITLE[step.chapter]) }}</small>
      <h2>{{ title }}</h2>
      <p>{{ t(step.text) }}</p>
    </div>
    <div v-if="step.chapter === 'xray' && beats[phase]?.heat" class="sensor-panel">
      <div data-kind="measured">
        <h4><Icon name="check" :size="18"/>{{ t('Sensör ölçer') }}</h4>
        <ul><li v-for="item in sensors.measured" :key="item">{{ t(item) }}</li></ul>
      </div>
      <div data-kind="virtual">
        <h4><Icon name="calc" :size="18"/>{{ t('Model hesaplar (sanal sensör)') }}</h4>
        <ul><li v-for="item in sensors.virtual" :key="item">{{ t(item) }}</li></ul>
      </div>
      <p>{{ t('Sanal sensörün doğruluğu bağımsız saha ölçümleriyle kontrol edilir.') }}</p>
    </div>
  </header>

  <div v-if="step.chapter === 'drill'" class="over at-right">
    <div :key="step.chapter" class="sensor-panel">
      <div data-kind="measured">
        <h4><Icon name="check" :size="18"/>{{ t('Sensör ölçer') }}</h4>
        <ul><li v-for="item in sensors.measured" :key="item">{{ t(item) }}</li></ul>
      </div>
      <div data-kind="virtual">
        <h4><Icon name="calc" :size="18"/>{{ t('Model hesaplar (sanal sensör)') }}</h4>
        <ul><li v-for="item in sensors.virtual" :key="item">{{ t(item) }}</li></ul>
      </div>
      <p>{{ t('Sanal sensörün doğruluğu bağımsız saha ölçümleriyle kontrol edilir.') }}</p>
    </div>
  </div>

  <div v-if="step.chapter === 'scada'" class="over at-chart">
    <figure class="chart">
      <figcaption>
        <b>{{ t('Bir gün, 5 dakikalık SCADA kaydı') }}</b>
        <span><i class="k-field"/>{{ t('Saha (BMS’in bildirdiği doluluk)') }}</span>
        <span><i class="k-model"/>{{ t('İkiz (hücreler yeni olsaydı)') }}</span>
      </figcaption>
      <svg viewBox="0 0 800 360" role="img" :aria-label="t('Sahadan gelen doluluk ve ikizin hesabı')">
        <title>{{ t('Sahadan gelen doluluk ve ikizin hesabı') }}</title>
        <text class="axis-name" x="0" y="18">{{ t('Doluluk (SOC, %)') }}</text>
        <g v-for="tick in [0, 25, 50, 75, 100]" :key="'s' + tick">
          <path :d="`M${X0} ${chart.ySoc(tick)}H${X1}`" class="grid"/>
          <text x="56" :y="chart.ySoc(tick) + 4" text-anchor="end">{{ tick }}</text>
        </g>
        <rect :x="xOf(FIELD_GAP.fromH * 3600)" :y="SOC_TOP" :width="xOf(FIELD_GAP.toH * 3600) - xOf(FIELD_GAP.fromH * 3600)" :height="SOC_BOTTOM - SOC_TOP" class="gap"/>
        <text :x="xOf(FIELD_GAP.toH * 3600) + 6" :y="SOC_TOP + 12" class="gap-label">{{ t('İletişim kesintisi, veri yok') }}</text>
        <path :d="chart.model" class="model"/>
        <path :d="chart.field" class="meas"/>
        <text class="axis-name" x="0" :y="P_MID - P_HALF - 8">{{ t('Güç (MW) · üstte deşarj, altta şarj') }}</text>
        <path :d="`M${X0} ${P_MID}H${X1}`" class="grid"/>
        <path :d="chart.area" class="power"/>
        <text x="56" :y="P_MID - P_HALF + 4" text-anchor="end">{{ number(chart.top, 0) }}</text>
        <text x="56" :y="P_MID + P_HALF + 4" text-anchor="end">−{{ number(chart.top, 0) }}</text>
        <text v-for="h in [0, 3, 6, 9, 12, 15, 18, 21, 24]" :key="'h' + h" :x="xOf(h * 3600)" y="356" text-anchor="middle">{{ String(h).padStart(2, '0') }}:00</text>
      </svg>
    </figure>
  </div>

  <!-- ——— Full stages ——— -->
  <div v-if="step.chapter === 'modes'" class="stage dark">
    <small class="eyebrow">{{ title }}</small>
    <div :key="solution.id" class="mode-scene">
      <ModeFigure :mode="solution.id"/>
      <h2>{{ t(solution.label) }}</h2>
      <p class="mode-does">{{ t(solution.does) }}</p>
      <div class="features"><b v-for="name in solution.functions" :key="name">{{ name }}</b></div>
    </div>
    <ol class="mode-strip">
      <li v-for="(item, i) in shownSolutions" :key="item.id">
        <button type="button" :aria-current="i === phase || undefined" :data-done="i < phase || undefined" @click="auto = false; focus(i)">{{ t(item.label) }}</button>
      </li>
    </ol>
  </div>

  <div v-if="step.chapter === 'ems'" class="stage light">
    <header class="stage-head"><small>{{ t(CHAPTER_TITLE[step.chapter]) }}</small><h2>{{ title }}</h2><p>{{ t(step.text) }}</p></header>
    <div class="shot" :data-preset="EMS_PRESETS.indexOf(EMS_TOUR[presetNo]) + 1">
      <div class="shot-bar"><i/><i/><i/><span>{{ t('BESS ikizi · Hesaplar · EMS') }}</span></div>
      <div class="shot-body" inert>
        <EmsPanel :settings="emsSettings" :ledger="null" :plant-m-w="ratings(plant).plantMW"/>
      </div>
    </div>
  </div>

  <div v-if="step.chapter === 'coupling'" class="stage dark">
    <header class="stage-head"><small>{{ t(CHAPTER_TITLE[step.chapter]) }}</small><h2>{{ title }}</h2><p>{{ t(step.text) }}</p></header>
    <p v-if="!couple" class="wait">{{ t('Simülasyon hesaplanıyor…') }}</p>
    <div v-else class="fault-tree">
      <div class="fault" :class="{ active: phase === 0 }">
        <Icon name="fan" :size="44"/>
        <div><small>{{ t('Arıza') }}</small><b>{{ t('Blok 1’in soğutma ünitesi durur') }}</b></div>
        <strong>{{ t('Hücreler {a} → {b} °C', { a: number(couple.ok.cellC, 1), b: number(couple.fault.cellC, 1) }) }}</strong>
      </div>
      <ol class="systems">
        <li v-for="(item, i) in affected" :key="item.sys" :class="{ reached: i + 1 <= phase, active: i + 1 === phase }">
          <Icon :name="item.icon" :size="36"/>
          <small>{{ item.sys }}</small>
          <b>{{ item.what }}</b>
          <strong>{{ item.value }}</strong>
        </li>
      </ol>
    </div>
  </div>

  <div v-if="step.chapter === 'whatif' && what" class="stage light">
    <header class="stage-head"><small>{{ t(CHAPTER_TITLE[step.chapter]) }}</small><h2>{{ title }}</h2><p>{{ t(step.text) }}</p></header>
    <div class="stage-body whatif">
      <section class="col" :data-on="true">
        <h3><span>1</span>{{ t('Parça değişir') }}</h3>
        <div class="part"><small>{{ t('Mevcut PCS') }}</small><b>{{ t(what.from) }}</b><em>{{ number(what.fromKVA, 0) }} kVA</em></div>
        <Icon name="down" :size="28"/>
        <div class="part next"><small>{{ t('Denenen PCS') }}</small><b>{{ t(what.to) }}</b><em>{{ number(what.toKVA, 0) }} kVA</em></div>
      </section>
      <section class="col" :data-on="phase >= 1 || undefined">
        <h3><span>2</span>{{ t('İkiz kuralları çalıştırır') }}</h3>
        <ul class="checks">
          <li v-for="(check, i) in what.after" :key="check.key" :data-ok="check.ok" :style="{ animationDelay: i * .35 + 's' }">
            <i>{{ check.ok ? '✓' : '✗' }}</i>
            <div><b>{{ t(CHECK_LABEL[check.key]) }}</b><small>{{ checkDetail(check.key, check.detail) }}</small></div>
          </li>
        </ul>
      </section>
      <section class="col" :data-on="phase >= 2 || undefined">
        <h3><span>3</span>{{ t('Karar') }}</h3>
        <div class="verdict" :data-ok="!failing.length">
          <strong>{{ failing.length ? t('{n} kontrol uymuyor', { n: failing.length }) : t('Bütün kontroller uyuyor') }}</strong>
          <p>{{ failing.length ? t('Bu PCS tek başına alınmamalı: önce {list} düzeltilmeli.', { list: failing.map((c) => t(CHECK_LABEL[c.key])).join(', ') }) : t('Değişiklik onaya gönderilebilir.') }}</p>
        </div>
        <ol class="flow"><li>{{ t('Öneri') }}</li><li>{{ t('Onay') }}</li><li>{{ t('Kayıt') }}</li></ol>
        <p class="note">{{ t('Ekipman alınmadan, sahaya dokunmadan.') }}</p>
      </section>
    </div>
  </div>

  <div v-if="step.chapter === 'ai'" class="stage dark">
    <div class="stage-body ai">
      <div class="ai-brand"><svg viewBox="0 0 32 32" aria-hidden="true"><path class="bolt" fill="#f07842" d="M18 2 4 18h10l-2 12L28 12H18z"/></svg><span>SantralPilot AI</span></div>
      <p class="ai-text">{{ t(step.text) }}</p>
      <div class="chat">
        <p class="ask">{{ t('Blok 1 neden gücü kıstı?') }}</p>
        <div class="answer">
          <p>{{ t('Blok 1’in soğutma ünitesi durdu; en sıcak hücre 44 °C’ye çıktı ve BMS 40 °C üstünde şarj akımını kıstı. Önce soğutma ünitesinin fan ve kompresör alarmlarına bakın.') }}</p>
          <div class="sources-chips"><span>{{ t('Isıl model') }}</span><span>{{ t('BMS kaydı') }}</span><span>{{ t('Bakım geçmişi') }}</span></div>
        </div>
      </div>
      <div class="versus">
        <div><b>{{ t('Genel sohbet aracı') }}</b><p>{{ t('Tesisi tanımaz; genel bilgiden tahmin eder, kaynak gösteremez.') }}</p></div>
        <div data-on="true"><b>SantralPilot AI</b><p>{{ t('İkizin modelleriyle hesaplar, canlı veriye ve bakım kayıtlarına bakar; kararı ekip onaylar.') }}</p></div>
      </div>
    </div>
  </div>

  <div class="curtain" :data-on="curtain || undefined"/>

  <div v-if="onScene && beats.length > 1 && beats[phase]?.caption && !beats[phase]?.heat" class="over at-caption">
    <span :key="phase">{{ t(beats[phase].caption!) }}</span>
  </div>

  <p class="over at-note">{{ t('Temsili veriler. Gerçek bir üreticiyi ya da tesisi anlatmaz.') }}</p>

  <!-- ——— The controls ——— -->
  <nav class="present" :aria-label="t('Sunum turu')">
    <div v-if="auto" :key="'time' + index + '-' + phase" class="timer" :style="{ animationDuration: stepMs + 'ms' }"/>
    <span class="present-no">{{ chapterNo + 1 }} / {{ CHAPTERS.length }}</span>
    <strong class="present-name">{{ t(CHAPTER_TITLE[step.chapter]) }}</strong>
    <ol class="present-dots" :aria-label="t('Bölümler')">
      <li v-for="(chapter, i) in CHAPTERS" :key="chapter">
        <button type="button" :aria-current="i === chapterNo ? 'step' : undefined" :data-done="i < chapterNo || undefined" :title="t(CHAPTER_TITLE[chapter])"
          :aria-label="t(CHAPTER_TITLE[chapter])" @click="auto = false; emit('go', firstOf(i))"/>
      </li>
    </ol>
    <span v-if="beats.length > 1" class="present-beats" :aria-label="t('Adım {n} / {m}', { n: phase + 1, m: beats.length })">
      <i v-for="(_, i) in beats" :key="i" :data-on="i <= phase || undefined"/>
    </span>
    <button type="button" :disabled="index === 0 && phase === 0" @click="navigate(-1)"><Icon name="back" :size="14"/>{{ t('Geri') }}</button>
    <label class="present-auto"><input v-model="auto" type="checkbox"> {{ t('Otomatik') }}</label>
    <button v-if="!last || phase + 1 < beats.length" type="button" class="present-next" @click="navigate(1)">{{ t('Sonraki') }}</button>
    <button v-else type="button" class="present-next" @click="emit('close')">{{ t('Turu bitir') }}</button>
    <button type="button" class="present-x" :title="t('Turu kapat')" :aria-label="t('Turu kapat')" @click="emit('close')"><Icon name="close" :size="16"/></button>
  </nav>
</template>

<style scoped>
/* The controls: one slim bar along the bottom. */
.present {
  --accent:#006e86; --navy:#0b243e; --mint:#58f5d6;
  position:absolute; inset:auto 0 0; z-index:6; display:flex; gap:14px; align-items:center; height:64px; padding:0 18px;
  background:var(--navy); color:#fff; box-shadow:0 -8px 30px #041e3826; font-variant-numeric:tabular-nums;
}
.timer { position:absolute; inset:0 0 auto; height:3px; background:#00d1b8; transform-origin:left; animation:grow linear both; }
.present-no { color:var(--mint); font-size:14px; font-weight:700; white-space:nowrap; }
.present-name { min-width:0; overflow:hidden; font-size:14px; text-overflow:ellipsis; text-transform:uppercase; letter-spacing:.05em; white-space:nowrap; }
.present-dots { display:flex; flex:1; gap:5px; min-width:120px; margin:0; padding:0; list-style:none; }
.present-dots li { flex:1; }
.present-dots button { width:100%; height:6px; min-height:0; padding:0; border:0; border-radius:3px; background:#395570; cursor:pointer; }
.present-dots button[data-done] { background:#2b9dac; }
.present-dots button[aria-current], .present-dots button:hover { background:var(--mint); }
.present-beats { display:flex; gap:4px; }
.present-beats i { width:8px; height:8px; border-radius:50%; background:#395570; }
.present-beats i[data-on] { background:var(--mint); }
.present > button { display:inline-flex; gap:4px; align-items:center; min-height:40px; margin:0; padding:0 14px; border:1px solid #395570; border-radius:10px; background:transparent; color:#fff; }
.present > button:disabled { opacity:.4; }
.present .present-next { border-color:var(--mint); background:var(--mint); color:var(--navy); font-weight:700; }
.present .present-x { padding:0 10px; border:0; }
.present-auto { display:inline-flex; gap:6px; align-items:center; color:#cfe2ee; font-size:14px; white-space:nowrap; }
.present-auto input { width:auto; height:auto; margin:0; }

/* The stage: the whole screen above the bar. Overlays sit over the scene; a full stage covers it. */
.over, .stage { position:absolute; left:0; right:0; z-index:4; pointer-events:none; }
.over > *, .stage * { pointer-events:auto; }
.stage { top:0; bottom:64px; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:3vh; overflow:hidden; padding:3vh 0; }
.stage.dark { background:radial-gradient(ellipse at 50% 40%, #154b69, #071c32 78%); color:#fff; }
.stage.light { background:linear-gradient(180deg, #f4f8fb, #e6eef4); color:#102c43; }
.stage-body { width:min(88%, 1200px); max-height:100%; overflow:auto; }
.wait { font-size:20px; opacity:.8; text-align:center; }
.stage-head { width:min(88%, 1100px); text-align:center; }
.stage-head small, .eyebrow, .head-card small { display:block; color:#2b9dac; font-size:clamp(13px, 1vw, 16px); font-weight:700; letter-spacing:.08em; text-transform:uppercase; }
.dark .stage-head small, .eyebrow { color:#58f5d6; }
.stage-head h2 { margin:.6vh 0 1vh; font-size:clamp(30px, 3.4vw, 56px); line-height:1.08; letter-spacing:-.04em; }
.stage-head p { max-width:960px; margin:0 auto; color:#405b70; font-size:clamp(17px, 1.5vw, 25px); line-height:1.4; }
.dark .stage-head p { color:#cfe2ee; }

/* Title over the scene */
.at-head { top:24px; left:24px; right:auto; display:grid; gap:12px; width:min(560px, 40vw); }
.head-card { padding:20px 24px; border-radius:20px; background:#0b243ee8; color:#fff; box-shadow:0 14px 40px #041e3840; }
.head-card small { color:#58f5d6; }
.head-card h2 { margin:6px 0 8px; font-size:clamp(24px, 2.4vw, 40px); line-height:1.1; letter-spacing:-.03em; }
.head-card p { margin:0; color:#cfe2ee; font-size:clamp(15px, 1.25vw, 20px); line-height:1.45; }

.at-top { top:22px; display:flex; justify-content:center; }
.scale-bar { width:min(80%, 900px); padding:18px 26px 16px; border-radius:20px; background:#0b243ee8; color:#fff; box-shadow:0 14px 40px #041e3840; }
.scale-now { display:flex; gap:14px; align-items:baseline; margin-bottom:16px; }
.scale-now strong { font-size:clamp(30px, 3.4vw, 54px); letter-spacing:-.04em; color:#75ffdd; }
.scale-now span { font-size:clamp(16px, 1.5vw, 24px); color:#cfe2ee; }
.scale-track { position:relative; height:14px; border-radius:7px; background:#ffffff1f; }
.scale-fill { position:absolute; inset:0 auto 0 0; border-radius:7px; background:linear-gradient(90deg, #16b9d9, #60ffdd); box-shadow:0 0 18px #32eed655; transition:width 1.6s cubic-bezier(.3, .7, .2, 1); }
.scale-stop { position:absolute; top:50%; width:18px; height:18px; margin:-9px 0 0 -9px; border:3px solid #8fb3cc; border-radius:50%; background:#0b243e; transition:border-color .6s, background .6s; }
.scale-stop[data-on] { border-color:#fff; background:#60ffdd; }
.scale-stop b { position:absolute; bottom:24px; left:50%; transform:translateX(-50%); color:#cfe2ee; font-size:13px; white-space:nowrap; }
.scale-stop[data-on] b { color:#fff; }
.scale-ticks { display:flex; justify-content:space-between; margin-top:10px; color:#9fbbd0; font-size:12px; }
.scale-text { margin:14px 0 0; color:#e6f1f8; font-size:clamp(15px, 1.3vw, 20px); line-height:1.45; }

.at-note { left:16px; right:auto; bottom:72px; z-index:5; margin:0; padding:4px 10px; border-radius:999px; background:#0b243eb3; color:#cfe2ee; font-size:12px; }
.at-caption { bottom:88px; display:flex; justify-content:center; }
.at-caption span { padding:12px 24px; border-radius:16px; background:#0b243ee8; color:#75ffdd; font-size:clamp(18px, 1.8vw, 28px); font-weight:650; box-shadow:0 10px 26px #052a4930; }

/* Solutions */
.mode-scene { width:min(80%, 80vh); text-align:center; }
.mode-scene h2 { margin:1.5vh 0 .6vh; color:#fff; font-size:clamp(28px, 3.6vw, 56px); letter-spacing:-.04em; }
.mode-does { max-width:900px; margin:0 auto 2vh; color:#cfe2ee; font-size:clamp(16px, 1.5vw, 24px); line-height:1.45; }
.features { display:flex; justify-content:center; gap:10px; flex-wrap:wrap; }
.features b { padding:8px 14px; border:1px solid #55e4d455; border-radius:12px; background:#10394e; color:#71ffe3; font-size:clamp(15px, 1.4vw, 22px); }
.mode-strip { display:flex; flex-wrap:wrap; justify-content:center; gap:6px; margin:0; padding:0 16px; list-style:none; }
.mode-strip button { padding:7px 12px; border:1px solid #3d6680; border-radius:999px; background:transparent; color:#9fc0d4; font-size:14px; }
.mode-strip button[data-done] { color:#cfe2ee; border-color:#2b9dac; }
.mode-strip button[aria-current] { background:#58f5d6; border-color:#58f5d6; color:#0b243e; font-weight:700; }

/* The EMS page, as it is in the app */
.shot { flex:0 1 auto; width:min(88%, 1180px); min-height:0; overflow:hidden; border:1px solid #c9d8e3; border-radius:16px; background:#fff; box-shadow:0 24px 60px #06375b2e; }
.shot-bar { display:flex; gap:6px; align-items:center; height:34px; padding:0 14px; border-bottom:1px solid #e3ebf1; background:#f4f8fb; color:#506b80; font-size:13px; }
.shot-bar i { width:10px; height:10px; border-radius:50%; background:#d6e3ec; }
.shot-bar span { margin-left:10px; }
.shot-body { max-height:58vh; overflow:hidden; padding:4px 8px; zoom:.95; -webkit-mask-image:linear-gradient(#000 85%, transparent); mask-image:linear-gradient(#000 85%, transparent); }
.shot-body :deep(.panel) { margin:0; border:0; box-shadow:none; }
.shot-body :deep(.presets button) { transition:background .4s, color .4s, box-shadow .4s; }
.shot[data-preset="1"] :deep(.presets button:nth-of-type(1)), .shot[data-preset="2"] :deep(.presets button:nth-of-type(2)),
.shot[data-preset="3"] :deep(.presets button:nth-of-type(3)), .shot[data-preset="4"] :deep(.presets button:nth-of-type(4)),
.shot[data-preset="5"] :deep(.presets button:nth-of-type(5)), .shot[data-preset="6"] :deep(.presets button:nth-of-type(6)) { border-color:#006e86; background:#006e86; color:#fff; box-shadow:0 0 0 4px #58f5d666; }

/* Sensors, on the right of the scene */
.at-right { top:24px; left:auto; right:24px; display:grid; gap:10px; width:min(480px, 36vw); }
.sensor-panel { display:grid; gap:12px; padding:18px; border-radius:18px; background:#ffffffee; box-shadow:0 14px 40px #041e3830; }
.sensor-panel > div { padding:12px 16px; border:1px solid color-mix(in srgb, #00877b 40%, transparent); border-radius:12px; background:#f1f8f6; }
.sensor-panel > div[data-kind=virtual] { border-color:#7354cf; background:#f4f1fc; }
.sensor-panel h4 { display:flex; gap:8px; align-items:center; margin:0 0 6px; font-size:18px; }
.sensor-panel ul { display:grid; gap:4px; margin:0; padding-left:20px; color:#33506a; font-size:16px; line-height:1.4; }
.sensor-panel p { margin:0; color:#506b80; font-size:14px; }

/* SCADA: the field day beside the SCADA room */
.at-chart { top:24px; left:auto; right:24px; width:min(760px, 52vw); }
.at-chart .chart { background:#fffffff5; box-shadow:0 14px 40px #041e3830; }

/* The curtain over a change of plant */
.curtain { position:absolute; inset:0 0 64px; z-index:5; background:#0b243e; opacity:0; pointer-events:none; transition:opacity .25s; }
.curtain[data-on] { opacity:1; }

/* Coupling: one fault on top, the three systems it reaches below */
.fault-tree { display:grid; gap:3vh; width:min(88%, 1100px); }
.fault { display:grid; grid-template-columns:auto 1fr auto; gap:20px; align-items:center; padding:clamp(14px, 2.4vh, 26px) 26px; border:2px solid #ff9b5b; border-radius:20px; background:#3a2a22aa; }
.fault small, .systems small { display:block; color:#8fb3cc; font-size:14px; letter-spacing:.05em; text-transform:uppercase; }
.fault small { color:#ffb37f; }
.fault b { font-size:clamp(18px, 1.9vw, 30px); }
.fault strong { color:#ffc187; font-size:clamp(20px, 2.1vw, 34px); white-space:nowrap; }
.systems { position:relative; display:grid; grid-template-columns:repeat(3, 1fr); gap:18px; margin:0; padding:0; list-style:none; }
.systems::before { content:''; position:absolute; top:-3vh; left:16.6%; right:16.6%; height:1.5vh; border:2px solid #65ffda66; border-bottom:0; border-radius:12px 12px 0 0; }
.systems li { display:grid; gap:8px; justify-items:start; padding:clamp(14px, 2.4vh, 26px); border:1px solid #467189; border-radius:20px; opacity:.32; transition:opacity .5s, background .5s; }
.systems b { font-size:clamp(18px, 1.8vw, 28px); line-height:1.2; }
.systems strong { color:#ffc187; font-size:clamp(18px, 1.7vw, 28px); }
.systems .reached { opacity:1; }
.systems .active, .fault.active { border-color:#70f8db; background:#144963; box-shadow:0 0 42px #44cbb426; }

/* What-if */
.whatif { display:grid; grid-template-columns:repeat(3, 1fr); gap:20px; align-items:start; }
.col { display:grid; gap:12px; justify-items:stretch; padding:20px; border-radius:20px; background:#fff; box-shadow:0 10px 30px #06375b14; opacity:.3; transition:opacity .6s; }
.col[data-on] { opacity:1; }
.col h3 { display:flex; gap:10px; align-items:center; margin:0; font-size:clamp(18px, 1.6vw, 24px); }
.col h3 span { display:grid; place-items:center; width:30px; height:30px; border-radius:50%; background:#0b243e; color:#58f5d6; font-size:15px; }
.col > svg { justify-self:center; color:#7a95aa; }
.part { display:grid; gap:2px; padding:14px; border:1px solid #d6e3ec; border-radius:14px; }
.part small { color:#506b80; font-size:13px; }
.part b { font-size:clamp(15px, 1.3vw, 19px); }
.part em { color:#506b80; font-size:clamp(20px, 1.9vw, 28px); font-style:normal; font-weight:700; }
.part.next { border-color:#006e86; background:#eaf6f8; } .part.next em { color:#006e86; }
.checks { display:grid; gap:8px; margin:0; padding:0; list-style:none; }
.checks li { display:flex; gap:12px; align-items:center; padding:10px 12px; border-radius:12px; background:#f4f8fb; }
.checks i { display:grid; place-items:center; flex:none; width:30px; height:30px; border-radius:50%; font-style:normal; font-weight:800; color:#fff; }
.checks li[data-ok=true] i { background:#15803d; } .checks li[data-ok=false] i { background:#dc2626; }
.checks b { display:block; font-size:clamp(15px, 1.3vw, 18px); } .checks small { color:#506b80; font-size:clamp(13px, 1.05vw, 15px); }
.verdict { padding:16px; border-radius:14px; background:#fdecec; } .verdict[data-ok=true] { background:#e7f6ec; }
.verdict strong { color:#b91c1c; font-size:24px; } .verdict[data-ok=true] strong { color:#15803d; }
.verdict p { margin:6px 0 0; font-size:clamp(15px, 1.25vw, 18px); line-height:1.45; }
.flow { display:flex; gap:6px; margin:0; padding:0; list-style:none; }
.flow li { flex:1; padding:8px; border-radius:10px; background:#0b243e; color:#58f5d6; font-size:14px; font-weight:650; text-align:center; }
.note { margin:0; color:#506b80; font-size:14px; }

/* The field chart */
.chart { margin:0; padding:18px; border-radius:20px; background:#fff; box-shadow:0 10px 30px #06375b14; }
.chart figcaption { display:flex; flex-wrap:wrap; gap:16px; align-items:center; margin-bottom:8px; color:#33506a; font-size:clamp(14px, 1.15vw, 17px); }
.chart figcaption b { margin-right:auto; color:#102c43; font-size:clamp(17px, 1.5vw, 22px); }
.chart figcaption span { display:inline-flex; gap:6px; align-items:center; }
.chart figcaption i { width:22px; height:0; border-top:3px solid; }
.k-field { border-color:#006e86; } .k-model { border-color:#94a3b8; border-top-style:dashed !important; }
.chart svg { display:block; width:100%; height:auto; overflow:visible; }
.chart text { fill:#506b80; font-size:17px; }
.chart .axis-name { fill:#33506a; font-size:18px; font-weight:650; }
.chart .grid { stroke:#e3ebf1; }
.chart .meas { fill:none; stroke:#006e86; stroke-width:2.2; stroke-linejoin:round; }
.chart .model { fill:none; stroke:#94a3b8; stroke-width:2; stroke-dasharray:6 4; }
.chart .gap { fill:#f59e0b18; stroke:#f59e0b66; stroke-dasharray:3 3; }
.chart .gap-label { fill:#b45309; font-size:16px; }
.chart .power { fill:#3b82c433; stroke:#3b82c4; stroke-width:1.2; }
/* The assistant */
.ai { display:grid; gap:3vh; width:min(84%, 900px); }
.ai-brand { display:flex; gap:12px; align-items:center; font-size:clamp(28px, 3vw, 46px); font-weight:750; letter-spacing:-.03em; }
.ai-brand svg { width:52px; height:52px; padding:6px; border-radius:14px; background:#09283e; overflow:visible; }
.ai-text { margin:0; color:#cfe2ee; font-size:clamp(17px, 1.5vw, 24px); line-height:1.45; }
.chat { display:grid; gap:22px; }
.ask { justify-self:end; max-width:78%; margin:0; padding:16px 24px; border-radius:22px 22px 4px 22px; background:#12647b; font-size:clamp(18px, 1.6vw, 26px); }
.answer { justify-self:start; max-width:90%; padding:18px 24px; border-radius:22px 22px 22px 4px; background:#fff; color:#12324a; }
.answer p { margin:0; font-size:clamp(17px, 1.5vw, 24px); line-height:1.45; }
.sources-chips { display:flex; flex-wrap:wrap; gap:8px; margin-top:14px; }
.sources-chips span { padding:4px 10px; border-radius:999px; background:#e7f2f6; color:#0b5b70; font-size:14px; font-weight:600; }
.versus { display:grid; grid-template-columns:1fr 1fr; gap:16px; }
.versus div { padding:16px 20px; border:1px solid #3d6680; border-radius:16px; color:#9fc0d4; }
.versus div[data-on] { border-color:#58f5d6; background:#10394e; color:#e6fbf6; }
.versus b { font-size:18px; } .versus p { margin:6px 0 0; font-size:15px; line-height:1.45; }

@keyframes grow { from { transform:scaleX(0); } to { transform:scaleX(1); } }
@keyframes reveal { from { opacity:0; transform:translateY(10px); } }
@keyframes strike { from { opacity:0; transform:scale(.3) rotate(-20deg); } }
@keyframes flash { 0% { fill:#fff; filter:drop-shadow(0 0 0 #ffb27a); } 30% { fill:#fff; filter:drop-shadow(0 0 14px #ffb27a); } 100% { fill:#f07842; filter:none; } }
@keyframes slide { from { opacity:0; transform:translateX(-14px); } }
@media (prefers-reduced-motion:no-preference) {
  .head-card, .stage-head, .scale-text, .mode-scene, .at-caption span, .sensor-panel, .at-chart, .systems .active, .fault { animation:reveal .5s ease-out backwards; }
  .col[data-on] .checks li { animation:reveal .4s ease-out backwards; }
  /* The assistant comes in as a sequence: the bolt strikes, the name follows, then the conversation, one after another. */
  .ai-brand svg { animation:strike .55s cubic-bezier(.2, 1.4, .4, 1) backwards; }
  .ai-brand .bolt { animation:flash .9s ease-out .15s backwards; }
  .ai-brand span { animation:slide .45s ease-out .45s backwards; }
  .ai-text { animation:reveal .4s ease-out .75s backwards; }
  .ask { animation:reveal .35s ease-out 1.05s backwards; }
  .answer { animation:reveal .35s ease-out 1.45s backwards; }
  .sources-chips span { animation:reveal .3s ease-out backwards; }
  .sources-chips span:nth-child(1) { animation-delay:1.75s; } .sources-chips span:nth-child(2) { animation-delay:1.9s; } .sources-chips span:nth-child(3) { animation-delay:2.05s; }
  .versus div { animation:reveal .35s ease-out 2.3s backwards; } .versus div + div { animation-delay:2.5s; }
  .stage.dark { background-size:125% 125%; animation:drift 12s ease-in-out infinite alternate; }
}
@keyframes drift { to { background-position:100% 100%; } }
@media (prefers-reduced-motion:reduce) { .timer { display:none; } }
@media (max-width:800px) {
  .present { flex-wrap:wrap; height:auto; padding:8px 12px; gap:8px; }
  .present-name, .present-beats { display:none; }
  .stage { bottom:104px; }
  .at-note { bottom:110px; }
  .at-head, .at-right { left:8px; right:8px; width:auto; }
  .at-right { top:auto; bottom:112px; }
  .whatif, .versus, .systems { grid-template-columns:1fr; }
  .at-chart { left:8px; right:8px; width:auto; }
}
</style>

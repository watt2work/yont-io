<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowUpRight, ChevronDown, RotateCcw, Waves } from 'lucide-vue-next'
import { t } from '../i18n'
import { language, locale } from '../preferences'
import { exercises } from './hydro-exercises'

const active = ref(0)
const current = computed(() => exercises[active.value])
const values = ref(exercises.map(exercise => exercise.fields.map(field => field.start)))
const result = computed(() => current.value.solve(values.value[active.value]))
const fmt = (n:number) => n.toLocaleString(locale.value,{ maximumFractionDigits:2 })
const tr = computed(() => language.value === 'tr')
function reset() { values.value[active.value] = current.value.fields.map(field => field.start) }
</script>

<template>
  <details class="hydro-lab" data-testid="hydro-exercises">
    <summary>
      <Waves :size="19" aria-hidden="true" />{{ t('HES hesapları') }} ({{ exercises.length }})
      <ChevronDown class="toggle" :size="18" aria-hidden="true" />
    </summary>
    <p>{{ tr ? 'Kurgusal girdileri değiştirip sonucu karşılaştırın. Her bağlantı ilgili hesap yöntemini açıklar.'
      : 'Change the synthetic inputs to compare results. Each link explains the calculation method.' }}</p>
    <div class="lab-grid">
      <div class="picker" role="group" :aria-label="tr ? 'Örnek seçimi' : 'Exercise selection'">
        <button type="button" v-for="(exercise,i) in exercises" :key="exercise.id" :aria-pressed="i === active" @click="active=i">
          {{ exercise.title[language] }}
        </button>
      </div>
      <div class="inputs" :key="current.id">
        <h3>{{ current.question[language] }}</h3>
        <label v-for="(field,i) in current.fields" :key="i">
          <span>{{ field.label[language] }} <b>{{ fmt(values[active][i]) }} {{ field.unit }}</b></span>
          <input v-model.number="values[active][i]" :aria-label="field.label[language]" type="range"
            :min="field.min" :max="field.max" :aria-valuetext="fmt(values[active][i]) + ' ' + field.unit" />
        </label>
        <button type="button" class="restore" @click="reset"><RotateCcw :size="14" />{{ tr ? 'İlk değerlere dön' : 'Restore inputs' }}</button>
      </div>
      <div class="result">
        <small>{{ tr ? 'Hesap sonucu' : 'Calculated result' }}</small>
        <output aria-live="polite">{{ fmt(result) }} {{ current.unit }}</output>
        <code>{{ current.formula }}</code>
        <p>{{ current.assumption[language] }}</p>
        <a :href="current.url" target="_blank" rel="noopener noreferrer">{{ current.source }} <ArrowUpRight :size="14" /></a>
      </div>
    </div>
  </details>
</template>

<style scoped>
.hydro-lab { background:var(--panel); border:1px solid var(--line); border-radius:10px; padding-inline:clamp(14px,2vw,24px); margin-bottom:24px; container-type:inline-size; min-width:0 }
.hydro-lab[open] { padding-bottom:20px }
summary, label span, .restore { display:flex; align-items:center; flex-wrap:wrap; gap:.6rem }
summary { cursor:pointer; padding:14px 0; font:640 var(--text-lg)/1.4 var(--heading-font); list-style:none }
summary::-webkit-details-marker { display:none }
summary svg { color:var(--accent) }
.toggle { margin-inline-start:auto }
[open] .toggle { transform:rotate(180deg) }
label span { justify-content:space-between }
h3,p { margin:0; line-height:1.5 }
h3 { font-size:1.05rem }
p,small { color:var(--dim); font-size:.87rem }
p { margin-top:.5rem }
.lab-grid { display:grid; grid-template-columns:minmax(10.5rem,.75fr) minmax(0,1.35fr) minmax(0,1fr); gap:1.4rem; margin-top:1.25rem }
.picker,.inputs,.result,label { display:grid; align-content:start; gap:.75rem; min-width:0 }
.picker button { justify-content:flex-start; text-align:start; height:auto; padding:.75rem; white-space:normal; border:1px solid var(--line); border-radius:8px }
.picker button[aria-pressed=true],.result { background:color-mix(in srgb, var(--accent) 9%, transparent) }
.picker button[aria-pressed=true] { border-color:var(--accent); font-weight:650 }
label { gap:.15rem; font-size:.88rem } input[type=range] { width:100%; accent-color:var(--accent); margin:0; padding:0; cursor:pointer }
.restore { justify-self:start; font-size:.83rem }
.result { padding:1rem; border-radius:9px; gap:.4rem; overflow-wrap:anywhere }
.result output { font-variant-numeric:tabular-nums; font-size:1.6rem; font-weight:650 }
.result code,.result a { font-size:.8rem; white-space:normal }
.result a { margin-top:.4rem; text-decoration:underline; text-underline-offset:3px }
@container (max-width: 800px) { .lab-grid { grid-template-columns:1fr 1fr } .picker { grid-column:1/-1; grid-template-columns:1fr 1fr } }
@container (max-width: 520px) { .lab-grid { grid-template-columns:minmax(0,1fr) } .picker { gap:.4rem } .picker button { font-size:.82rem; padding:.58rem; min-width:0 } }
</style>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { energy, number, power } from '../../format'
import { t } from '../../i18n'
import { type Plant, ratings } from './plant'
import { ENCLOSURE_LABEL, enclosureOf } from './rules'
import { TEMPLATES, templateById, templateDeviations } from './templates'

// Layer 1 screen: start a plant from a template that is already built and running, and see how far the plant has
// moved from it since.
const plant = defineModel<Plant>({ required: true })
const asking = ref<string | null>(null)

const options = computed(() => TEMPLATES.map((template) => {
  const made = template.make()
  const r = ratings(made)
  return { template, mw: r.plantMW, mwh: r.plantMWh, hours: r.durationH, enclosure: enclosureOf(made) }
}))
const current = computed(() => templateById(plant.value.template))
const deviations = computed(() => (current.value ? templateDeviations(plant.value, current.value.make()) : []))

const statusText = (status: string) => (status === 'proven' ? t('Sahada kanıtlanmış') : t('Pilot'))
function start(id: string) {
  const template = templateById(id)
  if (!template) return
  plant.value = { ...template.make(), name: t(template.label) }
  asking.value = null
}
</script>

<template>
  <div class="templates">
    <p class="origin" :data-free="!current">
      <template v-if="current">
        {{ t('Başlangıç şablonu: {name}', { name: t(current.label) }) }} ·
        <strong>{{ deviations.length ? t('{n} sapma', { n: deviations.length }) : t('sapma yok') }}</strong>
      </template>
      <template v-else>{{ t('Bu tesis bir şablondan başlamadı; tüm seçimler serbest.') }}</template>
    </p>
    <details v-if="deviations.length" class="deviations">
      <summary>{{ t('Şablondan sapmaları göster') }}</summary>
      <table>
        <thead><tr><th>{{ t('Alan') }}</th><th>{{ t('Şablonda') }}</th><th>{{ t('Bu tesiste') }}</th></tr></thead>
        <tbody><tr v-for="d in deviations" :key="d.what"><td><code>{{ d.what }}</code></td><td>{{ d.template }}</td><td>{{ d.plant }}</td></tr></tbody>
      </table>
    </details>
    <div class="list">
      <article v-for="o in options" :key="o.template.id" class="option" :data-current="o.template.id === plant.template">
        <header>
          <h4>{{ t(o.template.label) }}</h4>
          <span class="status" :data-status="o.template.status" :title="statusText(o.template.status)" :aria-label="statusText(o.template.status)">{{ o.template.status === 'proven' ? '✓' : '◐' }}</span>
        </header>
        <p>{{ t(o.template.use) }}</p>
        <p class="figures">{{ power(o.mw) }} · {{ energy(o.mwh) }} · {{ number(o.hours, 1) }} {{ t('saat') }} · {{ t(ENCLOSURE_LABEL[o.enclosure]) }}</p>
        <div v-if="asking === o.template.id" class="confirm">
          <span>{{ t('Ekipman değerleri bu şablonla değişir; değişiklik kayda geçer.') }}</span>
          <button type="button" class="primary" @click="start(o.template.id)">{{ t('Evet, başla') }}</button>
          <button type="button" @click="asking = null">{{ t('Vazgeç') }}</button>
        </div>
        <button v-else type="button" @click="asking = o.template.id">{{ t('Bu şablonla başla') }}</button>
      </article>
    </div>
  </div>
</template>

<style scoped>
.templates { display:grid; gap:10px; }
.origin { margin:0; padding:8px 12px; --tone:var(--accent); border:1px solid; border-color:color-mix(in srgb, var(--tone) 45%, var(--line, #e2e6ea)); background:color-mix(in srgb, var(--tone) 9%, var(--panel, #fff)); border-radius:var(--radius, 6px); font-size:var(--text-sm, 12.5px); }
.origin[data-free=true] { --tone:var(--dim); }
.deviations { font-size:var(--text-sm, 12.5px); }
.deviations table { margin-top:6px; border-collapse:collapse; }
.deviations th, .deviations td { padding:2px 14px 2px 0; text-align:left; font-variant-numeric:tabular-nums; }
.deviations th { color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); font-weight:600; }
.list { display:grid; grid-template-columns:repeat(auto-fill, minmax(240px, 1fr)); gap:10px; }
.option { display:grid; gap:6px; align-content:start; padding:12px; border:1px solid var(--line, #e2e6ea); border-radius:var(--radius, 6px); background:var(--panel, #fff); font-size:var(--text-sm, 12.5px); }
.option[data-current=true] { border-color:var(--accent, #257de0); }
.option header { display:flex; gap:8px; align-items:baseline; justify-content:space-between; }
.option h4 { margin:0; font-size:var(--text-md, 13.5px); font-weight:650; }
.option p { margin:0; color:var(--dim, #5f6b78); }
.option .figures { color:inherit; font-variant-numeric:tabular-nums; }
.status { flex:none; font-size:12px; line-height:1; cursor:help; }
.status[data-status=proven] { color:#15803d; }
.status[data-status=pilot] { color:#b45309; }
.confirm { display:flex; flex-wrap:wrap; gap:6px; align-items:center; }
.confirm span { flex-basis:100%; color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); }
.option > button { justify-self:start; }
</style>

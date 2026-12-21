<script setup lang="ts">
import { computed } from 'vue'
import { t } from '../../i18n'
import type { Plant } from './plant'
import { type Batch, BOS_ROLES, type BosRole, batchCounts, type Production, representativeProduction } from './production'

// Layer 1 screen part: the production batches modules and racks came from, the design revision of each, and the
// revision of each balance-of-system role. Serial numbers follow from the unit's place; a replaced unit's identity is
// set by the service record (layer 6) and shows here as an override.
const plant = defineModel<Plant>({ required: true })
const production = computed(() => plant.value.production ?? representativeProduction())
const counts = computed(() => batchCounts(plant.value))
const overrides = computed(() => Object.entries(production.value.overrides))

function update(next: Partial<Production>) { plant.value = { ...plant.value, production: { ...production.value, ...next } } }
type BatchList = 'moduleBatches' | 'rackBatches'
function setBatch(list: BatchList, index: number, key: keyof Batch, raw: string) {
  const batches = production.value[list].map((batch, i) => (i === index ? { ...batch, [key]: key === 'share' ? Math.max(0, Number(raw) / 100) : raw.trim() } : batch))
  update({ [list]: batches })
}
function addBatch(list: BatchList) {
  const batches = production.value[list]
  const prefix = list === 'moduleBatches' ? 'MB' : 'RB'
  update({ [list]: [...batches, { id: `${prefix}-${String(batches.length + 1).padStart(2, '0')}`, revision: batches.at(-1)?.revision ?? 'A', share: 0.1, made: '' }] })
}
function removeBatch(list: BatchList, index: number) {
  if (production.value[list].length > 1) update({ [list]: production.value[list].filter((_, i) => i !== index) })
}
function setBos(role: BosRole, key: 'revision' | 'made', raw: string) {
  update({ bos: { ...production.value.bos, [role]: { ...production.value.bos[role], [key]: raw.trim() } } })
}
const roleName = (role: BosRole) => ({
  pcs: t('PCS'), hvac: t('Soğutma ünitesi'), fire: t('Yangın sistemi'), scada: t('SCADA'), aux: t('Yardımcı güç'), distribution: t('Dağıtım panosu'),
})[role]
const tables = computed(() => [
  { list: 'moduleBatches' as const, title: t('Modül partileri'), rows: counts.value.modules },
  { list: 'rackBatches' as const, title: t('Raf partileri'), rows: counts.value.racks },
])
const shareSum = (list: BatchList) => Math.round(production.value[list].reduce((sum, batch) => sum + batch.share, 0) * 100)
</script>

<template>
  <div class="production">
    <p class="note">{{ t('Modüller ve raflar partilerini kurulum sırasıyla doldurur (önce blok 1). Seri numarası birimin yerinden üretilir; serviste değişen birimin kimliği Kayıtlar katmanından girilir.') }}</p>
    <div class="tables">
      <article v-for="table in tables" :key="table.list" class="card">
        <h3>{{ table.title }}</h3>
        <table>
          <thead><tr><th>{{ t('Parti') }}</th><th>{{ t('Revizyon') }}</th><th>{{ t('Üretim ayı') }}</th><th>{{ t('Pay') }} (%)</th><th>{{ t('Birim') }}</th><th/></tr></thead>
          <tbody>
            <tr v-for="(batch, i) in table.rows" :key="i">
              <td><input :value="batch.id" :aria-label="t('Parti')" @change="setBatch(table.list, i, 'id', ($event.target as HTMLInputElement).value)"></td>
              <td><input :value="batch.revision" class="short" :aria-label="t('Revizyon')" @change="setBatch(table.list, i, 'revision', ($event.target as HTMLInputElement).value)"></td>
              <td><input :value="batch.made" placeholder="YYYY-AA" :aria-label="t('Üretim ayı')" @change="setBatch(table.list, i, 'made', ($event.target as HTMLInputElement).value)"></td>
              <td><input type="number" min="0" max="100" step="5" class="short" :value="Math.round(batch.share * 100)" :aria-label="t('Pay')"
                @change="setBatch(table.list, i, 'share', ($event.target as HTMLInputElement).value)"></td>
              <td class="num">{{ batch.units }}</td>
              <td><button type="button" class="ghost" :disabled="table.rows.length < 2" @click="removeBatch(table.list, i)">{{ t('Sil') }}</button></td>
            </tr>
          </tbody>
        </table>
        <p v-if="shareSum(table.list) !== 100" class="note">{{ t('Paylar toplamı %{n}; oranlanarak kullanılır.', { n: shareSum(table.list) }) }}</p>
        <button type="button" class="ghost" @click="addBatch(table.list)">{{ t('Parti ekle') }}</button>
      </article>
      <article class="card">
        <h3>{{ t('Yardımcı sistem revizyonları') }}</h3>
        <table>
          <thead><tr><th>{{ t('Rol') }}</th><th>{{ t('Revizyon') }}</th><th>{{ t('Üretim ayı') }}</th></tr></thead>
          <tbody>
            <tr v-for="role in BOS_ROLES" :key="role"><td>{{ roleName(role) }}</td>
              <td><input :value="production.bos[role]?.revision ?? ''" class="short" :aria-label="`${roleName(role)} · ${t('Revizyon')}`" @change="setBos(role, 'revision', ($event.target as HTMLInputElement).value)"></td>
              <td><input :value="production.bos[role]?.made ?? ''" placeholder="YYYY-AA" :aria-label="`${roleName(role)} · ${t('Üretim ayı')}`" @change="setBos(role, 'made', ($event.target as HTMLInputElement).value)"></td></tr>
          </tbody>
        </table>
        <p class="note">{{ overrides.length ? t('{n} birimin kimliği elle girilmiş (servis değişimi).', { n: overrides.length }) : t('Elle girilmiş birim kimliği yok.') }}</p>
      </article>
    </div>
  </div>
</template>

<style scoped>
.production { display:grid; gap:10px; }
.tables { display:grid; grid-template-columns:repeat(auto-fill, minmax(340px, 1fr)); gap:12px; }
.card { display:grid; gap:10px; align-content:start; padding:14px; border:1px solid var(--line, #e2e6ea); border-radius:var(--radius, 6px); background:var(--panel, #fff); box-shadow:var(--shadow, none); }
.card h3 { margin:0; padding-bottom:8px; border-bottom:1px solid var(--line, #e2e6ea); font-size:var(--text-md, 13.5px); font-weight:650; }
table { border-collapse:collapse; font-size:var(--text-sm, 12.5px); }
th { padding:2px 6px 4px 0; color:var(--dim, #5f6b78); font-size:var(--text-xs, 11.5px); font-weight:600; text-align:left; }
td { padding:2px 6px 2px 0; }
td input { width:100%; min-width:64px; }
td input.short { min-width:44px; width:56px; }
.num { font-variant-numeric:tabular-nums; text-align:right; }
.note { margin:0; color:var(--dim, #5f6b78); font-size:var(--text-sm, 12.5px); }
.ghost:disabled { opacity:.45; cursor:default; }
</style>

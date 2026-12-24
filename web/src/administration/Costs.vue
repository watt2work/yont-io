<script setup lang="ts">
import { Button, StateNotice } from '../ui'
import { computed, reactive, ref, watch } from 'vue'
import { t } from '../i18n'
import { cell, heading, useAdmin, query, range, type Row } from './ui'
import Cards from './Cards.vue'
import PageHeader from '../adminshell/PageHeader.vue'
import Grid from './Grid.vue'
import Plot from './Plot.vue'
import Pager from './Pager.vue'
import RangeBar from './RangeBar.vue'
const props = defineProps<{ site: string; admin: boolean }>()
const r = ref(range('monthly')),
  page = ref(1),
  tab = ref('timeline'),
  metric = ref('cost')
watch(r, () => (page.value = 1), { flush: 'sync' })
type Report = {
  summary: Row
  timeline: Row[]
  series: Row[]
  owners: Row[]
  models: Row[]
  modules: Row[]
  repositories: Row[]
  page: number
  pages: number
  classic: Row | null
  recorded: Row[]
  from: string
  to: string
}
const { result, save, busy, problem } = useAdmin<Report>(
  () => '/admin/costs?' + query(r.value, page.value),
  () => props.site,
)
const data = result.data
const classic = reactive({ hours_per_pr: '', hourly_usd: '', review_hours_per_pr: '' })
watch(
  () => data.value?.classic,
  (v) => {
    if (v) for (const key of Object.keys(classic) as (keyof typeof classic)[]) classic[key] = String(v[key])
  },
)
const summary = computed(() => {
  const s = data.value?.summary || {}
  return {
    ...s,
    ai_hours: s.ai_seconds == null ? null : Number(s.ai_seconds) / 3600,
    lines: s.added == null || s.removed == null ? null : Number(s.added) + Number(s.removed),
  }
})
const options = {
  timeline: 'Maliyet zaman çizelgesi',
  owners: 'FDE bazında',
  modules: 'Modüller',
  models: 'Modeller',
  repositories: 'Depolar',
  comparison: 'Karşılaştırma',
}
</script>
<template>
  <div class="adm-work">
    <PageHeader tab="costs">
      <template #meta><span v-if="data" class="adm-note">{{ data.from }} – {{ data.to }} · USD · UTC</span></template>
    </PageHeader>
    <RangeBar v-model="r" />
    <StateNotice variant="error" v-if="problem">{{ t(problem) }}</StateNotice>
    <StateNotice variant="loading" v-if="!data && !problem">{{ t('Yükleniyor…') }}</StateNotice>
    <template v-if="data"
      >
      <section class="cost-ledger">
        <h3>{{ t('Maliyet zaman çizelgesi') }}</h3>
        <dl>
          <div v-for="field in ['api_spend','subscription','review','prs']" :key="field">
            <dt>{{ heading(field) }}</dt><dd>{{ cell(field,data.summary[field]) }}</dd>
          </div>
        </dl>
      </section>
      <div class="adm-segment">
        <button type="button" v-for="(n, k) in options" :key="k" :aria-pressed="tab === k" @click="tab = k">
          {{ t(n) }}
        </button>
      </div>
      <template v-if="tab === 'timeline'"
        ><label class="adm-compact"
          >{{ t('Grafik ölçüsü')
          }}<select v-model="metric">
            <option v-for="k in ['tokens', 'cost', 'diff']" :key="k" :value="k">{{ heading(k) }}</option>
          </select></label
        ><Plot
          :rows="data.series"
          :fields="[metric]"
          :labels="[heading(metric)]"
          :title="t('Maliyet zaman çizelgesi')"
          bar />
        <section class="panel">
          <Grid
            :rows="data.timeline"
            :fields="[
              'key',
              'sessions',
              'tokens',
              'cost',
              'api_spend',
              'subscription',
              'added',
              'removed',
              'diff',
              'prs',
            ]"
            :title="t('Maliyet zaman çizelgesi')"
          /><Pager :page="data.page" :pages="data.pages" @change="page = $event" /></section
      ></template>
      <section v-if="tab === 'owners'" class="panel">
        <Grid
          :rows="data.owners"
          :fields="['key', 'sessions', 'ai_seconds', 'tokens', 'cost', 'api_spend', 'subscription']"
          :names="{ key: 'FDE' }"
          title="FDE"
          ><template #key="{ value }">{{ value || t('Atanmamış') }}</template></Grid
        >
      </section>
      <section v-if="tab === 'modules'" class="panel">
        <Grid
          :rows="data.modules"
          :fields="['key', 'sessions', 'ai_seconds', 'tokens', 'cost', 'share']"
          :names="{ key: heading('module') }"
          :title="t('Modüller')"
        />
      </section>
      <section v-if="tab === 'models'" class="panel">
        <Grid
          :rows="data.models"
          :fields="['key', 'input_tokens', 'output_tokens', 'tokens', 'cost', 'unpriced']"
          :names="{ key: t('Model') }"
          :title="t('Modeller')"
        />
      </section>
      <section v-if="tab === 'repositories'" class="panel">
        <Grid :rows="data.repositories" :fields="['repo', 'prs', 'per_day']" :title="t('Depolar')" />
        <p class="adm-note inset">
          {{ t('Birleştirmeler imzalı Forgejo teslimlerinden depo ve PR numarasına göre bir kez sayılır.') }}
        </p>
      </section>
      <template v-if="tab === 'comparison'"
        ><Cards
          :data="summary"
          :fields="['review', 'billed', 'subscription', 'actual']"
        />
        <section class="panel">
          <header class="adm-head">
            <h3>{{ t('Klasik SDLC hesabı') }}</h3>
          </header>
          <p class="adm-note inset">
            {{
              t(
                'Klasik maliyet = birleştirilen PR × PR başına çalışma saati × saatlik ücret. YZ yöntemine dönem aboneliği, API harcaması ve insan incelemesi dahildir. Token liste karşılığı ayrı bir senaryodur.',
              )
            }}
          </p>
          <form class="adm-form" @submit.prevent="save('/admin/costs/comparison', 'PUT', classic)">
            <label
              >{{ t('Klasik saat / PR')
              }}<input
                v-model="classic.hours_per_pr"
                type="number"
                step="any"
                min="0"
                required
                :readonly="!admin" /></label
            ><label
              >{{ t('Saatlik maliyet (USD)')
              }}<input
                v-model="classic.hourly_usd"
                type="number"
                step="any"
                min="0"
                required
                :readonly="!admin" /></label
            ><label
              >{{ t('İnceleme saati / PR')
              }}<input
                v-model="classic.review_hours_per_pr"
                type="number"
                step="any"
                min="0"
                required
                :readonly="!admin" /></label
            ><div v-if="admin" class="form-actions"><Button variant="primary" type="submit" :disabled="busy">{{ t('Hesabı kaydet') }}</Button></div>
          </form>
        </section>
        <section v-if="data.recorded?.length" class="panel">
          <header class="adm-head"><h3>{{ t('Oturumlarda kaydedilen tutarlar') }}</h3></header>
          <Grid :rows="data.recorded" :fields="['currency','sessions','amount']"
            :names="{currency:t('Para birimi'),amount:t('Tutar')}" :title="t('Oturumlarda kaydedilen tutarlar')"/>
        </section></template
      >
      <p class="adm-note">
        {{
          t(
            'Liste karşılığı, ölçülen giriş ve çıkış tokenlarına oturum tarihindeki tarifeyi uygular. Abonelik günleri takvim ayına oranlanır. Eksik ölçüm veya tarife — ile gösterilir.',
          )
        }}
        {{ heading('unpriced') }} · {{ data.summary.unpriced }}
      </p>
    </template>
  </div>
</template>

<style scoped>
.cost-ledger { display:flex; flex-wrap:wrap; align-items:center; gap:1rem; padding:1rem; border-block:1px solid var(--line) }
.cost-ledger dl { display:flex; flex-wrap:wrap; flex:1; justify-content:space-between; gap:1rem; margin:0 }
.cost-ledger dd { margin:0; font-weight:650; font-variant-numeric:tabular-nums }
.cost-ledger dt { color:var(--dim); font-size:.85rem }
</style>

<script setup lang="ts">
import { Button, StateNotice } from '../ui'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RefreshCw, Search } from 'lucide-vue-next'
import { identity, request } from '../api'
import { useLoad } from '../context'
import { t } from '../i18n'
import { usageModuleLabel } from '../navigation'
import { language } from '../preferences'
import PageHeader from '../adminshell/PageHeader.vue'
import Grid from './Grid.vue'
import Plot from './Plot.vue'
import RangeBar from './RangeBar.vue'
import { heading, query, range, type Row } from './ui'
const props = defineProps<{ site: string; growth: boolean }>()
const filter = ref(range(props.growth ? 'monthly' : 'weekly')),
  search = ref(''),
  onlineOnly = ref(false),
  view = ref('modules'),
  detailMetric = ref(props.growth ? 'users' : 'minutes')
type Report = {
  summary: Row
  users: Row[]
  timeline: Row[]
  modules: Row[]
  hours: Row[]
  habit: Row[]
  from: string
  to: string
}
const result = useLoad((signal) => {
  const global = Boolean(identity.value?.site_catalog && !props.site)
  return request<Report>(
    (global ? '/session/analytics?' : '/admin/analytics?') + query(filter.value),
    'GET',
    undefined,
    signal,
    global ? undefined : props.site,
  )
})
const data = result.data
const rows = computed(
  () =>
    data.value?.users.filter(
      (u) =>
        (!onlineOnly.value || u.current_module) &&
        [u.subject, u.display_name, u.roles, u.current_module, u.top_module]
          .join(' ')
          .toLocaleLowerCase()
          .includes(search.value.trim().toLocaleLowerCase()),
    ) || [],
)
const breakdown = computed(() => {
  if (!data.value) return []
  const src =
    view.value === 'modules'
      ? data.value.modules
      : view.value === 'hours'
        ? data.value.hours
        : view.value === 'habit'
          ? data.value.habit
          : data.value.timeline
  return src.map((r) => ({
    ...r,
    key:
      view.value === 'modules'
        ? usageModuleLabel(String(r.key))
        : view.value === 'hours'
          ? String(r.key).padStart(2, '0') + ':00'
          : view.value === 'habit'
            ? new Intl.DateTimeFormat(language.value, { weekday: 'short', timeZone: 'UTC' }).format(
                new Date(Date.UTC(2024, 0, 1 + Number(r.key))),
              )
            : r.key,
    minutes: Number(r.attention || 0) / 60,
  }))
})
const options = computed(() =>
  props.growth
    ? { modules: 'Modüller', concurrency: 'Yük', habit: 'Kullanım alışkanlığı' }
    : { modules: 'Modüle göre', hours: 'Günün saati', concurrency: 'Eşzamanlılık' },
)
const distribution = computed(() => {
  const modules = (data.value?.modules || []).map(row => ({
    label:usageModuleLabel(String(row.key)), seconds:Math.max(0,Number(row.attention)||0),
  })).filter(item => item.seconds>0).sort((a,b)=>b.seconds-a.seconds)
  const total=modules.reduce((sum,item)=>sum+item.seconds,0)
  return modules.slice(0,5).map(item=>({...item,share:100*item.seconds/total}))
})
const returning = computed(() => (data.value?.users || []).filter(user=>Number(user.active_days)>1).length)
const active = computed(() => (data.value?.users || []).filter(user=>Number(user.active_days)>0).length)
const tr = computed(() => language.value==='tr')
const title = computed(() => t(Object.entries(options.value).find(([id]) => id === view.value)?.[1] || ''))
let timer: number
onMounted(() => {
  timer = window.setInterval(() => {
    if (!document.hidden && !result.loading.value) result.refresh()
  }, 30000)
})
onBeforeUnmount(() => window.clearInterval(timer))
</script>
<template>
  <div class="adm-work">
    <PageHeader :tab="growth ? 'growth' : 'analytics'">
      <template #meta><span v-if="data" class="adm-note">{{ data.from }} – {{ data.to }} · UTC</span></template>
      <Button @click="result.refresh" :disabled="result.loading.value">
        <RefreshCw :size="14" />{{ t('Yenile') }}
      </Button>
    </PageHeader>
    <RangeBar v-model="filter" />
    <StateNotice variant="error" v-if="result.error.value">{{ t(result.error.value) }}</StateNotice>
    <StateNotice variant="loading" v-else-if="!data">{{ t('Yükleniyor…') }}</StateNotice>
    <template v-if="data">
      <section class="activity-map">
        <div>
          <h3>{{ tr ? 'Tekrar ziyaret' : 'Repeat visits' }}</h3>
          <strong>{{ returning }} / {{ active }}</strong>
          <p>{{ tr ? 'Seçilen dönemde birden fazla günde etkin olan kişilerin tüm etkin kullanıcılara oranı.'
            : 'People active on multiple days out of all active users in the selected period.' }}</p>
        </div>
        <div>
          <h3>{{ tr ? 'Odak süresinde ilk beş modül' : 'Top five modules by attention' }}</h3>
          <p v-if="!distribution.length">{{ tr ? 'Ölçülen odak süresi yok.' : 'No attention recorded.' }}</p>
          <div class="module-share" v-for="item in distribution" :key="item.label">
            <span>{{ item.label }}</span><meter min="0" max="100" :value="item.share" :aria-label="item.label" />
            <b>{{ item.share.toLocaleString(language,{maximumFractionDigits:1}) }}%</b>
          </div>
        </div>
      </section>
      <div class="adm-segment" role="group" :aria-label="t('Grafik görünümü')">
        <button type="button" v-for="(name, k) in options" :key="k" :aria-pressed="view === k" @click="view = String(k)">
          {{ t(name) }}
        </button>
      </div>
      <label v-if="view !== 'concurrency'" class="adm-compact"
        >{{ t('Grafik ölçüsü')
        }}<select v-model="detailMetric">
          <option value="minutes">{{ t('Dikkat (dk)') }}</option>
          <option value="users">{{ heading('users') }}</option>
        </select></label
      >
      <Plot
        :title="title"
        :rows="breakdown"
        :fields="[view === 'concurrency' ? 'peak' : detailMetric]"
        :labels="[
          view === 'concurrency'
            ? heading('peak')
            : detailMetric === 'users'
              ? heading('users')
              : t('Dikkat (dk)'),
        ]"
        bar
      />
      <section v-if="!growth" class="panel">
        <header class="adm-head">
          <div>
            <h3>{{ heading('users') }}</h3>
            <p class="adm-note">{{ t('{n} kullanıcı çevrimiçi', { n: Number(data.summary.online_now) }) }}</p>
          </div>
          <div class="adm-inline">
            <label class="check"
              ><input v-model="onlineOnly" type="checkbox" />{{ t('Yalnız çevrimiçi') }}</label
            ><label
              ><span><Search :size="12" /> {{ t('Ara') }}</span
              ><input v-model="search" type="search" :placeholder="t('Kullanıcı, yetki veya modül')"
            /></label>
          </div>
        </header>
        <Grid
          :rows="rows"
          :fields="[
            'display_name',
            'roles',
            'first_seen',
            'last_active',
            'sessions',
            'attention',
            'online',
            'active_days',
            'top_module',
            'current_module',
          ]"
          :title="heading('users')"
        >
          <template #display_name="{ row }"
            ><strong>{{ row.display_name }}</strong
            ><small>{{ row.subject }}</small></template
          ><template #current_module="{ value }"
            ><span class="adm-status" :class="{ on: value }">{{
              value ? usageModuleLabel(String(value)) : t('Çevrimdışı')
            }}</span></template
          >
        </Grid>
      </section>
      <p class="adm-note">
        {{
          t(
            'Çevrimiçi süre görünür sekmede ölçülür. Dikkat süresi için sekmenin odakta olması ve son 60 saniyede etkileşim gerekir. Canlı durum 90 saniyede zaman aşımına uğrar. Çakışan sekmeler kişi başına bir kez sayılır.',
          )
        }}
      </p>
    </template>
  </div>
</template>

<style scoped>
.activity-map { display:grid; grid-template-columns:minmax(12rem,1fr) minmax(0,2fr); gap:1.2rem; background:var(--panel); border-block:1px solid var(--line); padding:1.25rem }
.activity-map h3 { margin:0 0 .8rem; font-size:1rem }
.activity-map strong { font-size:2rem; font-weight:650 }
.activity-map p { font-size:.87rem; line-height:1.5; max-width:38ch; color:var(--dim) }
.module-share { display:grid; align-items:center; grid-template-columns:1fr 2fr 4rem; gap:.5rem; font-size:.88rem; padding:.25rem 0 }
.module-share b { text-align:right; font-variant-numeric:tabular-nums }
meter { width:100%; height:1.25rem; accent-color:var(--accent) }
@media(max-width:680px) { .activity-map { grid-template-columns:minmax(0,1fr) } }
</style>

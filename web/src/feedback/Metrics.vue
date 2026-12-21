<script setup lang="ts">
import { computed, ref } from 'vue'
import { number } from '../api'
import { t } from '../i18n'
import { feedbackStatus } from '../navigation'
import { states, type Entry } from './model'
import { average, fulfillment, hours, percent, type Bucket, type Period } from './metrics'
import TimeChart from './TimeChart.vue'

const props = defineProps<{ items: Entry[] }>()
const period = ref<Period>(30)
const options: Period[] = [7, 30, 90, 'all']
const data = computed(() => fulfillment(props.items, period.value))
const dates = computed(() => data.value.bins.map((b) => b.start))
const duration = (v: number | null) => hours(v, number, t('gün'), t('sa'), t('dk'))
const pct = (v: number | null) => (v === null ? '—' : number(v) + '%')
const cards = computed(() => {
  const b = data.value.total
  return [
    ['Teslim süresi', duration(average(b, 'lead')), 'Talebin açılması ile teslim arasındaki ortalama süre.'],
    [
      'Çevrim süresi',
      duration(average(b, 'cycle')),
      'Çalışmaya başlama ile teslim arasındaki ortalama süre.',
    ],
    [
      'İlk yanıt',
      duration(average(b, 'response')),
      'Talebin açılması ile ilk ekip yanıtı arasındaki ortalama süre.',
    ],
    ['Yayına alma süresi', duration(average(b, 'deploy')), 'Son test ile yayın arasındaki ortalama süre.'],
    [
      'Tamamlanan işler',
      number(b.delivered),
      'Dönem içinde teslim edilen işler. Yayın sonrası kapatma bir kez sayılır.',
    ],
    [
      'Hedef içinde',
      pct(percent(b.within, b.delivered)),
      'Kayıt açılırken geçerli olan süre hedefini karşılayan teslimlerin oranı.',
    ],
    [
      'Yeniden açılma oranı',
      pct(percent(b.reopenedIds.size, b.eligible.size)),
      'Dönemde yeniden açılan taleplerin, yeniden açılabilecek teslim edilmiş taleplere oranı.',
    ],
    [
      'Devam eden',
      number(b.flow[states.indexOf('in_progress')]),
      'Dönem sonunda üzerinde çalışılan talepler.',
    ],
  ]
})
function series(name: string, fn: (b: Bucket) => number | null) {
  return { label: t(name), values: data.value.bins.map(fn) }
}
</script>
<template>
  <section class="fb-metrics">
    <div class="fb-linehead">
      <h2>{{ t('Karşılama hızı') }}</h2>
      <div class="fb-period" role="group" :aria-label="t('Dönem')">
        <button type="button" v-for="p in options" :key="p" :aria-pressed="period === p" @click="period = p">
          {{ p === 'all' ? t('Tümü') : t('{n} gün', { n: p }) }}
        </button>
      </div>
    </div>
    <div class="fb-kpis">
      <article v-for="c in cards" :key="c[0]" class="panel" :title="t(c[2])">
        <h3>{{ t(c[0]) }}</h3>
        <strong>{{ c[1] }}</strong>
      </article>
    </div>
    <div class="fb-charts">
      <TimeChart
        :title="t('Tamamlanan işler ve yeni talepler')"
        :dates="dates"
        :series="[series('Tamamlanan işler', (b) => b.delivered), series('Yeni talepler', (b) => b.arrivals)]"
      />
      <TimeChart
        :title="t('Teslim, çevrim ve yanıt süreleri')"
        :dates="dates"
        :unit="' ' + t('sa')"
        :series="[
          series('Teslim süresi', (b) => average(b, 'lead')),
          series('Çevrim süresi', (b) => average(b, 'cycle')),
          series('İlk yanıt', (b) => average(b, 'response')),
        ]"
      />
      <TimeChart
        :title="t('Hedef içinde ve yeniden açılan')"
        :dates="dates"
        percent
        unit="%"
        :series="[
          series('Hedef içinde', (b) => percent(b.within, b.delivered)),
          series('Yeniden açılma oranı', (b) => percent(b.reopenedIds.size, b.eligible.size)),
        ]"
      />
      <TimeChart
        :title="t('Kümülatif akış')"
        :dates="dates"
        stacked
        :series="
          states.map((s, i) => ({ label: feedbackStatus(s), values: data.bins.map((b) => b.flow[i]) }))
        "
      />
    </div>
  </section>
</template>

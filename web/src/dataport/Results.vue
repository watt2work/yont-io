<script setup lang="ts">
import { Button, StateNotice } from '../ui'
import { computed, ref } from 'vue'
import { ChartNoAxesCombined, Download, SearchX } from 'lucide-vue-next'
import { number } from '../api'
import { t } from '../i18n'
import { qualityLabel } from '../navigation'
import { workbookBlob } from './workbook'
import { retrieval, statistics, tagContext, type Result } from './model'
import { compareTime, formatTime, patternFor, type DateFormat } from './time'
import ResultChart from './ResultChart.vue'

const props = defineProps<{ result: Result; format: DateFormat }>()
const chart = ref<InstanceType<typeof ResultChart>>()
const dates = ref<'preference'|'iso'>('preference')
const exportFormat = computed(() => dates.value === 'iso' ? 'iso' : props.format)
const stats = computed(() => statistics(props.result.series))
const rows = computed(() => props.result.series.flatMap(({tag, rows}) => rows.map(r => ({tag, r})))
  .sort((a,b) => compareTime(a.r.time,b.r.time)))
const working = ref(false), error = ref('')
type Cell = string | number | null
function download(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob), a = document.createElement('a')
  a.href = url; a.download = filename; a.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1500)
}
function csvCell(cell: Cell) {
  if (cell === null) return ''
  const str = typeof cell === 'string' && /^(\s*[=+@-]|[\t\r\n])/.test(cell) ? "'" + cell : String(cell)
  return '"' + str.replaceAll('"','""') + '"'
}
async function write(group: 'data'|'stats', kind: 'csv'|'xlsx'|'png') {
  if (working.value) return
  working.value = true; error.value = ''
  try {
    if (kind === 'png') {
      if (!chart.value) throw new Error('Chart unavailable')
      download(await chart.value.png(exportFormat.value), 'yont-io-dataport.png')
      return
    }
    const headers = ['Site', 'Database', 'Equipment', 'Source', 'Tag', 'Unit']
    let records: Cell[][]
    if (group === 'data') {
      headers.push('Timestamp (UTC)', 'Value', 'Quality', 'Mode')
      const raw = props.result.mode === 'raw'
      if (raw) headers.push('Epoch','Record ID','Revision')
      records = rows.value.map(({tag,r}) => [tag.site,tag.database,tag.equipment_id,tag.source,tag.name,r.unit,
        formatTime(r.time,exportFormat.value),r.value,r.quality,props.result.mode,
        ...(raw ? [r.epoch ?? null,r.record_id ?? null,r.revision ?? null] : [])])
    } else {
      headers.push('Samples','Good samples','Min','Max','Mean','Std dev (population)','Start (UTC)','End (UTC)','Mode','Interval')
      records = stats.value.map(s => [s.tag.site,s.tag.database,s.tag.equipment_id,s.tag.source,s.tag.name,s.unit,
        s.count,s.valid,s.min,s.max,s.mean,s.deviation,formatTime(props.result.start,exportFormat.value),
        formatTime(props.result.end,exportFormat.value),props.result.mode,props.result.mode === 'raw' ? null : props.result.interval])
    }
    const name = group === 'data' ? 'Dataport' : 'Dataport Statistics'
    const filename = 'yont-io-' + name.toLowerCase().replaceAll(' ','-')
    if (kind === 'xlsx') download(await workbookBlob(name, headers, records), filename + '.xlsx')
    else {
      const lines = [headers,...records].map(cells => cells.map(csvCell).join(','))
      download(new Blob(['\uFEFF', lines.join('\r\n')], {type:'text/csv;charset=utf-8'}), filename + '.csv')
    }
  } catch { error.value = 'Dosya oluşturulamadı. Yeniden deneyin.' }
  finally { working.value = false }
}
</script>
<template>
  <div class="stack dp-results">
    <section class="panel" :aria-label="t('Sonuç')">
      <header class="panel-head">
        <div><div class="dp-heading"><ChartNoAxesCombined :size="19"/><h2>{{ t('Sonuç') }}</h2></div>
          <p>{{ t(retrieval[result.mode]) }}<template v-if="result.mode !== 'raw'"> · {{ result.interval }}</template> · {{ formatTime(result.start,format) }} — {{ formatTime(result.end,format) }} UTC</p>
        </div>
        <div class="dp-export">
          <label>{{ t('Dışa aktarma tarih biçimi') }}
            <select v-model="dates"><option value="preference">{{ t('Tercihim') }} ({{ patternFor(format) }})</option><option value="iso">ISO 8601</option></select>
          </label>
          <Button v-for="(label,kind) in {csv:'CSV',xlsx:'Excel',png:'PNG'}" :key="kind" :disabled="working || !rows.length" @click="write('data',kind)"><Download :size="14"/>{{ label }}</Button>
        </div>
      </header>
      <ResultChart v-if="rows.length" ref="chart" :result="result" :format="format"/>
      <p v-else class="empty dp-empty"><SearchX :size="26" aria-hidden="true" />{{ t('Seçilen tagler için bu zaman aralığında kayıt yok.') }}</p>
      <StateNotice variant="error" v-if="error">{{ t(error) }}</StateNotice>
    </section>
    <section class="panel" :aria-label="t('İstatistikler')">
      <header class="panel-head">
        <div><h2>{{ t('İstatistikler') }}</h2><p>{{ t('Tag ve birim bazında, iyi kaliteli sayısal değerler üzerinden hesaplanır.') }}</p></div>
        <div class="dp-export"><Button v-for="(label,kind) in {csv:'CSV',xlsx:'Excel'}" :key="kind" :disabled="working || !stats.length" @click="write('stats',kind)"><Download :size="14"/>{{ label }}</Button></div>
      </header>
      <div class="table-wrap" tabindex="0"><table :aria-label="t('İstatistikler')">
        <thead><tr><th v-for="h in ['Tag adı','Birim','Kayıt sayısı','İyi kayıt','En küçük','En büyük','Ortalama','Standart sapma']" :key="h" scope="col">{{ t(h) }}</th></tr></thead>
        <tbody><tr v-for="(s,i) in stats" :key="i"><td><strong>{{ s.tag.name }}</strong><small>{{ tagContext(s.tag) }}</small></td>
          <td>{{ s.unit || '—' }}</td><td>{{ number(s.count,0) }}</td><td>{{ number(s.valid,0) }}</td><td v-for="(v,j) in [s.min,s.max,s.mean,s.deviation]" :key="j">{{ number(v,4) }}</td></tr></tbody>
      </table></div>
    </section>
    <section class="panel" :aria-label="t('İlk 25 kayıt')">
      <header class="panel-head"><div><h2>{{ t('İlk 25 kayıt') }}</h2><p>{{ t('{n} kaydın ilk {shown} satırı, zaman sırasıyla.', {n:number(rows.length,0),shown:Math.min(25,rows.length)}) }}</p></div></header>
      <div v-if="rows.length" class="table-wrap" tabindex="0"><table :aria-label="t('İlk 25 kayıt')">
        <thead><tr><th v-for="h in ['Zaman (UTC)','Tag adı','Veritabanı','Ekipman','Kaynak','Değer','Birim','Kalite']" :key="h" scope="col">{{ t(h) }}</th></tr></thead>
        <tbody><tr v-for="({tag,r},i) in rows.slice(0,25)" :key="i"><td><time :datetime="r.time">{{ formatTime(r.time,format) }}</time></td>
          <td>{{ tag.name }}</td><td>{{ tag.database }}<small>{{ tag.plant }}</small></td><td>{{ tag.equipment_id }}</td><td>{{ tag.source }}</td><td>{{ number(r.value,5) }}</td><td>{{ r.unit }}</td><td>{{ qualityLabel(r.quality) }}</td></tr></tbody>
      </table></div>
    </section>
  </div>
</template>

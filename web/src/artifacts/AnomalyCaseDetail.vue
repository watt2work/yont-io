<script setup lang="ts">
import { computed, ref } from 'vue'
import { Download } from 'lucide-vue-next'
import { language, type Language } from '../preferences'
import Tabs from '../ui/Tabs.vue'
import CaseThumbnail from './CaseThumbnail.vue'
import CfbCaseEvidence from './cfb/CaseEvidence.vue'
import { cfbMarkdown, read as cfbLabel } from './cfb/evidence'
import { cfbCaseLink, useCfbCase, type CfbScope } from './cfb/monitor'
import {
  caseMarkdown, copy, detailLabels, evidenceBadge, evidenceDescription, readinessHeading, readinessLabels,
  referenceBoundary, type AnomalyCase, type Technology,
} from './case-library'
import { downloadText } from './hydro/model'

const props = defineProps<{ item: AnomalyCase; technology: Technology; monitor?: CfbScope; directMonitor?: boolean }>()
const tab = ref('history')
const text = computed(() => props.item[language.value])
const monitor = useCfbCase(() => props.monitor, () => props.item.id)
const monitorView = computed(() => ({
  caseId: props.item.id, direct: props.directMonitor === true, data: monitor.caseData.value,
  now: monitor.now.value, loading: monitor.loading.value, error: monitor.error.value,
  verification: monitor.verification.value, verifyBusy: monitor.action.busy.value, verifyError: monitor.action.error.value,
}))
const items = computed(() => [
  { value: 'history', label: copy('History', 'Geçmiş') },
  { value: 'train', label: copy('Train', 'Eğit') },
  { value: 'performance', label: copy('Performance', 'Performans') },
  { value: 'predict', label: copy('Predict', 'Tahmin') },
  { value: 'value', label: copy('Add Value', 'Değer Kat') },
  { value: 'report', label: copy('Report', 'Rapor') },
])
function download(lang: Language) {
  const evidence = monitor.caseData.value
  const report = caseMarkdown(props.item, props.technology, lang)
  downloadText(props.item.id + '-' + lang + '.md', 'text/markdown', report + (evidence ? cfbMarkdown(evidence, monitor.now.value, lang) : ''))
}
</script>

<template>
  <div class="case-detail">
    <p class="case-boundary">{{ referenceBoundary[language] }}</p>
    <div v-if="props.monitor" class="case-monitor">
      <p><strong>{{ cfbLabel('scope') }}</strong> · <code>{{ props.monitor.site }} / {{ props.monitor.equipment }}</code></p>
      <p>{{ cfbLabel('boundary') }}</p>
      <RouterLink v-if="!directMonitor" class="button subtle" :to="cfbCaseLink(props.monitor, item.id)">
        {{ copy('Open synthetic equipment', 'Sentetik ekipmanı aç') }}
      </RouterLink>
    </div>
    <Tabs v-model="tab" :items="items">
      <template #history>
        <CaseThumbnail :case-id="item.id" detail />
        <dl class="case-context">
          <div><dt>{{ detailLabels.component[language] }}</dt><dd>{{ text.component }}</dd></div>
          <div><dt>{{ detailLabels.applicability[language] }}</dt><dd>{{ text.applicability }}</dd></div>
          <div><dt>{{ detailLabels.evidence[language] }}</dt><dd>{{ evidenceBadge(item) }}</dd></div>
          <div v-if="item.readiness">
            <dt>{{ readinessHeading[language] }}</dt><dd>{{ readinessLabels[item.readiness][language] }}</dd>
          </div>
        </dl>
        <p>{{ evidenceDescription(item) }}</p>
        <template v-if="text.chart?.trim()">
          <h4>{{ detailLabels.chart[language] }}</h4>
          <p>{{ text.chart }}</p>
        </template>
        <h4>{{ detailLabels.gap[language] }}</h4>
        <p>{{ text.gap }}</p>
        <CfbCaseEvidence v-if="props.monitor" v-bind="monitorView" :scope="props.monitor" tab="history" @retry="monitor.refresh" />
      </template>
      <template #train>
        <h4>{{ detailLabels.method[language] }}</h4>
        <p>{{ text.method }}</p>
        <h4>{{ detailLabels.signals[language] }}</h4>
        <ul class="case-signals">
          <li v-for="signal in text.signals" :key="signal">{{ signal }}</li>
        </ul>
        <CfbCaseEvidence v-if="props.monitor" v-bind="monitorView" :scope="props.monitor" tab="train"
          @retry="monitor.refresh" @verify="monitor.verify" />
      </template>
      <template #performance>
        <h4>{{ detailLabels.test[language] }}</h4>
        <p>{{ text.test }}</p>
        <CfbCaseEvidence v-if="props.monitor" v-bind="monitorView" :scope="props.monitor" tab="performance" @retry="monitor.refresh" />
      </template>
      <template #predict>
        <h4>{{ detailLabels.interpretation[language] }}</h4>
        <p>{{ text.interpretation }}</p>
        <CfbCaseEvidence v-if="props.monitor" v-bind="monitorView" :scope="props.monitor" tab="predict" @retry="monitor.refresh" />
      </template>
      <template #value>
        <h4>{{ detailLabels.value[language] }}</h4>
        <p>{{ text.value }}</p>
        <p v-if="technology === 'cfb'" class="case-boundary">{{ copy('Field value is a hypothesis to validate with operating evidence.', 'Saha değeri, işletme kanıtıyla sınanacak bir varsayımdır.') }}</p>
      </template>
      <template #report>
        <p v-if="props.monitor">{{ copy('The report includes the anonymous case and the available synthetic model evidence.', 'Rapor anonim vakayı ve mevcut sentetik model kanıtını içerir.') }}</p>
        <p v-else>{{ copy('Download the anonymous case description and its proposed validation as Markdown.', 'Anonim vaka açıklamasını ve önerilen sınamayı Markdown olarak indirin.') }}</p>
        <CfbCaseEvidence v-if="props.monitor" v-bind="monitorView" :scope="props.monitor" tab="report" @retry="monitor.refresh" />
        <div class="case-report-actions">
          <button type="button" @click="download('en')">
            <Download :size="16" aria-hidden="true" />{{ copy('Download report (English)', 'Raporu indir (İngilizce)') }}
          </button>
          <button type="button" @click="download('tr')">
            <Download :size="16" aria-hidden="true" />{{ copy('Download report (Turkish)', 'Raporu indir (Türkçe)') }}
          </button>
        </div>
      </template>
    </Tabs>
  </div>
</template>

<style scoped>
.case-detail { border-top: 1px solid var(--line); margin-top: 14px; padding-top: 12px; min-width: 0; overflow-wrap: anywhere; }
.case-detail :is(h4, p, dl, ul) { margin-block: 0 10px; }
.case-detail h4 { font-size: var(--text-base); margin-bottom: 4px; }
.case-detail .case-boundary { color: var(--muted); font-size: var(--text-sm); }
.case-monitor { border: 1px solid var(--tint-border); border-radius: 6px; background: var(--tint); padding: 8px 10px; margin-block: 10px; }
.case-monitor p { margin-block: 0 5px; }
.case-context { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 210px), 1fr)); gap: 10px 18px; }
.case-context > div { background: var(--surface); border-radius: 6px; padding: 6px 10px; min-width: 0; }
.case-context dt { color: var(--muted); font-size: var(--text-sm); }
.case-context dd { margin: 3px 0 0; }
.case-signals { display: flex; flex-wrap: wrap; gap: 6px; list-style: none; padding: 0; }
.case-signals li { padding: 3px 8px; border: 1px solid var(--line); border-radius: 5px; font-size: var(--text-sm); }
.case-report-actions { display: flex; flex-wrap: wrap; gap: 8px; }
</style>

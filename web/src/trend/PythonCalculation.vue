<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { Play, RefreshCw } from 'lucide-vue-next'
import { describeError, request } from '../api'
import { useLoad } from '../context'
import { t } from '../i18n'
import { tr } from './format'
import { useWorkspace } from './workspace'
const job = defineModel<string | null>({ default: null }),
  w = useWorkspace()
type Release = {
  id: string
  title: string
  version: string
  digest: string
  has_python: boolean
  status: string
  equipment_ids: string[]
}
type Job = {
  id: string
  state: string
  reason?: string
  result?: { samples?: { source_time: string; value: number }[] }
}
const releases = useLoad(async (s) =>
  (
    await request<{ artifacts: Release[] }>(
      '/artifacts?site_id=' + encodeURIComponent(w.scope.site_id),
      'GET',
      undefined,
      s,
      w.scope.site_id,
    )
  ).artifacts.filter(
    (a) => a.has_python && a.status === 'published' && a.equipment_ids.includes(w.scope.equipment_id),
  ),
)
const chosen = ref(''),
  signal = ref(w.view.signals[0] || ''),
  count = ref(120),
  tracked = ref(job.value || ''),
  status = ref(''),
  error = ref(''),
  busy = ref(false)
const ctrl = new AbortController()
let timer: number | undefined
onBeforeUnmount(() => {
  ctrl.abort()
  clearTimeout(timer)
})
function clearJob() {
  job.value = null
  status.value = ''
  clearTimeout(timer)
}
const release = computed(() => releases.data.value?.find((r) => r.id === chosen.value))
async function check() {
  if (!tracked.value) return
  clearTimeout(timer)
  error.value = ''
  busy.value = true
  try {
    const result = await request<Job>(
      '/artifact-jobs/' + encodeURIComponent(tracked.value),
      'GET',
      undefined,
      ctrl.signal,
      w.scope.site_id,
    )
    if (ctrl.signal.aborted) return
    status.value = result.state
    if (['queued', 'running'].includes(result.state)) {
      timer = window.setTimeout(check, 2500)
      return
    }
    if (result.state === 'succeeded' && result.result?.samples?.length) job.value = result.id
    else
      error.value =
        result.reason ||
        tr(
          'The job must return a samples array with source_time and value.',
          'İş sonucu source_time ve value içeren bir samples dizisi döndürmeli.',
        )
  } catch (e) {
    if (!ctrl.signal.aborted) error.value = t(describeError(e))
  } finally {
    busy.value = false
  }
}
async function run() {
  if (!release.value) return
  clearTimeout(timer)
  busy.value = true
  error.value = ''
  job.value = null
  try {
    const info = await request<Job>(
      '/artifacts/' + release.value.id + '/jobs',
      'POST',
      { equipment_id: w.scope.equipment_id, signal: signal.value || undefined, limit: count.value },
      ctrl.signal,
      w.scope.site_id,
    )
    if (!ctrl.signal.aborted) {
      tracked.value = info.id
      await check()
    }
  } catch (e) {
    if (!ctrl.signal.aborted) error.value = t(describeError(e))
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <div class="tw-form">
    <label
      >{{ tr('Published Python calculation', 'Yayımlanmış Python hesabı')
      }}<select v-model="chosen">
        <option value="">—</option>
        <option v-for="r in releases.data.value" :key="r.id" :value="r.id">{{ r.title }} · {{ r.version }}</option>
      </select></label
    >
    <p v-if="!releases.loading.value && !releases.data.value?.length" class="tw-hint">
      {{
        tr('No published Python calculation for this equipment.', 'Bu ekipman için yayımlanmış Python hesabı yok.')
      }}
    </p>
    <template v-if="release"
      ><label
        >{{ tr('Input signal', 'Girdi sinyali')
        }}<select v-model="signal">
          <option v-for="s in w.view.signals" :key="s">{{ s }}</option>
        </select></label
      ><label
        >{{ tr('Latest samples', 'En yeni örnek sayısı')
        }}<input v-model.number="count" type="number" min="1" max="900" /></label
      ><button
        type="button"
        :disabled="busy || status === 'running' || status === 'queued' || count < 1 || count > 900"
        @click="run"
      >
        <Play />{{ tr('Run calculation', 'Hesabı çalıştır') }}
      </button></template
    >
    <label
      >{{ tr('Completed job ID', 'Tamamlanmış iş kimliği')
      }}<input v-model.trim="tracked" @input="clearJob" /></label
    ><button type="button" :disabled="!tracked || busy" @click="check">
      <RefreshCw />{{ tr('Check result', 'Sonucu kontrol et') }}
    </button>
    <p v-if="status" role="status">{{ status }}</p>
    <p v-if="error || releases.error.value" class="tw-alert" role="alert">
      {{ error || t(releases.error.value) }}
    </p>
  </div>
</template>

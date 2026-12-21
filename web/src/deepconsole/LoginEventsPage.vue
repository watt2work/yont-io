<script setup lang="ts">
import { History, RefreshCw, TriangleAlert } from 'lucide-vue-next'
import { onBeforeUnmount, ref, watch } from 'vue'
import { listLoginEvents, type LoginEvent } from '../accessApi'
import { t } from '../i18n'
import { Badge, Button, PageHeader } from '../ui'
import { actionLabel, actionTone, dateTime, methodLabel } from './format'
import Pager from './Pager.vue'

const page = ref(1)
const size = ref(25)
const rows = ref<LoginEvent[]>([])
const total = ref(0)
const loading = ref(true)
const failed = ref(false)

let controller: AbortController | undefined
async function load() {
  controller?.abort()
  const mine = new AbortController()
  controller = mine
  loading.value = true
  failed.value = false
  try {
    const result = await listLoginEvents(page.value, size.value, mine.signal)
    if (mine.signal.aborted) return
    rows.value = result.items
    total.value = result.total
  } catch {
    if (!mine.signal.aborted) failed.value = true
  } finally {
    if (!mine.signal.aborted) loading.value = false
  }
}
watch([page, size], load, { immediate: true })
watch(size, () => { page.value = 1 })
onBeforeUnmount(() => controller?.abort())

const th = 'border-b border-line px-3.5 py-2.5 text-xs font-semibold text-muted-foreground'
</script>

<template>
  <div class="grid content-start gap-5">
    <PageHeader :title="t('Giriş olayları')" :description="t('Kod gönderimleri, başarılı ve başarısız girişler, hesap değişiklikleri.')" class="!mb-0">
      <Button variant="subtle" size="icon" :aria-label="t('Yenile')" :disabled="loading" @click="load">
        <RefreshCw :size="15" :class="{ 'animate-spin': loading }" aria-hidden="true" />
      </Button>
    </PageHeader>

    <div class="grid content-start gap-4">
      <div class="overflow-hidden rounded-lg border border-line bg-card">
        <div v-if="failed" class="grid justify-items-center gap-3 px-4 py-14 text-center" role="alert">
          <TriangleAlert :size="28" class="text-danger" aria-hidden="true" />
          <p class="text-md text-muted-foreground">{{ t('Olaylar yüklenemedi.') }}</p>
          <Button @click="load">{{ t('Yeniden dene') }}</Button>
        </div>
        <div v-else-if="!loading && !rows.length" class="grid justify-items-center gap-3 px-4 py-14 text-center">
          <History :size="28" class="text-muted-foreground" aria-hidden="true" />
          <p class="text-md font-semibold">{{ t('Henüz giriş olayı yok.') }}</p>
        </div>
        <div v-else class="overflow-x-auto" :aria-busy="loading">
          <table class="w-full border-collapse text-left text-base">
            <thead>
              <tr class="bg-sidebar">
                <th scope="col" :class="[th, 'hidden sm:table-cell']">{{ t('Zaman') }}</th>
                <th scope="col" :class="th">{{ t('Olay') }}</th>
                <th scope="col" :class="th">{{ t('Kullanıcı') }}</th>
                <th scope="col" :class="[th, 'hidden sm:table-cell']">{{ t('Yöntem') }}</th>
                <th scope="col" :class="[th, 'hidden md:table-cell']">IP</th>
              </tr>
            </thead>
            <tbody :class="{ 'opacity-60 transition-opacity': loading && rows.length }">
              <template v-if="loading && !rows.length">
                <tr v-for="n in 8" :key="n" aria-hidden="true">
                  <td v-for="c in 5" :key="c" :class="['border-b border-line px-4 py-4', c === 1 ? 'hidden sm:table-cell' : c === 4 ? 'hidden sm:table-cell' : c === 5 ? 'hidden md:table-cell' : '']">
                    <span class="block h-4 w-3/5 animate-pulse rounded bg-surface" />
                  </td>
                </tr>
              </template>
              <tr v-for="(event, index) in rows" :key="event.at + event.subject + index" class="hover:bg-surface">
                <td class="hidden border-b border-line px-3.5 py-2.5 whitespace-nowrap text-muted-foreground sm:table-cell">
                  <time :datetime="event.at">{{ dateTime(event.at) }}</time>
                </td>
                <td class="border-b border-line px-3.5 py-2.5">
                  <Badge :variant="actionTone(event.action)">{{ actionLabel(event.action) }}</Badge>
                  <time class="mt-1.5 block text-xs text-muted-foreground sm:hidden" :datetime="event.at">{{ dateTime(event.at) }}</time>
                </td>
                <td class="border-b border-line px-3.5 py-2.5">
                  <RouterLink
                    v-if="event.subject"
                    :to="{ name: 'deep-console-user', params: { subject: event.subject } }"
                    class="rounded-sm font-semibold focus-visible:outline-3 focus-visible:outline-ring"
                  >{{ event.email || event.subject }}</RouterLink>
                  <span v-else>{{ event.email || '—' }}</span>
                </td>
                <td class="hidden border-b border-line px-3.5 py-2.5 text-muted-foreground sm:table-cell">{{ event.method ? methodLabel(event.method) : '—' }}</td>
                <td class="hidden border-b border-line px-3.5 py-2.5 font-mono text-sm text-muted-foreground md:table-cell">{{ event.ip || '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <Pager :page="page" :size="size" :total="total" :busy="loading" @page="page = $event" @size="size = $event" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { Button, StateNotice, toast } from '../ui'
import { computed, inject, nextTick, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import { ChartNoAxesCombined, Columns3, Inbox, List, MessageSquarePlus, Paperclip, RefreshCw } from 'lucide-vue-next'
import { describeError, identity, request, session, utc } from '../api'
import { manifestKey, useLoad, useScope } from '../context'
import { t } from '../i18n'
import { locale } from '../preferences'
import { feedbackStatus } from '../navigation'
import Breakdowns from '../feedback/Breakdowns.vue'
import Actions from '../feedback/Actions.vue'
import Composer from '../feedback/Composer.vue'
import ItemDialog from '../feedback/ItemDialog.vue'
import Metrics from '../feedback/Metrics.vue'
import { categories, moduleName, money, states, type Detail, type Entry, type Site } from '../feedback/model'
import '../feedback/feedback.css'

const props = defineProps<{ sites?: Site[]; incomplete?: boolean }>()
const manifest = inject(manifestKey)
const { siteId, siteAsset } = useScope()
const route = useRoute(),
  router = useRouter()
const scopeSites = computed<Site[]>(
  () =>
    props.sites ??
    (siteId.value
      ? [{ id: siteId.value, name: siteAsset.value?.name || siteId.value, roles: session.value?.roles, modules: manifest?.value ?? [] }]
      : []),
)
const load = useLoad(async (signal) => {
  const sites = scopeSites.value.map((s) => s.id)
  const results = await Promise.allSettled(
    sites.map(async (site) => {
      const items: Entry[] = []
      const q = new URLSearchParams({ site_id: site, limit: '500' })
      while (!signal.aborted) {
        const page = await request<{ items: Entry[]; next?: { before: string; before_id: string } | null }>(
          '/feedback?' + q,
          'GET',
          undefined,
          signal,
          site,
        )
        items.push(...page.items)
        if (!page.next) break
        q.set('before', page.next.before)
        q.set('before_id', page.next.before_id)
      }
      return items
    }),
  )
  const items: Entry[] = []
  const missing: string[] = []
  results.forEach((result, i) => {
    if (result.status === 'fulfilled') items.push(...result.value)
    else missing.push(sites[i])
  })
  items.sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at) || b.id.localeCompare(a.id))
  return { items, missing }
})
const rows = computed(() => load.data.value?.items ?? [])
const views = [
  { id: 'list', name: 'Liste', icon: List },
  { id: 'kanban', name: 'Kanban', icon: Columns3 },
  { id: 'metrics', name: 'Metrikler', icon: ChartNoAxesCombined },
] as const
const view = ref<'list' | 'kanban' | 'metrics'>('list')
const page = ref(1),
  perPage = 30
const pages = computed(() => Math.max(1, Math.ceil(rows.value.length / perPage))),
  visible = computed(() => rows.value.slice((page.value - 1) * perPage, page.value * perPage))
watch(pages, (p) => {
  page.value = Math.min(p, page.value)
})
const notice = ref(''),
  error = ref(''),
  starting = ref(''),
  action = ref<'detail' | 'ask' | 'alarm' | 'edit' | 'delete' | 'status'>('detail')
const selected = ref<{ id: string; site: string }>()
const detail = useLoad((signal) =>
  selected.value
    ? request<Detail>('/feedback/' + selected.value.id, 'GET', undefined, signal, selected.value.site)
    : Promise.resolve(undefined),
)
watch(
  () => action.value === 'detail' && detail.data.value?.blobs.some((blob) => blob.scan_state === 'pending'),
  (pending, _, cleanup) => {
    if (pending) {
      const timer = window.setInterval(() => {
        if (!document.hidden) detail.refresh()
      }, 6000)
      cleanup(() => window.clearInterval(timer))
    }
  },
)
watch(
  () => [route.query.item, siteId.value],
  ([id, site]) => {
    selected.value = typeof id === 'string' && typeof site === 'string' && site ? { id, site } : undefined
    action.value = 'detail'
  },
  { immediate: true },
)
const composing = computed(() => route.query.compose === '1')
let closing = false
const editorOpen = computed(() => composing.value || Boolean(selected.value && action.value === 'edit'))
onBeforeRouteLeave(() => !editorOpen.value || closing)
onBeforeRouteUpdate((to, from) => !editorOpen.value || closing || to.fullPath === from.fullPath)
const launch = ref<HTMLElement | null>(null)
function openComposer() {
  launch.value = document.activeElement as HTMLElement
  void router.push({
    name: 'feedback',
    query: { ...route.query, compose: '1', from: 'feedback', item: undefined },
  })
}
function closeComposer() {
  const { compose, from, kind, ...query } = route.query
  closing = true
  void router.replace({ path: route.path, query }).finally(() => {
    closing = false
    void nextTick(() =>
      (launch.value?.isConnected ? launch.value : document.querySelector<HTMLElement>('.fb-new'))?.focus(),
    )
  })
}
function openItem(row: Entry, which: typeof action.value) {
  error.value = ''
  notice.value = ''
  action.value = which
  selected.value = { id: row.id, site: row.site_id }
}
function closeItem() {
  selected.value = undefined
  if (route.query.item) void router.replace({ path: route.path, query: { ...route.query, item: undefined } })
}
const shortDate = computed(
  () =>
    new Intl.DateTimeFormat(locale.value, {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
      timeZone: 'UTC',
    }),
)
const roles = (site: string) => scopeSites.value.find((s) => s.id === site)?.roles ?? []
const admin = (site: string) => roles(site).includes('admin')
const work = (site: string) => admin(site) || roles(site).includes('fde')
const canEdit = (r: Entry) => admin(r.site_id) || r.owner === identity.value?.subject
const siteName = (site: string) => scopeSites.value.find((s) => s.id === site)?.name ?? site
function cost(row: Entry) {
  const amounts = (row.costs ?? []).map((c) => money(c.total, c.currency))
  if (row.cost_pending) amounts.push(t('Maliyet bekleniyor'))
  return amounts.join(' + ') || '—'
}
async function start(row: Entry) {
  if (starting.value) return
  error.value = ''
  starting.value = row.id
  try {
    await request('/feedback/' + row.id + '/fde', 'POST', undefined, undefined, row.site_id)
    await router.push({
      name: 'admin',
      params: { tab: 'development' },
      query: { site: row.site_id, feedback: row.id },
    })
  } catch (cause) {
    error.value = describeError(cause)
  } finally {
    starting.value = ''
  }
}
function refreshItem() {
  detail.refresh()
  load.refresh()
}
function afterDelete() {
  closeItem()
  load.refresh()
  toast(t('Geri bildirim silindi.'), { variant: 'success' })
}
</script>
<template>
  <div class="fb-workspace">
    <Breakdowns :items="rows" :sites="scopeSites" />
    <section class="fb-board">
      <div class="fb-toolbar">
        <nav class="fb-tabs" :aria-label="t('Geri bildirim görünümleri')">
          <button type="button" v-for="v in views" :key="v.id" :aria-pressed="view === v.id" @click="view = v.id">
            <component :is="v.icon" :size="16" />{{ t(v.name) }}
          </button>
        </nav>
        <div class="fb-actions">
          <Button variant="ghost" size="icon" :aria-label="t('Yenile')" :title="t('Yenile')" @click="load.refresh">
            <RefreshCw :size="16" />
          </Button>
          <button type="button" class="primary fb-new" @click="openComposer">
            <MessageSquarePlus :size="16" />{{ t('Yeni geri bildirim') }}
          </button>
        </div>
      </div>
      <StateNotice variant="error" v-if="error || detail.error.value || load.error.value">
        {{ t(error || detail.error.value || load.error.value) }}
      </StateNotice>
      <StateNotice v-if="incomplete || load.data.value?.missing.length">
        {{ t('Bazı tesislerin geri bildirimleri yüklenemedi.') }}
        {{ load.data.value?.missing.map(siteName).join(', ') }}
        <Button @click="load.refresh">{{ t('Yeniden dene') }}</Button>
      </StateNotice>
      <p v-if="load.loading.value && !load.data.value" class="empty" role="status">
        {{ t('Kayıtlar yükleniyor…') }}
      </p>
      <template v-else-if="view === 'list'">
        <div class="panel fb-table table-wrap" tabindex="0">
          <table :aria-label="t('Geri bildirim kayıtları')">
            <thead>
              <tr>
                <th
                  v-for="c in [
                    'Tarih',
                    'Modül',
                    'Kategori',
                    'Başlık',
                    'Gönderen',
                    'FDE',
                    'Durum',
                    'Maliyet',
                    'İşlemler',
                  ]"
                  :key="c"
                  scope="col"
                >
                  {{ t(c) }}
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in visible" :key="r.site_id + '/' + r.id" :data-feedback="r.id">
                <td>
                  <time :datetime="r.created_at" :title="utc(r.created_at) + ' UTC'">{{
                    shortDate.format(new Date(r.created_at))
                  }}</time>
                </td>
                <td>
                  {{ moduleName(r.module, scopeSites)
                  }}<small v-if="!siteId">{{ siteName(r.site_id) }}</small>
                </td>
                <td>{{ t(categories[r.kind] || r.kind) }}</td>
                <td class="fb-subject">
                  <button type="button" @click="openItem(r, 'detail')">{{ r.title }}</button><span v-if="r.attachment_count" class="fb-clip"
                    ><Paperclip :size="12" />{{ r.attachment_count }}</span
                  >
                </td>
                <td>{{ r.submitted_by || r.owner }}</td>
                <td>
                  <button type="button"
                    v-if="admin(r.site_id)"
                    class="fb-fde"
                    :disabled="!!starting"
                    :aria-label="t('FDE çalışmasını başlat') + ' · ' + r.title"
                    @click="start(r)"
                  >
                    FDE</button
                  ><small v-if="r.fde">{{ r.fde }}</small
                  ><span v-else-if="!admin(r.site_id)">—</span>
                </td>
                <td>
                  <button type="button"
                    v-if="work(r.site_id)"
                    class="fb-status"
                    :data-state="r.status"
                    @click="openItem(r, 'status')"
                  >
                    {{ feedbackStatus(r.status) }}</button
                  ><span v-else class="fb-status" :data-state="r.status">{{ feedbackStatus(r.status) }}</span>
                </td>
                <td class="fb-cost">{{ cost(r) }}</td>
                <td>
                  <Actions
                    :item="r"
                    :admin="admin(r.site_id)"
                    :work="work(r.site_id)"
                    :edit="canEdit(r)"
                    @action="openItem(r, $event)"
                  />
                </td>
              </tr>
            </tbody>
          </table>
          <p v-if="!rows.length" class="empty fb-empty"><Inbox :size="26" aria-hidden="true" />{{ t('Geri bildirim kaydı yok.') }}</p>
        </div>
        <div v-if="pages > 1" class="fb-pagination">
          <Button :disabled="page === 1" @click="page--">{{ t('Geri') }}</Button><span>{{ page }} / {{ pages }}</span
          ><Button :disabled="page === pages" @click="page++">{{ t('İleri') }}</Button>
        </div>
      </template>
      <div v-else-if="view === 'kanban'" class="fb-kanban" :aria-label="t('Kanban')">
        <section
          v-for="(state, i) in states"
          :key="state"
          class="fb-lane"
          :style="{ '--lane': 'var(--fb-c' + i + ')' }"
        >
          <h3>
            {{ feedbackStatus(state) }}<small>{{ rows.filter((r) => r.status === state).length }}</small>
          </h3>
          <article
            v-for="r in rows.filter((r) => r.status === state)"
            :key="r.site_id + '/' + r.id"
            class="panel"
          >
            <small>{{ moduleName(r.module, scopeSites) }} · {{ t(categories[r.kind]) }}</small
            ><button type="button" class="fb-card-title" @click="openItem(r, 'detail')">{{ r.title }}</button
            ><small>{{ r.submitted_by || r.owner }} · {{ siteName(r.site_id) }}</small>
            <div class="fb-kanban-work">
              <button type="button" v-if="admin(r.site_id)" class="fb-fde" :disabled="!!starting" @click="start(r)">
                FDE</button
              ><Button variant="subtle" v-if="work(r.site_id)" @click="openItem(r, 'status')">
                {{ t('İşi güncelle') }}
              </Button>
            </div>
            <Actions
              :item="r"
              :admin="admin(r.site_id)"
              :work="work(r.site_id)"
              :edit="canEdit(r)"
              @action="openItem(r, $event)"
            />
          </article>
        </section>
      </div>
      <Metrics v-else :items="rows" />
    </section>
    <Composer
      v-if="composing"
      :sites="scopeSites"
      :site="siteId"
      @close="closeComposer"
      @saved="load.refresh"
    />
    <template v-else-if="selected && detail.data.value">
      <Composer
        v-if="action === 'edit'"
        :key="selected.id"
        :sites="scopeSites"
        :site="selected.site"
        :item="detail.data.value"
        @close="closeItem"
        @saved="load.refresh"
      />
      <ItemDialog
        v-else
        :key="selected.id + '/' + action"
        :item="detail.data.value"
        :action="action"
        :admin="admin(selected.site)"
        :work="work(selected.site)"
        :sites="scopeSites"
        @close="closeItem"
        @changed="refreshItem"
        @deleted="afterDelete"
      />
    </template>
  </div>
</template>

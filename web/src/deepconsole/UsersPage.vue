<script setup lang="ts">
import { RefreshCw, Search, SearchX, TriangleAlert, X } from 'lucide-vue-next'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { type AccessUser, listUsers } from '../accessApi'
import { t } from '../i18n'
import { roleLabel } from '../navigation'
import { Badge, Button, Input, PageHeader } from '../ui'
import { ago, dateTime, methodLabel } from './format'
import OnlineBadge from './OnlineBadge.vue'
import PlatformGrantDialog from './PlatformGrantDialog.vue'
import Pager from './Pager.vue'
import UserCell from './UserCell.vue'

const route = useRoute()
const router = useRouter()
const one = (value: unknown) => (typeof value === 'string' ? value : '')
const search = ref(one(route.query.q))
const applied = ref(search.value)
const status = ref(one(route.query.status))
const method = ref(one(route.query.method))
const page = ref(Math.max(1, Number(one(route.query.page)) || 1))
const size = ref([10, 25, 50, 100].includes(Number(one(route.query.size))) ? Number(one(route.query.size)) : 25)
const rows = ref<AccessUser[]>([])
const total = ref(0)
const loading = ref(true)
const failed = ref(false)
const filtered = computed(() => Boolean(applied.value || status.value || method.value))

let debounce = 0
watch(search, value => {
  window.clearTimeout(debounce)
  debounce = window.setTimeout(() => {
    if (value.trim() !== applied.value) {
      applied.value = value.trim()
      page.value = 1
    }
  }, 280)
})
onBeforeUnmount(() => window.clearTimeout(debounce))
watch([status, method, size], () => { page.value = 1 })

let controller: AbortController | undefined
async function load() {
  controller?.abort()
  const mine = new AbortController()
  controller = mine
  loading.value = true
  failed.value = false
  const query = { q: applied.value, status: status.value, method: method.value, page: page.value, size: size.value }
  void router.replace({
    query: {
      ...(query.q && { q: query.q }),
      ...(query.status && { status: query.status }),
      ...(query.method && { method: query.method }),
      ...(query.page > 1 && { page: String(query.page) }),
      ...(query.size !== 25 && { size: String(query.size) }),
    },
  })
  try {
    const result = await listUsers(query, mine.signal)
    if (mine.signal.aborted) return
    rows.value = result.items
    total.value = result.total
  } catch {
    if (!mine.signal.aborted) failed.value = true
  } finally {
    if (!mine.signal.aborted) loading.value = false
  }
}
watch([applied, status, method, page, size], load, { immediate: true })
onBeforeUnmount(() => controller?.abort())

function reset() {
  search.value = ''
  applied.value = ''
  status.value = ''
  method.value = ''
}
function lastSignIn(user: AccessUser) {
  return user.platform_admin && user.email && !user.methods.length && !user.last_login_at
    ? t('İlk giriş bekleniyor') : ago(user.last_login_at)
}
const selectClass =
  'min-h-[var(--control-md)] rounded-md border border-input bg-surface px-3 py-1.5 text-base text-foreground focus-visible:outline-3 focus-visible:outline-offset-3 focus-visible:outline-ring'
</script>

<template>
  <div class="grid content-start gap-5">
    <PageHeader :title="t('Kullanıcılar')" :description="t('Hesapları, giriş yöntemlerini ve erişim yetkilerini yönetin.')" class="!mb-0">
      <PlatformGrantDialog @granted="load" />
    </PageHeader>

    <div class="grid content-start gap-4">
      <form class="flex flex-wrap items-center gap-3" role="search" @submit.prevent="applied = search.trim()">
        <div class="relative min-w-[220px] flex-1 sm:max-w-sm">
          <Search :size="16" class="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
          <Input v-model="search" type="search" class="!pl-9" :aria-label="t('Kullanıcı ara')" :placeholder="t('Ad veya e-posta ara')" />
        </div>
        <select v-model="status" :class="selectClass" :aria-label="t('Durum')">
          <option value="">{{ t('Tüm durumlar') }}</option>
          <option value="active">{{ t('Etkin') }}</option>
          <option value="disabled">{{ t('Devre dışı') }}</option>
        </select>
        <select v-model="method" :class="selectClass" :aria-label="t('Giriş yöntemi')">
          <option value="">{{ t('Tüm yöntemler') }}</option>
          <option value="email">{{ t('E-posta') }}</option>
          <option value="google">Google</option>
        </select>
        <Button v-if="filtered" type="button" variant="ghost" @click="reset"><X :size="14" aria-hidden="true" />{{ t('Süzgeçleri temizle') }}</Button>
        <Button type="button" variant="subtle" size="icon" class="ml-auto" :aria-label="t('Yenile')" :disabled="loading" @click="load">
          <RefreshCw :size="15" :class="{ 'animate-spin': loading }" aria-hidden="true" />
        </Button>
      </form>

      <div class="overflow-hidden rounded-lg border border-line bg-card">
        <div v-if="failed" class="grid justify-items-center gap-3 px-4 py-14 text-center" role="alert">
          <TriangleAlert :size="28" class="text-danger" aria-hidden="true" />
          <p class="text-md text-muted-foreground">{{ t('Kullanıcılar yüklenemedi.') }}</p>
          <Button @click="load">{{ t('Yeniden dene') }}</Button>
        </div>
        <div v-else-if="!loading && !rows.length" class="grid justify-items-center gap-3 px-4 py-14 text-center">
          <SearchX :size="28" class="text-muted-foreground" aria-hidden="true" />
          <p class="text-md font-semibold">{{ t('Eşleşen kullanıcı yok.') }}</p>
          <p class="text-base text-muted-foreground">{{ t('Arama sözcüğünü veya süzgeçleri değiştirin.') }}</p>
          <Button v-if="filtered" @click="reset">{{ t('Süzgeçleri temizle') }}</Button>
        </div>
        <div v-else class="overflow-x-auto" :aria-busy="loading">
          <table class="w-full border-collapse text-left text-base">
            <thead>
              <tr class="bg-sidebar">
                <th scope="col" class="border-b border-line px-3.5 py-2.5 text-xs font-semibold text-muted-foreground">{{ t('Kullanıcı') }}</th>
                <th scope="col" class="hidden border-b border-line px-3.5 py-2.5 text-xs font-semibold text-muted-foreground md:table-cell">{{ t('Roller') }}</th>
                <th scope="col" class="border-b border-line px-3.5 py-2.5 text-xs font-semibold text-muted-foreground">{{ t('Durum') }}</th>
                <th scope="col" class="hidden border-b border-line px-3.5 py-2.5 text-xs font-semibold text-muted-foreground lg:table-cell">{{ t('Yöntemler') }}</th>
                <th scope="col" class="hidden border-b border-line px-3.5 py-2.5 text-xs font-semibold text-muted-foreground sm:table-cell">{{ t('Son giriş') }}</th>
              </tr>
            </thead>
            <tbody :class="{ 'opacity-60 transition-opacity': loading && rows.length }">
              <template v-if="loading && !rows.length">
                <tr v-for="n in 6" :key="n" aria-hidden="true">
                  <td v-for="c in 5" :key="c" :class="['border-b border-line px-4 py-4', c === 2 ? 'hidden md:table-cell' : c === 4 ? 'hidden lg:table-cell' : c === 5 ? 'hidden sm:table-cell' : '']">
                    <span class="block h-4 animate-pulse rounded bg-surface" :style="{ width: c === 1 ? '70%' : '50%' }" />
                  </td>
                </tr>
              </template>
              <tr
                v-for="user in rows"
                :key="user.subject"
                class="group relative cursor-pointer transition-colors hover:bg-surface focus-within:bg-surface"
                @click="router.push({ name: 'deep-console-user', params: { subject: user.subject } })"
              >
                <td class="border-b border-line px-3.5 py-2.5">
                  <RouterLink
                    :to="{ name: 'deep-console-user', params: { subject: user.subject } }"
                    class="block rounded-md text-inherit focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-ring"
                    @click.stop
                  >
                    <UserCell :name="user.display_name" :email="user.email" />
                  </RouterLink>
                  <p class="mt-1.5 ml-12 text-xs text-muted-foreground sm:hidden">{{ lastSignIn(user) }}</p>
                </td>
                <td class="hidden border-b border-line px-3.5 py-2.5 md:table-cell">
                  <div class="flex flex-wrap gap-1.5">
                    <Badge v-if="user.platform_admin" variant="info">{{ t('Platform yöneticisi') }}</Badge>
                    <Badge v-for="role in user.roles.slice(0, 2)" :key="role">{{ roleLabel(role) }}</Badge>
                    <Badge v-if="user.roles.length > 2">+{{ user.roles.length - 2 }}</Badge>
                    <span v-if="!user.roles.length && !user.platform_admin" class="text-muted-foreground">—</span>
                  </div>
                </td>
                <td class="border-b border-line px-3.5 py-2.5">
                  <div class="flex flex-wrap items-center gap-1.5">
                    <Badge :variant="user.status === 'active' ? 'default' : 'danger'">{{ user.status === 'active' ? t('Etkin') : t('Devre dışı') }}</Badge>
                    <OnlineBadge v-if="user.online" online />
                  </div>
                </td>
                <td class="hidden border-b border-line px-3.5 py-2.5 text-muted-foreground lg:table-cell">
                  {{ user.methods.map(methodLabel).join(', ') || '—' }}
                </td>
                <td class="hidden border-b border-line px-3.5 py-2.5 text-muted-foreground sm:table-cell" :title="dateTime(user.last_login_at)">
                  {{ lastSignIn(user) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <Pager :page="page" :size="size" :total="total" :busy="loading" @page="page = $event" @size="size = $event" />
    </div>
  </div>
</template>

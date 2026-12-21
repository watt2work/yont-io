<script setup lang="ts">
import { ArrowLeft, CircleCheck, KeyRound, LogOut, Monitor, Pencil, Plus, TriangleAlert, X } from 'lucide-vue-next'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { AccessError, patchUser, revokeSessions, type UserDetail, userDetail } from '../accessApi'
import { identity } from '../api'
import { t } from '../i18n'
import { roleLabel } from '../navigation'
import { AlertDialog, Badge, Button, Dialog, Field, Input, PageHeader, toast } from '../ui'
import { actionLabel, actionTone, agentLabel, ago, assignableRoles, dateTime, methodLabel } from './format'
import OnlineBadge from './OnlineBadge.vue'

const route = useRoute()
const subject = computed(() => String(route.params.subject))
const detail = ref<UserDetail>()
const loading = ref(true)
const failure = ref<'' | 'missing' | 'error'>('')
const saving = ref(false)
const isMe = computed(() => identity.value?.subject === subject.value)

let controller: AbortController | undefined
async function load(quiet = false) {
  controller?.abort()
  const mine = new AbortController()
  controller = mine
  if (!quiet) {
    loading.value = true
    detail.value = undefined
  }
  failure.value = ''
  try {
    const result = await userDetail(subject.value, mine.signal)
    if (!mine.signal.aborted) detail.value = result
  } catch (cause) {
    if (!mine.signal.aborted) failure.value = cause instanceof AccessError && cause.status === 404 ? 'missing' : 'error'
  } finally {
    if (!mine.signal.aborted) loading.value = false
  }
}
watch(subject, () => load(), { immediate: true })
onBeforeUnmount(() => controller?.abort())

const guard = (cause: unknown) =>
  cause instanceof AccessError && cause.status === 409
    ? t('Bu işlem yapılamaz: son platform yöneticisi korunur ve kendi hesabınızı devre dışı bırakamazsınız.')
    : t('İşlem tamamlanamadı. Tekrar deneyin.')

async function apply(patch: Parameters<typeof patchUser>[1], done: string) {
  saving.value = true
  try {
    await patchUser(subject.value, patch)
    toast(done, { variant: 'success' })
    await load(true)
    return true
  } catch (cause) {
    toast(guard(cause), { variant: 'danger' })
    return false
  } finally {
    saving.value = false
  }
}

// Status switch: disabling asks first, enabling is immediate.
const confirmDisable = ref(false)
function toggleStatus() {
  if (!detail.value) return
  if (detail.value.user.status === 'active') confirmDisable.value = true
  else void apply({ status: 'active' }, t('Hesap etkinleştirildi.'))
}

const confirmRevoke = ref(false)
async function revoke() {
  saving.value = true
  try {
    const result = await revokeSessions(subject.value)
    toast(t('{n} oturum sonlandırıldı.', { n: result.revoked }), { variant: 'success' })
    await load(true)
  } catch (cause) {
    toast(guard(cause), { variant: 'danger' })
  } finally {
    saving.value = false
  }
}

// Access editor.
const editing = ref(false)
const draftRoles = ref<string[]>([])
const draftSites = ref<string[]>([])
const draftAdmin = ref(false)
const siteInput = ref('')
const roleChoices = computed(() => [...new Set([...assignableRoles, ...(detail.value?.user.roles ?? [])])])
const siteSuggestions = computed(() => Object.entries(identity.value?.site_catalog ?? {}))
function openEditor() {
  if (!detail.value) return
  draftRoles.value = [...detail.value.user.roles]
  draftSites.value = [...detail.value.user.sites]
  draftAdmin.value = detail.value.user.platform_admin
  siteInput.value = ''
  editing.value = true
}
function addSite() {
  const value = siteInput.value.trim()
  if (value && !draftSites.value.includes(value)) draftSites.value.push(value)
  siteInput.value = ''
}
async function saveAccess() {
  addSite()
  if (await apply({ roles: draftRoles.value, sites: draftSites.value, platform_admin: draftAdmin.value }, t('Erişim güncellendi.'))) editing.value = false
}
const quota = ref('')
watch(detail, current => { quota.value = String(current?.user.ai_daily_quota ?? '') })
const quotaValue = computed(() => Number(quota.value))
const quotaValid = computed(() => Number.isInteger(quotaValue.value) && quotaValue.value >= 1 && quotaValue.value <= 1000)
async function saveQuota(value: number | null) {
  if (!saving.value && (value === null || quotaValid.value))
    await apply({ ai_daily_quota: value }, t('Yapay zekâ kotası kaydedildi.'))
}

const siteName = (id: string) => identity.value?.site_catalog?.[id] ?? id
</script>

<template>
  <div class="grid content-start gap-6">
    <RouterLink
      :to="{ name: 'deep-console-users' }"
      class="inline-flex w-fit items-center gap-2 rounded-md text-base text-muted-foreground hover:text-foreground focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-ring"
    >
      <ArrowLeft :size="15" aria-hidden="true" />{{ t('Kullanıcılar') }}
    </RouterLink>

    <div v-if="loading" class="grid gap-4" role="status" :aria-label="t('Yükleniyor…')">
      <div class="h-28 animate-pulse rounded-lg border border-line bg-card" />
      <div class="grid gap-4 lg:grid-cols-2">
        <div class="h-56 animate-pulse rounded-lg border border-line bg-card" />
        <div class="h-56 animate-pulse rounded-lg border border-line bg-card" />
      </div>
    </div>
    <div v-else-if="failure" class="grid justify-items-center gap-3 rounded-lg border border-line bg-card px-4 py-14 text-center" role="alert">
      <TriangleAlert :size="28" :class="failure === 'error' ? 'text-danger' : 'text-muted-foreground'" aria-hidden="true" />
      <p class="text-md">{{ failure === 'missing' ? t('Kullanıcı bulunamadı.') : t('Kullanıcı yüklenemedi.') }}</p>
      <Button v-if="failure === 'error'" @click="load()">{{ t('Yeniden dene') }}</Button>
    </div>

    <template v-else-if="detail">
      <PageHeader :title="detail.user.display_name || detail.user.email || detail.user.subject" :description="detail.user.email || undefined">
        <template #meta>
          <OnlineBadge :online="detail.user.online" />
          <Badge :variant="detail.user.status === 'active' ? 'success' : 'danger'">
            {{ detail.user.status === 'active' ? t('Etkin') : t('Devre dışı') }}
          </Badge>
          <Badge v-if="detail.user.platform_admin" variant="info">{{ t('Platform yöneticisi') }}</Badge>
        </template>
        <label class="flex cursor-pointer items-center gap-3 rounded-md border border-line bg-surface px-3 py-2 !text-base text-foreground" :class="{ 'opacity-60': isMe }">
          <button
            type="button"
            role="switch"
            :aria-checked="detail.user.status === 'active'"
            :aria-label="t('Hesap etkin')"
            :disabled="saving || isMe"
            :class="[
              '!min-h-0 relative inline-flex h-6 w-11 shrink-0 items-center rounded-full border p-0 transition-colors focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-ring disabled:cursor-not-allowed',
              detail.user.status === 'active' ? 'border-primary bg-primary' : 'border-input bg-hover',
            ]"
            @click="toggleStatus"
          >
            <span
              :class="['absolute top-0.5 size-[18px] rounded-full bg-background shadow transition-all', detail.user.status === 'active' ? 'left-[22px]' : 'left-0.5 !bg-dim']"
              aria-hidden="true"
            />
          </button>
          {{ t('Hesap etkin') }}
        </label>

        <Button @click="openEditor"><Pencil :size="14" aria-hidden="true" />{{ t('Erişimi düzenle') }}</Button>
      </PageHeader>
      <p v-if="isMe" class="text-sm text-muted-foreground">{{ t('Kendi hesabınızı devre dışı bırakamazsınız.') }}</p>

      <div class="grid items-start gap-6 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <div class="grid min-w-0 gap-6">
          <section class="overflow-hidden rounded-lg border border-line bg-card" aria-labelledby="sessions-title">
            <div class="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-4">
              <div>
                <h2 id="sessions-title" class="!m-0 font-heading text-lg font-semibold">{{ t('Oturumlar') }}</h2>
                <p class="text-sm text-muted-foreground">{{ t('{n} etkin oturum', { n: detail.sessions.length }) }}</p>
              </div>
              <Button variant="destructive" size="sm" :disabled="saving || !detail.sessions.length" @click="confirmRevoke = true">
                <LogOut :size="14" aria-hidden="true" />{{ t('Tüm oturumları sonlandır') }}
              </Button>
            </div>
            <p v-if="!detail.sessions.length" class="px-5 py-8 text-center text-base text-muted-foreground">{{ t('Etkin oturum yok.') }}</p>
            <ul v-else class="m-0 grid list-none p-0">
              <li v-for="item in detail.sessions" :key="item.id" class="grid gap-1 border-b border-line px-5 py-3 last:border-b-0 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center">
                <div class="flex min-w-0 items-center gap-3">
                  <Monitor :size="18" class="shrink-0 text-muted-foreground" aria-hidden="true" />
                  <div class="grid min-w-0">
                    <span class="truncate text-base font-semibold">{{ agentLabel(item.user_agent) }}</span>
                    <span class="text-sm text-muted-foreground">{{ methodLabel(item.method) }} · {{ item.ip }} · <span class="font-mono">{{ item.id }}</span></span>
                  </div>
                </div>
                <span class="text-sm text-muted-foreground sm:text-right" :title="dateTime(item.last_seen_at)">
                  {{ t('Son görülme') }}: {{ ago(item.last_seen_at) }}
                </span>
              </li>
            </ul>
          </section>

          <section class="overflow-hidden rounded-lg border border-line bg-card" aria-labelledby="events-title">
            <div class="border-b border-line px-5 py-4">
              <h2 id="events-title" class="!m-0 font-heading text-lg font-semibold">{{ t('Son olaylar') }}</h2>
            </div>
            <p v-if="!detail.events.length" class="px-5 py-8 text-center text-base text-muted-foreground">{{ t('Kayıtlı olay yok.') }}</p>
            <ol v-else class="m-0 grid list-none p-0">
              <li v-for="(event, index) in detail.events" :key="event.at + index" class="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 border-b border-line px-5 py-3 last:border-b-0">
                <span :class="['mt-1.5 size-2 rounded-full', { 'bg-success': actionTone(event.action) === 'success', 'bg-danger': actionTone(event.action) === 'danger', 'bg-amber': actionTone(event.action) === 'warning', 'bg-dim': actionTone(event.action) === 'default' }]" aria-hidden="true" />
                <div class="grid min-w-0 gap-0.5">
                  <div class="flex flex-wrap items-baseline justify-between gap-x-3">
                    <span class="text-base font-semibold">{{ actionLabel(event.action) }}</span>
                    <time class="text-sm text-muted-foreground" :datetime="event.at">{{ dateTime(event.at) }}</time>
                  </div>
                  <span v-if="event.detail" class="text-sm break-words text-muted-foreground">{{ event.detail }}</span>
                </div>
              </li>
            </ol>
          </section>
        </div>

        <div class="grid min-w-0 gap-6">
          <section class="rounded-lg border border-line bg-card" aria-labelledby="access-title">
            <div class="border-b border-line px-5 py-4">
              <h2 id="access-title" class="!m-0 font-heading text-lg font-semibold">{{ t('Erişim') }}</h2>
            </div>
            <dl class="m-0 grid gap-4 p-5">
              <div class="grid gap-1.5">
                <dt class="text-sm text-muted-foreground">{{ t('Roller') }}</dt>
                <dd class="m-0 flex flex-wrap gap-1.5">
                  <Badge v-for="role in detail.user.roles" :key="role">{{ roleLabel(role) }}</Badge>
                  <span v-if="!detail.user.roles.length" class="text-base text-muted-foreground">—</span>
                </dd>
              </div>
              <div class="grid gap-1.5">
                <dt class="text-sm text-muted-foreground">{{ t('Tesisler') }}</dt>
                <dd class="m-0 flex flex-wrap gap-1.5">
                  <Badge v-for="site in detail.user.sites" :key="site">{{ siteName(site) }}</Badge>
                  <span v-if="!detail.user.sites.length" class="text-base text-muted-foreground">—</span>
                </dd>
              </div>
              <div class="grid gap-1.5">
                <dt class="text-sm text-muted-foreground">{{ t('Platform yöneticisi') }}</dt>
                <dd class="m-0 text-base">{{ detail.user.platform_admin ? t('Evet') : t('Hayır') }}</dd>
              </div>
            </dl>
          </section>

          <section v-if="detail.user.default_ai_daily_quota != null" class="rounded-lg border border-line bg-card" aria-labelledby="ai-quota-title">
            <div class="border-b border-line px-5 py-4">
              <h2 id="ai-quota-title" class="!m-0 font-heading text-lg font-semibold">{{ t('Günlük yapay zekâ kotası') }}</h2>
            </div>
            <form class="grid gap-3 p-5" @submit.prevent="saveQuota(quotaValue)">
              <p class="text-sm text-muted-foreground">
                {{ t('Geçerli sınır: {n} istek / 24 saat.', { n: detail.user.ai_daily_quota ?? detail.user.default_ai_daily_quota }) }}
                {{ t('Bu portaldaki bu hesap için geçerlidir. Değişiklik önceki kullanımı silmez.') }}
              </p>
              <label class="grid gap-1">
                <span>{{ t('Hesaba özel kota') }}</span>
                <input v-model="quota" type="number" min="1" max="1000" step="1" required class="rounded border border-line bg-surface px-3 py-2" />
              </label>
              <div class="flex flex-wrap gap-2">
                <Button type="submit" :disabled="saving || !quotaValid || quotaValue === detail.user.ai_daily_quota">{{ t('Kotayı kaydet') }}</Button>
                <Button type="button" variant="subtle" :disabled="saving || detail.user.ai_daily_quota == null" @click="saveQuota(null)">
                  {{ t('Varsayılanı kullan ({n})', { n: detail.user.default_ai_daily_quota }) }}
                </Button>
              </div>
            </form>
          </section>

          <section class="rounded-lg border border-line bg-card" aria-labelledby="identities-title">
            <div class="border-b border-line px-5 py-4">
              <h2 id="identities-title" class="!m-0 font-heading text-lg font-semibold">{{ t('Kimlikler') }}</h2>
            </div>
            <ul class="m-0 grid list-none p-0">
              <li v-for="item in detail.identities" :key="item.provider + item.email" class="flex items-center gap-3 border-b border-line px-5 py-3 last:border-b-0">
                <KeyRound :size="16" class="shrink-0 text-muted-foreground" aria-hidden="true" />
                <div class="grid min-w-0">
                  <span class="truncate text-base font-semibold">{{ methodLabel(item.provider) }}</span>
                  <span class="truncate text-sm text-muted-foreground">{{ item.email }}</span>
                </div>
                <time class="ml-auto shrink-0 text-sm text-muted-foreground" :datetime="item.created_at">{{ dateTime(item.created_at) }}</time>
              </li>
              <li v-if="!detail.identities.length" class="px-5 py-8 text-center text-base text-muted-foreground">{{ t('Bağlı kimlik yok.') }}</li>
            </ul>
          </section>

          <section class="rounded-lg border border-line bg-card" aria-labelledby="account-title">
            <div class="border-b border-line px-5 py-4">
              <h2 id="account-title" class="!m-0 font-heading text-lg font-semibold">{{ t('Hesap') }}</h2>
            </div>
            <dl class="m-0 grid gap-3 p-5 text-base">
              <div class="flex justify-between gap-4"><dt class="text-muted-foreground">{{ t('Oluşturulma') }}</dt><dd class="m-0 text-right">{{ dateTime(detail.user.created_at) }}</dd></div>
              <div class="flex justify-between gap-4"><dt class="text-muted-foreground">{{ t('Son giriş') }}</dt><dd class="m-0 text-right">{{ dateTime(detail.user.last_login_at) }}</dd></div>
              <div class="flex justify-between gap-4"><dt class="text-muted-foreground">{{ t('Kullanıcı kimliği') }}</dt><dd class="m-0 truncate text-right font-mono text-sm">{{ detail.user.subject }}</dd></div>
            </dl>
          </section>
        </div>
      </div>
    </template>

    <AlertDialog
      v-model:open="confirmDisable"
      destructive
      :title="t('Hesap devre dışı bırakılsın mı?')"
      :description="t('Kullanıcı yeni giriş yapamaz. Açık oturumları sonlandırmak için ayrıca Tüm oturumları sonlandır seçeneğini kullanın.')"
      :confirm-label="t('Devre dışı bırak')"
      @confirm="apply({ status: 'disabled' }, t('Hesap devre dışı bırakıldı.'))"
    />
    <AlertDialog
      v-model:open="confirmRevoke"
      destructive
      :title="t('Tüm oturumlar sonlandırılsın mı?')"
      :description="t('Kullanıcı tüm cihazlarda oturumunu kaybeder ve yeniden giriş yapmalıdır.')"
      :confirm-label="t('Oturumları sonlandır')"
      @confirm="revoke"
    />

    <Dialog v-model:open="editing" :title="t('Erişimi düzenle')" :description="t('Roller, tesis kapsamı ve platform yöneticisi yetkisi.')">
      <fieldset class="m-0 grid gap-2 border-0 p-0">
        <legend class="mb-1 p-0 text-base text-muted-foreground">{{ t('Roller') }}</legend>
        <div class="grid gap-2 sm:grid-cols-2">
          <label v-for="role in roleChoices" :key="role" class="flex cursor-pointer items-center gap-2.5 rounded-md border border-line bg-surface px-3 py-2 !text-base text-foreground">
            <input v-model="draftRoles" type="checkbox" :value="role" class="!min-h-0 size-4 accent-[var(--action)]" />
            {{ roleLabel(role) }}
          </label>
        </div>
      </fieldset>
      <Field v-slot="{ id }" :label="t('Tesisler')" :hint="t('Tesis kimliğini yazıp Enter tuşuna basın.')">
        <div class="grid gap-2">
          <div v-if="draftSites.length" class="flex flex-wrap gap-1.5">
            <Badge v-for="site in draftSites" :key="site" variant="info">
              {{ siteName(site) }}
              <button
                type="button"
                class="!min-h-0 inline-flex size-4 items-center justify-center rounded-full border-0 bg-transparent p-0 text-accent hover:text-foreground"
                :aria-label="t('{name} tesisini kaldır', { name: siteName(site) })"
                @click="draftSites = draftSites.filter(item => item !== site)"
              ><X :size="12" aria-hidden="true" /></button>
            </Badge>
          </div>
          <div class="flex gap-2">
            <Input :id="id" v-model="siteInput" list="console-site-options" placeholder="site-id" @keydown.enter.prevent="addSite" />
            <Button type="button" size="icon" :aria-label="t('Tesis ekle')" @click="addSite"><Plus :size="15" aria-hidden="true" /></Button>
          </div>
          <datalist id="console-site-options"><option v-for="[id, name] in siteSuggestions" :key="id" :value="id">{{ name }}</option></datalist>
        </div>
      </Field>
      <label class="flex cursor-pointer items-start gap-2.5 rounded-md border border-line bg-surface px-3 py-2.5 !text-base text-foreground">
        <input v-model="draftAdmin" type="checkbox" class="!min-h-0 mt-0.5 size-4 accent-[var(--action)]" />
        <span class="grid"><span class="font-semibold">{{ t('Platform yöneticisi') }}</span><span class="text-sm text-muted-foreground">{{ t('Deep Console erişimi verir.') }}</span></span>
      </label>
      <template #footer>
        <Button @click="editing = false">{{ t('Vazgeç') }}</Button>
        <Button variant="primary" :disabled="saving" @click="saveAccess"><CircleCheck :size="15" aria-hidden="true" />{{ t('Kaydet') }}</Button>
      </template>
    </Dialog>
  </div>
</template>

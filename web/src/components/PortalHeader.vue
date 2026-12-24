<script setup lang="ts">
import { computed, inject, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, ArrowRight, Building2, ChevronRight, CirclePlay, FileText, Github, History, LayoutGrid, LogOut, PanelLeft, Search, Settings2, ShieldCheck, UserRound, X } from 'lucide-vue-next'
import { liveTable } from '../explorer/model'
import { identity } from '../api'
import { repository } from '../distribution'
import { t } from '../i18n'
import type { AppLink } from '../platform'
import { grouped, local, portalVersion, releases, settingsKey } from '../landing'
import { accountName, roleLabel } from '../navigation'
import { language, locale } from '../preferences'
import FeedbackLauncher from '../feedback/Launcher.vue'
import DisplayToggles from './DisplayToggles.vue'
import { useSidebar } from '../shell/sidebar'
import YontBrand from './YontBrand.vue'

const props = defineProps<{ presenting?: boolean; emptySite?: boolean; isAdmin: boolean; apps: AppLink[]; loading: boolean; crumbGroup?: string; crumbLabel?: string; defaultRail: boolean }>()
const emit = defineEmits<{ signout: [] }>()
type Panel = '' | 'modules' | 'account' | 'profile' | 'changes' | 'tour'
const panel = ref<Panel>('')
const dialog = ref<HTMLDialogElement>()
const step = ref(0)
const route = useRoute()
const router = useRouter()
const { database, status } = inject(settingsKey)!
const explorerInventory = computed(() => route.name==='explorer' && liveTable.value?.subject===identity.value?.subject ? liveTable.value : undefined)
const databaseStatus = computed(() => explorerInventory.value?.status ?? status.value)
const databaseStatusText = computed(() => t({
  online: 'Çevrimiçi', offline: 'Çevrimdışı', checking: 'Denetleniyor…',
  partial: 'Kısmi bağlantı', unselected: 'Bağlantı seçin',
}[databaseStatus.value]))
const databaseLabel = computed(() => {
  const names = explorerInventory.value?.databases
  return names ? names.length===1 ? names[0] : t('{n} bağlı veritabanı',{n:names.length}) : database.value
})
const user = computed(() => props.presenting ? null : identity.value)
const licenseGuide = computed(() => `/licenses/index.html#${language.value}`)
const name = computed(() => user.value && (accountName(user.value.subject, user.value.display_name) || user.value.subject))
const initials = computed(() => {
  const words = (name.value || '').trim().split(/\s+/u)
  return (words.length > 1 ? words[0][0] + words[words.length - 1][0] : words[0].slice(0, 2)).toLocaleUpperCase(locale.value)
})
const search = ref('')
const filtered = computed(() => {
  const term = search.value.trim().toLocaleLowerCase(locale.value)
  return grouped(props.apps.filter(app => [app.label, app.group, app.title].some(value => value.toLocaleLowerCase(locale.value).includes(term))))
})
const headings = { modules: 'Modül kataloğu', account: 'Kullanıcı menüsü', profile: 'Profil', changes: 'Sürüm notları', tour: 'Tanıtım turu' }
const steps = computed(() => [
  { title: 'Ana sayfa', body: 'Tesislerinize ve sık kullandığınız modüllere buradan ulaşabilirsiniz.' },
  { title: 'Modül kataloğu', body: 'Soldaki gezinme çubuğundan modüllere ulaşabilir, ana sayfada Modüllere göz at düğmesini de kullanabilirsiniz.' },
  ...(props.apps.some(app => app.id === 'atlas') ? [{ title: 'yont.io Atlas', body: 'Ana sayfayı yenileyerek başka bir santrali görün veya çerçeveden bir tesis seçin. Görüntüye tıklayınca Atlas aynı kamera açısından açılır.' }] : []),
])
let opener: HTMLElement | null = null
async function open(which: Exclude<Panel, ''>) {
  if (!dialog.value?.open) opener = document.activeElement instanceof HTMLElement ? document.activeElement : null
  search.value = ''
  step.value = 0; panel.value = which
  await nextTick()
  if (panel.value !== which) return
  if (!dialog.value?.open) dialog.value?.showModal()
  dialog.value?.querySelector<HTMLElement>(which === 'modules' && !drawerMode.value ? 'input' : '.dialog-close')?.focus()
}
function close() {
  dialog.value?.close()
  afterClose()
}
function afterClose() {
  // A native close event can arrive after the menu was opened again.
  if (dialog.value?.open || !panel.value) return
  panel.value = ''
  if (opener?.isConnected) opener.focus({ preventScroll: true })
  opener = null
}
function follow() {
  close()
  if (!user.value) void nextTick(() => document.querySelector<HTMLInputElement>('[autocomplete="username"]')?.focus())
}
function endTour() { close(); void router.push({ name: 'dashboard' }) }
watch(() => route.fullPath, close)
const { expanded, toggle, drawerMode } = useSidebar(() => props.defaultRail)
defineExpose({ browse: () => open('modules'), changelog: () => open('changes') })
</script>

<template>
  <header class="portal-nav" :class="{ 'portal-nav-guest': !user }">
    <div class="nav-start">
      <template v-if="user && !emptySite">
        <button class="icon-button menu-trigger" type="button" :aria-label="t('Menü')" :title="t('Menü')" aria-controls="app-sidebar" :aria-expanded="expanded" @click="toggle"><PanelLeft :size="18" aria-hidden="true" /></button>
        <RouterLink v-if="drawerMode && !expanded" :to="{name:'dashboard'}" class="brand nav-brand signed-brand"
          :aria-label="t('yont.io Genel bakış') + ' · by watt2work · Your Own Neural Toolkit for Industrial Operations'"><YontBrand /></RouterLink>
        <nav class="crumbs" :aria-label="t('Gezinme yolu')">
          <template v-if="crumbLabel !== t('Ana sayfa')"><RouterLink :to="{ name: 'dashboard' }" class="crumb-link">{{ t('Ana sayfa') }}</RouterLink><ChevronRight :size="14" aria-hidden="true" /></template>
          <template v-if="crumbGroup"><span class="crumb-group">{{ crumbGroup }}</span><ChevronRight :size="14" aria-hidden="true" /></template>
          <span class="crumb-current" aria-current="page">{{ crumbLabel }}</span>
        </nav>
      </template>
      <RouterLink v-else :to="{name:'dashboard'}" class="brand nav-brand" :aria-label="t('yont.io Genel bakış') + ' · by watt2work · Your Own Neural Toolkit for Industrial Operations'"><YontBrand /></RouterLink>
    </div>
    <div class="nav-tools">
      <template v-if="user">
        <slot name="status" />
        <div class="db-indicator status-badge" role="status" :data-status="databaseStatus" :aria-label="t('Veritabanı') + ' · ' + (databaseLabel || '—') + ' · ' + databaseStatusText" :title="(databaseLabel || t('Veritabanı')) + ' · ' + databaseStatusText">
          <i aria-hidden="true"></i><span>{{ databaseLabel || t('Veritabanı') }}</span>
        </div>
      </template>
      <a v-if="!user" :href="licenseGuide" class="text-sm text-muted-foreground hover:underline">{{ t('Lisans') }}</a>
      <a :href="repository" class="nav-github" target="_blank" rel="noopener noreferrer"
        aria-label="GitHub · watt2work/yont-io" title="GitHub · watt2work/yont-io">
        <Github :size="19" aria-hidden="true" /><span>GitHub</span>
      </a>
      <DisplayToggles />
      <FeedbackLauncher v-if="user && !emptySite" />
      <button v-if="user" class="avatar" type="button" aria-haspopup="dialog" :aria-expanded="panel === 'account'" :aria-label="t('Kullanıcı menüsü') + ' · ' + name" @click="open('account')">{{ initials }}</button>
    </div>
  </header>
  <dialog ref="dialog" class="portal-dialog" :data-panel="panel" aria-labelledby="portal-dialog-title" @close="afterClose" @keydown.esc.prevent.stop="close" @click="($event.target === dialog) && close()">
    <div v-if="panel" class="dialog-content">
      <div class="dialog-heading">
        <h2 id="portal-dialog-title">{{ t(headings[panel]) }}</h2>
        <button type="button" class="icon-button dialog-close" :aria-label="t('Kapat')" @click="close"><X :size="19"/></button>
      </div>
      <template v-if="panel === 'modules' && user">
        <label class="catalog-search">
          <Search :size="17" aria-hidden="true"/>
          <input v-model="search" type="search" :placeholder="t('Modül veya kategori ara')" :aria-label="t('Modül veya kategori ara')"/>
        </label>
        <nav class="catalog-groups" :aria-label="t('Uygulamalar')">
          <section v-for="[group, items] in filtered" :key="group">
            <h3>{{ group }}</h3>
            <RouterLink v-for="item in items" :key="item.id" :to="item.to" @click="follow">
              <component :is="item.icon" :size="18" aria-hidden="true"/><span>{{ item.label }}</span>
            </RouterLink>
          </section>
          <p v-if="loading" class="muted" role="status">{{ t('Modüller yükleniyor…') }}</p>
          <p v-else-if="!filtered.length" class="muted" role="status">{{ t('Eşleşen modül yok.') }}</p>
        </nav>
        <RouterLink v-if="user.site_catalog" class="catalog-facilities" :to="{name:'facilities'}" @click="follow">
          <Building2 :size="18" aria-hidden="true"/>{{ t('Tüm tesisler') }}
        </RouterLink>
      </template>
      <template v-else-if="panel === 'account' && user">
        <div class="account-card">
          <span class="account-badge" aria-hidden="true">{{ initials }}</span>
          <div class="account-who"><strong class="account-fullname">{{ name }}</strong><small class="muted">{{ user.preferences?.display_name || user.enterprise }}</small></div>
        </div>
        <div class="account-options">
          <RouterLink v-if="isAdmin" :to="{name:'admin'}" @click="follow"><Settings2 :size="17"/>{{ t('Yönetim') }}</RouterLink>
          <RouterLink v-if="user.platform_admin" :to="{name:'deep-console-users'}" @click="follow"><ShieldCheck :size="17"/>Deep Console</RouterLink>
          <button type="button" @click="open('profile')"><UserRound :size="17"/>{{ t('Profil') }}</button>
          <button v-if="!emptySite" type="button" class="tour-trigger" @click="open('tour')"><CirclePlay :size="17"/>{{ t('Tanıtım turu') }}</button>
          <button type="button" class="version-trigger" :aria-label="'v' + portalVersion + ' · ' + t('Sürüm notları')" @click="open('changes')"><History :size="17"/>{{ t('Sürüm notları') }}<span class="account-version">v{{ portalVersion }}</span></button>
          <a :href="licenseGuide"><FileText :size="17" aria-hidden="true"/>{{ t('Lisans') }}</a>
          <button type="button" class="account-signout" :aria-label="t('Oturumu kapat')" @click="close(); emit('signout')"><LogOut :size="17"/>{{ t('Oturumu kapat') }}</button>
        </div>
      </template>
      <template v-else-if="panel === 'profile' && user">
        <h3 class="profile-name">{{ name }}</h3>
        <dl class="ledger">
          <dt>{{ t('Kullanıcı adı') }}</dt><dd>{{ user.subject }}</dd>
          <dt>{{ t('Çalışma alanı') }}</dt><dd>{{ user.preferences?.display_name || user.enterprise }}</dd>
          <dt>{{ t('Roller') }}</dt><dd>{{ user.roles.map(roleLabel).join(', ') || '—' }}</dd>
          <dt>{{ t('Tesisler') }}</dt><dd>{{ user.sites.map(id => user?.site_catalog?.[id] || id).join(', ') || '—' }}</dd>
        </dl>
      </template>
      <section v-else-if="panel === 'changes'" class="release-list">
        <article v-for="release in releases" :key="release.version"><h3>v{{ release.version }}</h3><ul><li v-for="entry in release.entries" :key="entry.en">{{ local(entry) }}</li></ul></article>
      </section>
      <template v-else-if="panel === 'tour'">
        <small class="tour-progress">{{ step + 1 }} / {{ steps.length }}</small>
        <h3 class="profile-name">{{ t(steps[step].title) }}</h3><p>{{ t(steps[step].body) }}</p>
        <div class="tour-actions">
          <button v-if="step" type="button" @click="step--"><ArrowLeft :size="16"/>{{ t('Geri') }}</button>
          <button v-if="step < steps.length - 1" class="primary" type="button" @click="step++">{{ t('İleri') }}<ArrowRight :size="16"/></button>
          <button v-else class="primary" type="button" @click="endTour"><LayoutGrid :size="16"/>{{ t('Ana sayfaya git') }}</button>
        </div>
      </template>
    </div>
  </dialog>
</template>

<style scoped>
.portal-dialog[data-panel=modules] { width:min(600px,calc(100vw - 24px)); }
.catalog-search { position:relative; display:flex; align-items:center; }
.catalog-search svg { position:absolute; left:12px; color:var(--dim); pointer-events:none; }
.catalog-search input { width:100%; padding-left:38px; min-height:42px; }
.catalog-groups { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:18px; margin-top:20px; }
.catalog-groups h3 { margin:0 0 5px; color:var(--dim); font-size:var(--text-sm); overflow-wrap:anywhere; }
.catalog-groups a,.catalog-facilities { display:flex; align-items:center; gap:10px; min-height:42px; padding:8px; border-radius:6px; color:var(--text); font-weight:550; overflow-wrap:anywhere; }
.catalog-groups svg,.catalog-facilities svg { flex:none; color:var(--accent); }
.catalog-groups a:hover,.catalog-facilities:hover { background:var(--hover); }
.catalog-groups p { grid-column:1/-1; margin:0; }
.catalog-facilities { border-top:1px solid var(--line); margin-top:14px; padding-top:14px; }
@media(max-width:480px) {
  .catalog-groups { gap:14px 8px; }
  .catalog-groups a { padding-inline:2px; gap:6px; font-size:var(--text-base); min-height:44px; }
}
@media(max-width:350px) { .catalog-groups { grid-template-columns:minmax(0,1fr); } }
</style>

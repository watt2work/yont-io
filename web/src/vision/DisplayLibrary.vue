<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowUpRight,
  Check,
  ChevronDown,
  ChevronRight,
  Clock3,
  Copy,
  Folder,
  FolderOpen,
  FolderPlus,
  Folders,
  House,
  LayoutGrid,
  List,
  Monitor,
  MonitorPlay,
  MonitorUp,
  Plus,
  Search,
  Star,
  Tag,
  UserRound,
  X,
} from 'lucide-vue-next'
import { describeError, session } from '../api'
import { useLoad } from '../context'
import { t } from '../i18n'
import { boardName } from '../navigation'
import { locale } from '../preferences'
import { designOf, folderPaths, visionApi, type Display, type Library, type Shelf, type Site } from './model'
import DisplayTile from './DisplayTile.vue'
import { usePreviewReader } from './thumbnails'
import VisionDialog from './VisionDialog.vue'

const props = defineProps<{ sites: Site[]; scoped: boolean }>()
const router = useRouter()
const readPreview = usePreviewReader()
const source = useLoad(async (abort) => {
  const responses = await Promise.all(
    props.sites.map(async (site) => {
      try {
        const data = await visionApi<Library>(site.id, '/displays', 'GET', undefined, abort)
        return { shelf: { site, ...data } }
      } catch (cause) {
        return { error: site.name + ' · ' + t(describeError(cause)) }
      }
    }),
  )
  return {
    shelves: responses.flatMap((r) => (r.shelf ? [r.shelf] : [])),
    errors: responses.flatMap((r) => (r.error ? [r.error] : [])),
  }
})
const shelves = computed(() => source.data.value?.shelves || [])
const displays = computed(() => shelves.value.flatMap((s) => s.displays))
const writable = computed(() => shelves.value.filter((s) => s.can_create))
const tabs = {
  all: { label: 'Tümü', icon: LayoutGrid },
  fav: { label: 'Favoriler', icon: Star },
  mine: { label: 'Ekranlarım', icon: UserRound },
  recent: { label: 'Son açılanlar', icon: Clock3 },
}
const tab = ref<keyof typeof tabs>('all'),
  query = ref(''),
  tag = ref(''),
  treeSite = ref(''),
  path = ref('')
const list = ref(false),
  collapsed = ref<string[]>([])
function tabKey(event: KeyboardEvent) {
  const order = Object.keys(tabs) as (keyof typeof tabs)[]
  const index = order.indexOf(tab.value)
  const destination: Record<string, number> = {
    ArrowRight: (index + 1) % order.length,
    ArrowLeft: (index + order.length - 1) % order.length,
    Home: 0,
    End: order.length - 1,
  }
  if (!Object.hasOwn(destination, event.key)) return
  event.preventDefault()
  tab.value = order[destination[event.key]]
  document.getElementById('vision-tab-' + tab.value)?.focus()
}
const keyOf = (s: string, p: string) => JSON.stringify([s, p])
function collapse(s: string, p: string) {
  const key = keyOf(s, p)
  collapsed.value = collapsed.value.includes(key)
    ? collapsed.value.filter((k) => k !== key)
    : [...collapsed.value, key]
}
const branches = computed(() =>
  shelves.value.map((s) => {
    const byFolder = new Map<string, Display[]>()
    for (const d of s.displays) {
      const group = byFolder.get(d.folder)
      if (group) group.push(d)
      else byFolder.set(d.folder, [d])
    }
    const paths = folderPaths([...s.folders, ...byFolder.keys()])
    return {
      site: s.site,
      rootDisplays: byFolder.get('') || [],
      paths: paths.map((p) => ({
        path: p,
        name: p.split('/').at(-1),
        depth: p.split('/').length,
        displays: byFolder.get(p) || [],
        children: paths.some((child) => child.startsWith(p + '/')) || byFolder.has(p),
        visible: !folderPaths([p]).some(
          (parent) => parent !== p && collapsed.value.includes(keyOf(s.site.id, parent)),
        ),
      })),
    }
  }),
)
const within = (d: Display) =>
  (!treeSite.value || d.site_id === treeSite.value) &&
  (!path.value || d.folder === path.value || d.folder.startsWith(path.value + '/'))
const labels = computed(() =>
  [...new Set(displays.value.filter(within).flatMap((d) => d.labels))].sort((a, b) =>
    a.localeCompare(b, locale.value),
  ),
)
const fold = (text: string) => text.toLocaleLowerCase(locale.value)
const filtered = computed(() => {
  const term = fold(query.value.trim())
  const rows = displays.value.filter(
    (d) =>
      within(d) &&
      (!tag.value || d.labels.includes(tag.value)) &&
      (tab.value !== 'fav' || d.favourite) &&
      (tab.value !== 'mine' || d.owner === session.value?.subject) &&
      (tab.value !== 'recent' || d.last_opened) &&
      (!term ||
        [boardName(d.title), d.owner, d.owner_name, d.folder, ...d.labels].some((v) => fold(v).includes(term))),
  )
  return rows.sort((a, b) =>
    String(tab.value === 'recent' ? b.last_opened : b.updated_at).localeCompare(
      String(tab.value === 'recent' ? a.last_opened : a.updated_at),
    ),
  )
})
function chooseFolder(site = '', folder = '') {
  treeSite.value = site
  path.value = folder
  tag.value = ''
}
const shelfOf = (d: Display) => shelves.value.find((s) => s.site.id === d.site_id)!
const dialog = ref<'' | 'site' | 'share' | 'remove' | 'start' | 'folder'>('')
const target = ref<Display>(),
  selectedSite = ref(''),
  folderName = ref(''),
  startId = ref(''),
  nextAction = ref<'new' | 'import'>('new')
const shared = ref(false),
  busy = ref(false),
  error = ref(''),
  copied = ref(false)
function retry() {
  error.value = ''
  source.refresh()
}
function clearFilters() {
  query.value = ''
  chooseFolder()
}
function close() {
  dialog.value = ''
  target.value = undefined
  error.value = ''
  copied.value = false
}
function openPage(site: string, mode: 'edit' | 'view' | 'new' | 'import', id?: string) {
  return router.push({
    name: 'vision',
    query: {
      site,
      mode,
      display: id || crypto.randomUUID(),
      folder: ['new', 'import'].includes(mode) && treeSite.value === site ? path.value || undefined : undefined,
      library: !props.scoped ? 'all' : undefined,
    },
  })
}
function create(mode: 'new' | 'import') {
  const current =
    writable.value.find((s) => s.site.id === treeSite.value) ??
    (writable.value.length === 1 ? writable.value[0] : undefined)
  if (current) {
    void openPage(current.site.id, mode)
    return
  }
  nextAction.value = mode
  selectedSite.value = writable.value[0]?.site.id || ''
  error.value = ''
  dialog.value = 'site'
}
function configure(d: Display, type: 'share' | 'remove') {
  target.value = d
  shared.value = d.shared
  error.value = ''
  copied.value = false
  dialog.value = type
}
function openFolder() {
  selectedSite.value =
    writable.value.find((s) => s.site.id === treeSite.value)?.site.id || writable.value[0]?.site.id || ''
  folderName.value = ''
  error.value = ''
  dialog.value = 'folder'
}
function savedStart(s: Shelf) {
  return s.displays.find((d) => d.id === s.start_id)
}
const startChoices = computed(() =>
  shelves.value.filter((s) => (!treeSite.value || s.site.id === treeSite.value) && s.displays.length),
)
function openStart() {
  const choices = startChoices.value
  const assigned = choices.map(savedStart).filter((d): d is Display => Boolean(d))
  const saved = assigned.length === 1 ? assigned[0] : undefined
  if (saved) {
    void openPage(saved.site_id, 'view', saved.id)
    return
  }
  selectedSite.value = choices[0]?.site.id || ''
  startId.value = choices[0]?.start_id || choices[0]?.displays[0]?.id || ''
  error.value = ''
  dialog.value = 'start'
}
watch(selectedSite, (site) => {
  if (dialog.value === 'start') {
    const s = shelves.value.find((v) => v.site.id === site)
    startId.value = s?.start_id || s?.displays[0]?.id || ''
  }
})
const link = computed(() =>
  target.value
    ? new URL(
        router.resolve({
          name: 'vision',
          query: { site: target.value.site_id, display: target.value.id, mode: 'view' },
        }).href,
        location.origin,
      ).href
    : '',
)
async function action(operation: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await operation()
  } catch (e) {
    error.value = describeError(e)
  } finally {
    busy.value = false
  }
}
function favourite(d: Display) {
  void action(async () => {
    await visionApi(d.site_id, '/displays/' + d.id + '/favourite', 'PUT', { favourite: !d.favourite })
    d.favourite = !d.favourite
  })
}
function submit() {
  void action(async () => {
    if (dialog.value === 'site') {
      await openPage(selectedSite.value, nextAction.value)
      return
    }
    if (dialog.value === 'start') {
      await visionApi(selectedSite.value, '/start', 'PUT', { display_id: startId.value })
      await openPage(selectedSite.value, 'view', startId.value)
      return
    }
    if (dialog.value === 'folder') {
      const parent = treeSite.value === selectedSite.value ? path.value : ''
      const folder = [parent, folderName.value.trim()].filter(Boolean).join('/')
      await visionApi(selectedSite.value, '/folders', 'POST', { folder })
      chooseFolder(selectedSite.value, folder)
      collapsed.value = []
      source.refresh()
    } else if (target.value) {
      const d = target.value
      if (dialog.value === 'remove') {
        await visionApi(d.site_id, '/displays/' + d.id + '?revision=' + d.revision, 'DELETE')
        const s = shelfOf(d)
        s.displays = s.displays.filter((item) => item.id !== d.id)
        if (s.start_id === d.id) s.start_id = null
      } else if (dialog.value === 'share' && d.shared !== shared.value) {
        const updated = await visionApi<Display>(d.site_id, '/displays/' + d.id, 'PUT', {
          ...designOf(d),
          shared: shared.value,
          revision: d.revision,
        })
        Object.assign(d, updated)
        return
      }
    }
    close()
  })
}
async function copyLink() {
  try {
    await navigator.clipboard.writeText(link.value)
    copied.value = true
  } catch {
    document.querySelector<HTMLInputElement>('.vd-dialog input[readonly]')?.select()
  }
}
</script>
<template>
  <div class="vd-library">
    <Teleport defer to="#page-actions">
      <button type="button" :disabled="!startChoices.length" @click="openStart"><House />{{ t('Başlangıç ekranı') }}</button>
      <button type="button" :disabled="!writable.length" @click="create('import')">
        <MonitorUp />{{ t('PI Vision’dan içe aktar') }}
      </button>
      <button type="button" class="primary" :disabled="!writable.length" @click="create('new')">
        <Plus />{{ t('Yeni ekran') }}
      </button>
    </Teleport>
    <p v-if="source.loading.value && !source.data.value" class="notice" role="status">
      {{ t('Ekranlar yükleniyor…') }}
    </p>
    <p v-for="e in source.data.value?.errors" :key="e" class="notice error" role="alert">
      {{ e }} <button type="button" @click="source.refresh">{{ t('Yeniden dene') }}</button>
    </p>
    <p v-if="error && !dialog" class="notice error" role="alert">
      {{ t(error) }}
      <button type="button" @click="retry">
        {{ t('Yeniden dene') }}
      </button>
    </p>
    <div class="vd-library-body">
      <aside class="vd-folders" :aria-label="t('Klasörler')">
        <header>
          <h2><Folders :size="16" />{{ t('Klasörler') }}</h2>
          <button type="button"
            class="icon-button"
            :aria-label="t('Yeni klasör')"
            :title="t('Yeni klasör')"
            :disabled="!writable.length"
            @click="openFolder"
          >
            <FolderPlus :size="16" />
          </button>
        </header>
        <button type="button" class="vd-tree-row" :class="{ active: !treeSite }" @click="chooseFolder()">
          <LayoutGrid :size="15" />{{ t('Tüm klasörler') }}<small>{{ displays.length }}</small>
        </button>
        <div v-for="branch in branches" :key="branch.site.id" class="vd-branch">
          <div class="vd-tree-line">
            <button type="button"
              class="vd-twisty"
              :aria-label="t('Klasörü genişlet veya daralt') + ' · ' + branch.site.name"
              :aria-expanded="!collapsed.includes(keyOf(branch.site.id, ''))"
              @click="collapse(branch.site.id, '')"
            >
              <component
                :is="collapsed.includes(keyOf(branch.site.id, '')) ? ChevronRight : ChevronDown"
                :size="14"
              />
            </button>
            <button type="button"
              class="vd-tree-row"
              :class="{ active: treeSite === branch.site.id && !path }"
              @click="chooseFolder(branch.site.id)"
            >
              <FolderOpen :size="15" />{{ branch.site.name }}
            </button>
          </div>
          <template v-if="!collapsed.includes(keyOf(branch.site.id, ''))">
            <button type="button"
              v-for="d in branch.rootDisplays"
              :key="d.id"
              class="vd-tree-file"
              :title="boardName(d.title)"
              @click="openPage(d.site_id, 'view', d.id)"
            >
              <Monitor :size="13" /><span>{{ boardName(d.title) }}</span>
            </button>
            <template v-for="node in branch.paths.filter((n) => n.visible)" :key="node.path"
              ><div class="vd-tree-line" :style="{ paddingInlineStart: Math.min(5, node.depth) * 11 + 'px' }">
                <button type="button"
                  v-if="node.children"
                  class="vd-twisty"
                  :aria-label="t('Klasörü genişlet veya daralt') + ' · ' + node.name"
                  :aria-expanded="!collapsed.includes(keyOf(branch.site.id, node.path))"
                  @click="collapse(branch.site.id, node.path)"
                >
                  <component
                    :is="collapsed.includes(keyOf(branch.site.id, node.path)) ? ChevronRight : ChevronDown"
                    :size="13"
                  />
                </button>
                <span v-else class="vd-branch-tick" />
                <button type="button"
                  class="vd-tree-row"
                  :class="{ active: treeSite === branch.site.id && path === node.path }"
                  @click="chooseFolder(branch.site.id, node.path)"
                >
                  <Folder :size="14" />{{ node.name }}
                </button>
              </div>
              <template v-if="!collapsed.includes(keyOf(branch.site.id, node.path))"
                ><button type="button"
                  v-for="d in node.displays"
                  :key="d.id"
                  class="vd-tree-file"
                  :style="{ paddingInlineStart: (Math.min(5, node.depth) + 2) * 11 + 'px' }"
                  :title="boardName(d.title)"
                  @click="openPage(d.site_id, 'view', d.id)"
                >
                  <Monitor :size="13" /><span>{{ boardName(d.title) }}</span>
                </button></template
              >
            </template>
          </template>
        </div>
        <section v-if="labels.length" class="vd-label-filter">
          <h2><Tag :size="15" />{{ t('Etiketler') }}</h2>
          <button type="button"
            v-for="name in labels"
            :key="name"
            :aria-pressed="tag === name"
            @click="tag = tag === name ? '' : name"
          >
            <span class="vd-check-box"><Check v-if="tag === name" :size="11" /></span>{{ name }}
          </button>
        </section>
      </aside>
      <div class="vd-results">
        <nav role="tablist" class="vd-tabs" @keydown="tabKey" :aria-label="t('Ekran görünümleri')">
          <button type="button"
            v-for="(item, id) in tabs"
            :key="id"
            role="tab"
            :id="'vision-tab-' + id"
            aria-controls="vision-results"
            :aria-selected="tab === id"
            :tabindex="tab === id ? 0 : -1"
            @click="tab = id"
          >
            <component :is="item.icon" :size="15" />{{ t(item.label) }}
          </button>
        </nav>
        <div id="vision-results" role="tabpanel" :aria-labelledby="'vision-tab-' + tab">
          <div class="vd-search-row">
            <label class="vd-search"
              ><Search :size="17" /><input
                type="search"
                v-model="query"
                :placeholder="t('Ekran ara…')"
                :aria-label="t('Ekran ara')"
            /></label>
            <small aria-live="polite">{{ t('{count} ekran', { count: filtered.length }) }}</small>
            <div class="vd-segment">
              <button type="button" :aria-label="t('Kart görünümü')" :aria-pressed="!list" @click="list = false">
                <LayoutGrid :size="16" /></button
              ><button type="button" :aria-label="t('Liste görünümü')" :aria-pressed="list" @click="list = true">
                <List :size="16" />
              </button>
            </div>
          </div>
          <button type="button" v-if="tag" class="vd-filter-chip" @click="tag = ''">
            <Tag :size="12" />{{ tag }}<X :size="12" />
          </button>
          <div v-if="filtered.length" class="vd-tiles" :class="{ 'vd-list': list }">
            <DisplayTile
              v-for="d in filtered"
              :key="d.site_id + d.id"
              :display="d"
              :read-preview="readPreview"
              :site-name="shelfOf(d).site.name"
              :start="shelfOf(d).start_id === d.id"
              :busy="busy"
              @open="openPage(d.site_id, 'view', d.id)"
              @edit="openPage(d.site_id, 'edit', d.id)"
              @share="configure(d, 'share')"
              @remove="configure(d, 'remove')"
              @favourite="favourite(d)"
            />
          </div>
          <div v-else-if="!source.loading.value" class="vd-empty">
            <component :is="tab === 'fav' ? Star : tab === 'recent' ? Clock3 : Search" :size="28" />
            <h3>
              {{
                t(
                  tab === 'fav' && !query && !tag
                    ? 'Favori ekran yok.'
                    : tab === 'recent' && !query && !tag
                      ? 'Henüz ekran açılmadı.'
                      : 'Ekran bulunamadı.',
                )
              }}
            </h3>
            <button type="button" v-if="query || tag || treeSite" @click="clearFilters">
              {{ t('Filtreleri temizle') }}
            </button>
          </div>
        </div>
      </div>
    </div>
    <VisionDialog
      v-if="dialog"
      :busy="busy"
      :title="
        t(
          dialog === 'remove'
            ? 'Ekranı sil'
            : dialog === 'share'
              ? 'Ekranı paylaş'
              : dialog === 'start'
                ? 'Başlangıç ekranı'
                : dialog === 'folder'
                  ? 'Yeni klasör'
                  : 'Tesis seçin',
        )
      "
      @close="close"
    >
      <form class="vd-form" @submit.prevent="submit">
        <template v-if="dialog === 'share' && target">
          <strong>{{ boardName(target.title) }}</strong>
          <label v-if="target.editable" class="vd-check"
            ><input type="checkbox" v-model="shared" />{{
              t('Yetkili tesis kullanıcıları görüntüleyebilir')
            }}</label
          >
          <p v-else>{{ t('Bu ekranın paylaşımını sahibi yönetir.') }}</p>
          <label v-if="target.shared"
            >{{ t('Ekran bağlantısı')
            }}<input :value="link" readonly @focus="($event.target as HTMLInputElement).select()"
          /></label>
          <button v-if="target.shared" type="button" @click="copyLink">
            <Copy :size="15" />{{ t(copied ? 'Kopyalandı' : 'Bağlantıyı kopyala') }}
          </button>
        </template>
        <p v-else-if="dialog === 'remove'">
          {{ t('“{name}” ekranı silinsin mi?', { name: target?.title || '' }) }}
        </p>
        <template v-else>
          <label
            >{{ t('Tesis')
            }}<select v-model="selectedSite" required>
              <option
                v-for="s in dialog === 'start' ? startChoices : writable"
                :key="s.site.id"
                :value="s.site.id"
              >
                {{ s.site.name }}
              </option>
            </select></label
          >
          <label v-if="dialog === 'folder'"
            >{{ t('Klasör adı') }}<small v-if="path && selectedSite === treeSite">{{ path }} /</small
            ><input v-model="folderName" required maxlength="60" pattern="[^\/]+" autofocus
          /></label>
          <label v-if="dialog === 'start'"
            >{{ t('Kişisel başlangıç ekranı')
            }}<select v-model="startId" required>
              <option
                v-for="d in shelves.find((s) => s.site.id === selectedSite)?.displays"
                :key="d.id"
                :value="d.id"
              >
                {{ boardName(d.title) }} · {{ d.owner }}
              </option>
            </select></label
          >
        </template>
        <p v-if="error" class="notice error" role="alert">{{ t(error) }}</p>
        <footer>
          <button type="button" :disabled="busy" @click="close">{{ t('Kapat') }}</button>
          <button type="submit"
            v-if="dialog !== 'share' || (target?.editable && target.shared !== shared)"
            :class="dialog === 'remove' ? 'vd-danger' : 'primary'"
            :disabled="busy"
          >
            <MonitorPlay v-if="dialog === 'start'" :size="15" /><ArrowUpRight
              v-if="dialog === 'site'"
              :size="15"
            />{{
              t(
                dialog === 'remove'
                  ? 'Sil'
                  : dialog === 'start'
                    ? 'Kaydet ve başlat'
                    : dialog === 'site'
                      ? 'Devam et'
                      : 'Kaydet',
              )
            }}
          </button>
        </footer>
      </form>
    </VisionDialog>
  </div>
</template>

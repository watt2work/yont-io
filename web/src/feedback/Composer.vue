<script setup lang="ts">
import { Button, StateNotice } from '../ui'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { CheckCircle2, FileArchive, ImagePlus, Paperclip, Send, X } from 'lucide-vue-next'
import { useRoute } from 'vue-router'
import { ApiError, describeError, identity, request } from '../api'
import { t } from '../i18n'
import { useScope } from '../context'
import { assetName, modules } from '../navigation'
import Dialog from './Dialog.vue'
import { blobUrl, categories, moduleName, upload, type Detail, type LocalFile, type Site } from './model'
import { draftKey, readFiles, readText, writeFiles, type Draft } from './drafts'

const props = defineProps<{ sites: Site[]; site: string; item?: Detail }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const route = useRoute()
const { currentAsset } = useScope()
const contextEquipment = computed(() => props.site ? (typeof route.query.equipment === 'string' ? route.query.equipment : currentAsset.value?.id || '') : '')
const account = identity.value!
const baseKey = draftKey(account.enterprise, account.subject, props.site || '*', props.item?.id)
const key = !props.item && route.query.kind === 'artifacts' ? baseKey + '.artifacts' : baseKey
const blank = (): Draft => ({
  id: props.item?.id || crypto.randomUUID(),
  title: props.item?.title || '',
  description: props.item?.description || '',
  kind: props.item?.kind || (route.query.kind === 'artifacts' ? 'artifacts' : 'suggestion'),
  module: props.item?.module || String(route.query.from || 'feedback'),
  site: props.item?.site_id || props.site || (props.sites.length === 1 ? props.sites[0].id : ''),
  equipment:
    props.item ? props.item.equipment_id || '' : contextEquipment.value,
  existing: props.item?.blobs.map((b) => b.id) ?? [],
  revision: props.item?.content_revision ?? 0,
  sent: false,
})
const stored = readText(key)
const draft = ref<Draft>(stored && !stored.sent ? stored : blank())
if (draft.value.site && !props.sites.some((s) => s.id === draft.value.site)) {
  draft.value.site = ''
  draft.value.equipment = ''
}
const files = ref<LocalFile[]>([]),
  ready = ref(false),
  busy = ref(false),
  error = ref(''),
  storageError = ref(false)
const previous = ref(!props.item ? readText(key + '.last') : undefined)
const input = ref<HTMLInputElement>(),
  form = ref<HTMLFormElement>()
const shown = computed(() => props.item?.blobs.filter((b) => draft.value.existing.includes(b.id)) ?? [])
const moduleOptions = computed(() => [
  ...new Set([
    'general',
    ...modules.map((m) => m.id),
    'admin',
    'facilities',
    ...props.sites.flatMap((s) => s.modules?.map((m) => m.id) ?? []),
    draft.value.module,
  ]),
])
const thumbnails = new Map<string, string>()
function preview(item: LocalFile) {
  if (!thumbnails.has(item.id)) thumbnails.set(item.id, URL.createObjectURL(item.file))
  return thumbnails.get(item.id)
}
onBeforeUnmount(() => thumbnails.forEach((url) => { URL.revokeObjectURL(url) }))
onMounted(async () => {
  try {
    if (stored && !stored.sent) files.value = await readFiles(key + '/' + stored.id)
  } catch {
    storageError.value = true
  }
  ready.value = true
})
watch(
  draft,
  (value) => {
    try {
      localStorage.setItem(key, JSON.stringify(value))
    } catch {
      storageError.value = true
    }
  },
  { deep: true, flush: 'sync' },
)
function persistFiles() {
  void writeFiles(
    key + '/' + draft.value.id,
    files.value.map(({ id, file }) => ({ id, file })),
  ).catch(() => {
    storageError.value = true
  })
}
function add(incoming: File[]) {
  if (!ready.value || busy.value || draft.value.sent) return
  error.value = ''
  if (incoming.length + files.value.length + shown.value.length > 8) {
    error.value = 'Bir kayda en fazla 8 dosya eklenebilir.'
    return
  }
  for (const file of incoming) {
    if (
      !/^(image\/(png|jpeg|gif|webp)|application\/(zip|x-zip-compressed))$/.test(file.type) &&
      !/\.(png|jpe?g|gif|webp|zip)$/i.test(file.name)
    ) {
      error.value = 'PNG, JPEG, GIF, WebP veya ZIP dosyası seçin.'
      return
    }
    if (!file.size || file.size > 16 * 1024 * 1024) {
      error.value = 'Dosya başına sınır 16 MiB.'
      return
    }
  }
  files.value.push(...incoming.map((file) => ({ id: crypto.randomUUID(), file })))
  // A file-only edit must restore the draft ID after a reload as well.
  try {
    localStorage.setItem(key, JSON.stringify(draft.value))
  } catch {
    storageError.value = true
  }
  persistFiles()
}
function paste(event: ClipboardEvent) {
  const pasted = [...(event.clipboardData?.items ?? [])]
    .filter((i) => i.kind === 'file')
    .map((i) => i.getAsFile())
    .filter((f): f is File => Boolean(f))
  if (pasted.length) {
    event.preventDefault()
    add(pasted)
  }
}
function removeFile(id: string) {
  files.value = files.value.filter((f) => f.id !== id)
  const url = thumbnails.get(id)
  if (url) {
    URL.revokeObjectURL(url)
    thumbnails.delete(id)
  }
  persistFiles()
}
function reset(recall = false) {
  const next = blank()
  if (recall && previous.value)
    Object.assign(next, {
      title: previous.value.title,
      description: previous.value.description,
      kind: previous.value.kind,
      module: previous.value.module,
    })
  draft.value = next
  files.value = []
  error.value = ''
}
async function save() {
  if (busy.value || draft.value.sent || !ready.value || !form.value?.reportValidity()) return
  busy.value = true
  error.value = ''
  const d = draft.value
  try {
    for (const f of files.value) await upload(d.site, f)
    const content = {
      title: d.title,
      description: d.description,
      kind: d.kind,
      module: d.module,
      blob_ids: [...d.existing, ...files.value.map((f) => f.id)],
    }
    if (props.item)
      await request(
        '/feedback/' + props.item.id,
        'PUT',
        { ...content, revision: d.revision },
        undefined,
        d.site,
      )
    else
      await request(
        '/feedback',
        'POST',
        { ...content, id: d.id, site_id: d.site, equipment_id: d.equipment || null },
        undefined,
        d.site,
      )
    d.sent = true
    if (!props.item) {
      previous.value = { ...d }
      try {
        localStorage.setItem(key + '.last', JSON.stringify(d))
      } catch {
        storageError.value = true
      }
    }
    void writeFiles(key + '/' + d.id, []).catch(() => {
      storageError.value = true
    })
    emit('saved')
  } catch (cause) {
    error.value = cause instanceof ApiError ? cause.message : describeError(cause)
  } finally {
    busy.value = false
  }
}
function chooseFiles(event: Event) {
  const input = event.currentTarget as HTMLInputElement
  add([...input.files || []])
  input.value = ''
}
</script>
<template>
  <Dialog
    :title="t(item ? 'Geri bildirimi düzenle' : 'Yeni geri bildirim')"
    :busy="busy"
    @close="emit('close')"
    @paste="paste"
  >
    <form ref="form" class="fb-form" @submit.prevent="save">
      <p v-if="draft.sent" class="notice fb-success" role="status">
        <CheckCircle2 :size="17" />{{ t('Geri bildirim kaydedildi.') }}
      </p>
      <StateNotice variant="error" v-if="error">{{ t(error) }}</StateNotice>
      <StateNotice v-if="storageError">
        {{ t('Tarayıcı taslağı saklayamadı. Göndermeden önce bu pencereyi açık tutun.') }}
      </StateNotice>
      <fieldset :disabled="busy || draft.sent || !ready">
        <div class="fb-form-grid">
          <label v-if="!site && !item" class="fb-wide"
            >{{ t('Tesis')
            }}<select v-model="draft.site" required @change="draft.equipment = ''">
              <option disabled value="">{{ t('Tesis seçin') }}</option>
              <option v-for="s in sites" :key="s.id" :value="s.id">{{ s.name }}</option>
            </select></label
          >
          <label
            >{{ t('Modül')
            }}<select v-model="draft.module">
              <option v-for="id in moduleOptions" :key="id" :value="id">{{ moduleName(id, sites) }}</option>
            </select></label
          >
          <label
            >{{ t('Kategori')
            }}<select v-model="draft.kind">
              <option v-for="(name, id) in categories" :key="id" :value="id">{{ t(name) }}</option>
            </select></label
          >
          <label class="fb-wide"
            >{{ t('Başlık') }}<input v-model="draft.title" required maxlength="160" autofocus
          /></label>
          <label class="fb-wide"
            >{{ t('Açıklama') }}<textarea v-model="draft.description" required maxlength="8000" rows="5" />
          </label>
          <label v-if="!item && contextEquipment" class="fb-wide fb-include-equipment">
            <input type="checkbox" :checked="Boolean(draft.equipment)" @change="draft.equipment=($event.target as HTMLInputElement).checked ? contextEquipment : ''"/>
            {{ t('{asset} bağlamını ekle',{asset: assetName(currentAsset) || contextEquipment}) }}
          </label>
          <span v-else-if="draft.equipment" class="fb-wide muted small"
            >{{ t('Ekipman') }} · {{ draft.equipment }}</span
          >
        </div>
        <p v-if="draft.kind === 'artifacts'" class="muted small">
          {{
            t(
              'Taramayı geçen her ZIP, bu kapsamı görebilen kullanıcılar için Artifacts sayfasında bir ön çalışma kartı oluşturur.',
            )
          }}
        </p>
        <div class="fb-upload" @dragover.prevent @drop.prevent="add([...($event.dataTransfer?.files || [])])">
          <ImagePlus :size="23" />
          <div>
            <strong>{{ t('Resim yapıştırın veya dosya ekleyin') }}</strong
            ><small>PNG · JPEG · GIF · WebP · ZIP · 16 MiB</small>
          </div>
          <Button @click="input?.click()"><Paperclip :size="15" />{{ t('Dosya ekle') }}</Button>
          <input
            ref="input"
            type="file"
            multiple
            hidden
            accept="image/png,image/jpeg,image/gif,image/webp,.zip"
            :aria-label="t('Ekler')"
            @change="chooseFiles"
          />
        </div>
        <ul v-if="files.length || shown.length" class="fb-file-list">
          <li v-for="b in shown" :key="b.id">
            <img
              v-if="b.media_type.startsWith('image/')"
              :src="blobUrl(draft.site, draft.id, b.id, true)"
              alt=""
            /><FileArchive v-else :size="18" /><span>{{ b.filename }}</span
            ><Button variant="ghost" size="icon"
              :aria-label="t('Eki kaldır') + ' ' + b.filename"
              @click="draft.existing = draft.existing.filter((id) => id !== b.id)"
            >
              <X :size="15" />
            </Button>
          </li>
          <li v-for="b in files" :key="b.id">
            <img v-if="b.file.type.startsWith('image/')" :src="preview(b)" alt="" /><FileArchive
              v-else
              :size="18"
            /><span>{{ b.file.name }}</span
            ><Button variant="ghost" size="icon"
              :aria-label="t('Eki kaldır') + ' ' + b.file.name"
              @click="removeFile(b.id)"
            >
              <X :size="15" />
            </Button>
          </li>
        </ul>
      </fieldset>
    </form>
    <template #actions>
      <Button variant="subtle" size="sm"
        v-if="previous && !draft.sent && !draft.title && !draft.description"
        @click="reset(true)"
      >
        {{ t('Son gönderinin metnini kullan') }}
      </Button>
      <Button variant="primary" size="sm" v-if="draft.sent && !item" @click="reset()">
        {{ t('Yeni taslak') }}
      </Button>
      <Button variant="primary" size="sm" v-else-if="!draft.sent" :disabled="busy || !ready" @click="save">
        <Send :size="15" />{{
          t(busy ? 'Kaydediliyor…' : item ? 'Değişiklikleri kaydet' : 'Geri bildirim gönder')
        }}
      </Button>
    </template>
  </Dialog>
</template>

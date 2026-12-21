<script setup lang="ts">
import { t } from '../i18n'
import { assetName, roleLabel, modules, adminTabs as tabs } from '../navigation'
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ArrowDown, ArrowUp, Pencil, RefreshCw, Save, UserMinus } from 'lucide-vue-next'
import RowAction from '../adminshell/RowAction.vue'
import { ApiError, describeError, number, request, session } from '../api'
import { useLoad, useScope } from '../context'
import RecordTable from './RecordTable.vue'
import MailSettings from './MailSettings.vue'
import ReleaseStudio from './ReleaseStudio.vue'
import { Button, ConfirmDialog, StateNotice, useConfirm } from '../ui'

type Row = Record<string,unknown>
type AdminData = {
  daily_active?: number; weekly_active?: number; items?: Row[]; sources?: Row[]; seats?: Row[]
  storage?: { database_bytes: number; postgres: string }; extensions?: string[]; topology?: Row[]
} & Partial<Preferences>
type Preferences = { language: string; timezone: string; display_name: string; module_order: string[]; disabled: string[]; revision: number }
const route = useRoute()
const confirm = useConfirm()
const { siteId, siteAsset, assets } = useScope()
const targetName = computed(() => session.value?.site_catalog?.[siteId.value] || siteAsset.value?.name || siteId.value)
const selected = computed(() => tabs.find(tab => tab.id === route.params.tab) || tabs[0])
const roles = computed(() => session.value?.roles || [])
const allowed = computed(() => roles.value.includes('admin') || roles.value.includes('fde'))
const canSet = computed(() => roles.value.includes('admin'))
const canDev = computed(() => roles.value.includes('fde'))
const search = computed(() => '?site_id=' + encodeURIComponent(siteId.value))
const result = useLoad(async abort => {
  const tab = selected.value.id
  if (!allowed.value || (tab === 'access' && !canSet.value)) return undefined
  const query = search.value + (tab === 'usage' ? '&view=usage' : '')
  return await request<AdminData>('/admin/' + tab + query,'GET',undefined,abort)
})
const modelCatalog = useLoad(async abort => selected.value.id === 'development' && allowed.value
  ? await request<{ models: Row[] }>('/ai/models','GET',undefined,abort) : undefined)
const quality = useLoad(async abort => selected.value.id === 'system' && allowed.value && session.value?.equipment_ids === null
  ? await request<{ sources: Row[]; latest_checks: Row[]; conflicts: Row[] }>('/sources/quality' + search.value,'GET',undefined,abort) : undefined)
const prefs = ref<Preferences>()
const editing = ref<Row>()
const grantRoles = ref<string[]>([])
const grantEquipment = ref<string[]>([])
const allEquipment = ref(false)
const grantActive = ref(false)
const availableEquipment = computed(() => assets.value.filter(asset => asset.kind !== 'site'))
const editSource = ref<Row>()
const editorHeading = ref<HTMLElement>()
let editButton: HTMLButtonElement | null = null
const sourceEnabled = ref(false)
const sourceAllEquipment = ref(true)
const sourceEquipment = ref<string[]>([])
const sourceScopeEdited = ref(false)
const sourceScopeSupported = computed(() => Boolean(editSource.value
  && (Object.hasOwn(editSource.value,'equipment_ids') || Object.hasOwn(editSource.value,'equipment'))))
const busy = ref(false)
const message = ref('')
const error = ref('')
const preferencesConflict = ref(false)
const development = reactive({ tool: 'codex', task: '', branch: '', change_ref: '', status: 'started', cost: '', currency: '', cost_source: '' })
const seat = reactive({ subject: '', provider: 'codex', expires_on: '' })
const roleOptions = ['operator','analyst','author','maintenance','editor','fde','admin']
watch([selected,siteId], () => {
  editing.value = undefined; editSource.value = undefined; prefs.value = undefined
  error.value = ''; message.value = ''; preferencesConflict.value = false
})
watch(() => result.data.value, value => {
  if (selected.value.id !== 'portal' || !value?.revision || !value.module_order) return
  prefs.value = {
    display_name: value.display_name || '', language: value.language || 'en', timezone: value.timezone || 'Europe/Istanbul',
    module_order: [...value.module_order], disabled: [...(value.disabled || [])], revision: value.revision,
  }
})
function focusEditor(event: Event) {
  editButton = event.currentTarget instanceof HTMLButtonElement ? event.currentTarget : null
  void nextTick(() => editorHeading.value?.focus())
}
function closeEditor() {
  editing.value = undefined
  editSource.value = undefined
  void nextTick(() => editButton?.focus())
}
function startGrant(item: Row, event: Event) {
  editing.value = item
  editSource.value = undefined
  grantRoles.value = (item.roles as string[]).slice()
  allEquipment.value = item.equipment == null
  grantEquipment.value = allEquipment.value ? [] : (item.equipment as string[]).slice()
  grantActive.value = Boolean(item.active)
  focusEditor(event)
}
function startSource(item: Row, event: Event) {
  editSource.value = item
  editing.value = undefined
  sourceEnabled.value = Boolean(item.active)
  const grants = item.equipment_ids ?? item.equipment
  sourceEquipment.value = Array.isArray(grants) ? [...grants] : []
  sourceAllEquipment.value = availableEquipment.value.length > 0
    && availableEquipment.value.every(asset => sourceEquipment.value.includes(asset.id))
  sourceScopeEdited.value = false
  focusEditor(event)
}
async function mutate(path: string, method: string, body: unknown, success: string, after: () => void) {
  const current = siteId.value
  const tab = selected.value.id
  busy.value = true
  message.value = ''; error.value = ''; preferencesConflict.value = false
  try {
    const saved = await request(path,method,body,undefined,current)
    if (current !== siteId.value || tab !== selected.value.id) return
    if (tab === 'portal') prefs.value = saved as Preferences
    after()
    message.value = success
    result.refresh()
  } catch (cause) {
    if (current !== siteId.value || tab !== selected.value.id) return
    error.value = describeError(cause)
    preferencesConflict.value = tab === 'portal' && cause instanceof ApiError && cause.status === 409
  }
  finally { busy.value = false }
}
function saveGrant() {
  if (!editing.value) return
  void mutate('/admin/access/users/' + encodeURIComponent(String(editing.value.subject)), 'PATCH', {
    site_id: siteId.value, roles: grantRoles.value, equipment_ids: allEquipment.value ? null : grantEquipment.value, active: grantActive.value,
  }, 'Kullanıcı yetkileri kaydedildi.', closeEditor)
}
function removeGrant(item:Row) {
  confirm.ask({ title: t('Bu kullanıcının tesis erişimi kaldırılsın mı?'), confirmLabel: t('Erişimi kaldır'), destructive: true }, () =>
    void mutate('/admin/access/users/'+encodeURIComponent(String(item.subject)), 'DELETE', undefined, 'Kullanıcı erişimi kaldırıldı.',closeEditor))
}
function saveSource() {
  if (!editSource.value) return
  void mutate('/admin/access/sources/' + encodeURIComponent(String(editSource.value.source_id)),'PATCH',
    { site_id: siteId.value, active: sourceEnabled.value,
      ...(sourceScopeEdited.value ? { equipment_ids: sourceAllEquipment.value ? availableEquipment.value.map(asset => asset.id) : sourceEquipment.value } : {}) }, 'Bağlayıcı yetkisi kaydedildi.', closeEditor)
}
function moveModule(index: number, delta: number) {
  const order = prefs.value?.module_order
  if (!order || !order[index + delta]) return
  order.splice(index + delta,0,order.splice(index,1)[0])
}
function savePreferences() {
  if (!prefs.value) return
  void mutate('/admin/portal','PATCH',prefs.value, 'Portal tercihleri kaydedildi.', () => window.dispatchEvent(new CustomEvent('yont-io-module-preferences', { detail: prefs.value })))
}
function saveDevelopment() {
  void mutate('/admin/development/sessions','POST', { ...development, cost: development.cost === '' ? null : String(development.cost),
    currency: development.currency || null, cost_source: development.cost_source || null, change_ref: development.change_ref || null },
    'Oturum kaydedildi.', () => { development.task = ''; development.branch = ''; development.change_ref = ''; development.cost = ''; development.currency = ''; development.cost_source = '' })
}
function saveSeat() {
  void mutate('/admin/development/seats','PUT',{ ...seat, expires_on: seat.expires_on || null },'Koltuk tahsisi kaydedildi.', () => { seat.subject = ''; seat.expires_on = '' })
}
</script>

<template>
  <ConfirmDialog :controller="confirm" />
  <StateNotice variant="error" v-if="!allowed">{{ t('Yönetim paneline erişim yetkiniz yok.') }}</StateNotice>
  <div v-else class="stack adm-site">
    <StateNotice variant="error" v-if="selected.id === 'access' && !canSet">{{ t('Bu sekme yalnız yöneticilere açıktır.') }}</StateNotice>
    <StateNotice variant="loading" v-if="result.loading.value && !result.data.value">{{ t('Yönetim kayıtları yükleniyor…') }}</StateNotice>
    <StateNotice variant="error" v-if="result.error.value || error">
      {{ t(result.error.value || error) }}
      <Button v-if="preferencesConflict" @click="preferencesConflict = false; error = ''; result.refresh()">{{ t('Güncel tercihleri yükle') }}</Button>
      <Button v-else-if="result.error.value" @click="result.refresh">{{ t('Yeniden dene') }}</Button>
    </StateNotice>
    <StateNotice variant="success" v-if="message">{{ t(message) }}</StateNotice>
    <template v-if="result.data.value">
      <template v-if="selected.id === 'usage'">
        <div class="admin-kpis">
          <section class="panel panel-pad"><h2>{{ t('Günlük etkin kullanıcı') }}</h2><strong>{{ number(result.data.value.daily_active) }}</strong></section>
          <section class="panel panel-pad"><h2>{{ t('Haftalık etkin kullanıcı') }}</h2><strong>{{ number(result.data.value.weekly_active) }}</strong></section>
        </div>
        <section class="panel"><div class="panel-head"><div><h2>{{ t('Modül kullanımı') }}</h2><p>{{ t('Son 7 gün') }}</p></div><Button variant="subtle" @click="result.refresh"><RefreshCw :size="14" />{{ t('Yenile') }}</Button></div>
          <RecordTable :rows="result.data.value.items" :fields="['module','actions','users']" :label="t('Modül kullanımı')" />
        </section>
      </template>
      <template v-if="selected.id === 'access'">
        <section class="panel"><div class="panel-head"><h2>{{ t('Kullanıcı ve ekipman kapsamı') }}</h2></div>
          <RecordTable :rows="result.data.value.items" :fields="['subject','display_name','roles','effective_roles','equipment','active']" :label="t('Kullanıcı ve ekipman kapsamı')">
            <template #action="{item}"><RowAction :label="t('Yetkileri düzenle')" :icon="Pencil" @click="startGrant(item, $event)" /><RowAction v-if="session?.equipment_ids===null && item.subject!==session?.subject && item.active" :label="t('Erişimi kaldır')" :icon="UserMinus" danger :disabled="busy" @click="removeGrant(item)" /></template>
          </RecordTable>
        </section>
        <section class="panel"><div class="panel-head"><h2>{{ t('Bağlayıcı sertifikaları') }}</h2></div>
          <RecordTable :rows="result.data.value.sources" :fields="['cn','source_id','equipment_ids','active']" :label="t('Bağlayıcı sertifikaları')">
            <template #action="{item}"><RowAction :label="t('Durumu düzenle')" :icon="Pencil" @click="startSource(item, $event)" /></template>
          </RecordTable>
        </section>
        <section v-if="editing" class="panel">
          <div class="panel-head"><div><h2 ref="editorHeading" tabindex="-1">{{ t('Kullanıcı yetkileri') }}</h2><p>{{ targetName }} · {{ editing.subject }}</p></div></div>
          <form class="panel-pad form-fields" @submit.prevent="saveGrant">
            <fieldset class="wide"><legend>{{ t('Roller') }}</legend><label v-for="role in roleOptions" :key="role" class="check"><input v-model="grantRoles" type="checkbox" :value="role" />{{ roleLabel(role) }}</label></fieldset>
            <fieldset class="wide"><legend>{{ t('Ekipman kapsamı') }}</legend><label class="check"><input v-model="allEquipment" type="checkbox" />{{ t('Tüm ekipman') }}</label>
              <label v-for="asset in availableEquipment" :key="asset.id" class="check"><input v-model="grantEquipment" :disabled="allEquipment" type="checkbox" :value="asset.id" />{{ assetName(asset) }}</label></fieldset>
            <label class="check"><input v-model="grantActive" type="checkbox" />{{ t('Kullanıcı etkin') }}</label>
            <div class="panel-actions"><Button variant="primary" type="submit" :disabled="busy">{{ t('Yetkileri kaydet') }}</Button><Button @click="closeEditor">{{ t('Vazgeç') }}</Button></div>
          </form>
        </section>
        <section v-if="editSource" class="panel">
          <div class="panel-head"><div><h2 ref="editorHeading" tabindex="-1">{{ t('Bağlayıcı yetkisi') }}</h2><p>{{ targetName }} · {{ editSource.source_id }}</p></div></div>
          <form class="panel-pad form-fields" @submit.prevent="saveSource">
            <fieldset v-if="sourceScopeSupported" class="wide"><legend>{{ t('Bağlayıcı ekipman kapsamı') }}</legend>
              <label class="check"><input v-model="sourceAllEquipment" type="checkbox" @change="sourceScopeEdited = true" />{{ t('Bağlayıcı için tüm ekipman') }}</label>
              <label v-for="asset in availableEquipment" :key="asset.id" class="check">
                <input v-model="sourceEquipment" :disabled="sourceAllEquipment" type="checkbox" :value="asset.id" @change="sourceScopeEdited = true" />{{ assetName(asset) }}
              </label>
            </fieldset>
            <label class="check"><input v-model="sourceEnabled" type="checkbox" />{{ t('Bağlayıcı etkin') }}</label>
            <div class="panel-actions"><Button variant="primary" type="submit" :disabled="busy">{{ t('Durumu kaydet') }}</Button><Button @click="closeEditor">{{ t('Vazgeç') }}</Button></div>
          </form>
        </section>
      </template>
      <section v-if="selected.id === 'portal' && prefs" class="panel">
        <div class="panel-head"><div><h2>{{ t('Portal tercihleri') }}</h2><p>{{ targetName }} {{ t('· Revizyon') }} {{ prefs.revision }}</p></div></div>
        <form class="panel-pad form-fields" @submit.prevent="savePreferences">
          <div class="form-intro"><h3>{{ t('Kurulum') }}</h3><p>{{ t('Ad, dil ve saat dilimi bu kurulumun tüm kullanıcıları için geçerlidir.') }}</p></div>
          <label>{{ t('Kurulum adı') }} <input v-model="prefs.display_name" :readonly="!canSet" maxlength="100" /></label>
          <label>{{ t('Kurulum dili') }} <select v-model="prefs.language" :disabled="!canSet"><option value="tr">Türkçe</option><option value="en">English</option></select></label>
          <label>{{ t('Saat dilimi tercihi') }} <input v-model="prefs.timezone" :readonly="!canSet" placeholder="Europe/Istanbul" /></label>
          <fieldset class="wide"><legend>{{ t('Modüllerin sırası ve görünürlüğü') }}</legend>
            <div v-for="(id,index) in prefs.module_order" :key="id" class="module-pref">
              <label class="check"><input type="checkbox" :checked="!prefs.disabled.includes(id)" :disabled="!canSet" @change="prefs.disabled.includes(id) ? prefs.disabled = prefs.disabled.filter(item => item !== id) : prefs.disabled.push(id)" />{{ t(modules.find(module => module.id === id)?.label || id) }}</label>
              <div class="panel-actions"><Button variant="ghost" size="icon" :aria-label="t('{id} yukarı', { id })" :disabled="!canSet || !index" @click="moveModule(index,-1)"><ArrowUp :size="15" /></Button><Button variant="ghost" size="icon" :aria-label="t('{id} aşağı', { id })" :disabled="!canSet || index + 1 === prefs.module_order.length" @click="moveModule(index,1)"><ArrowDown :size="15" /></Button></div>
            </div>
          </fieldset>
          <Button variant="primary" v-if="canSet" type="submit" :disabled="busy"><Save :size="15" />{{ t('Tercihleri kaydet') }}</Button>
        </form>
      </section>
      <MailSettings v-if="selected.id === 'portal' && canSet" />
      <template v-if="selected.id === 'development'">
        <ReleaseStudio v-if="canDev && session?.equipment_ids === null" />
        <section class="panel"><div class="panel-head"><h2>{{ t('Yerel model kataloğu') }}</h2></div>
          <StateNotice variant="error" v-if="modelCatalog.error.value">{{ t(modelCatalog.error.value) }}</StateNotice>
          <RecordTable v-else :rows="modelCatalog.data.value?.models" :fields="['id','task','revision','runner','configured','license']" :label="t('Yerel model kataloğu')" />
        </section>
        <section class="panel"><div class="panel-head"><h2>{{ t('Yapay zekâ oturumları') }}</h2></div>
          <RecordTable :rows="result.data.value.items" :fields="['owner','tool','task','branch','change_ref','status','started_at','cost','currency','cost_source']" :label="t('Yapay zekâ oturumları')" />
          <form v-if="canDev" class="panel-pad form-fields" @submit.prevent="saveDevelopment">
            <div class="form-intro"><h3>{{ t('Oturum ekle') }}</h3><p>{{ t('Yapay zekâ ile yürütülen bir çalışmayı görev, dal ve maliyetiyle kaydedin.') }}</p></div>
            <label>{{ t('Araç') }} <select v-model="development.tool"><option value="codex">Codex</option><option value="claude">Claude</option><option value="local">{{ t('Yerel') }}</option></select></label>
            <label>{{ t('Görev') }} <input v-model="development.task" required maxlength="220" /></label>
            <label>{{ t('Dal') }} <input v-model="development.branch" maxlength="180" /></label>
            <label>{{ t('Değişiklik kaydı') }} <input v-model="development.change_ref" maxlength="200" /></label>
            <label>{{ t('Durum') }} <select v-model="development.status"><option value="started">{{ t('Başladı') }}</option><option value="completed">{{ t('Tamamlandı') }}</option><option value="failed">{{ t('Başarısız') }}</option></select></label>
            <label>{{ t('Maliyet') }} <input v-model="development.cost" type="number" min="0" step="0.000001" /></label>
            <label>{{ t('Para birimi') }} <input v-model="development.currency" maxlength="3" pattern="[A-Z]{3}" :required="development.cost !== ''" /></label>
            <label>{{ t('Maliyet kaynağı') }} <input v-model="development.cost_source" maxlength="100" :required="development.cost !== ''" /></label>
            <Button variant="primary" type="submit" :disabled="busy">{{ t('Oturum ekle') }}</Button>
          </form>
        </section>
        <section class="panel"><div class="panel-head"><h2>{{ t('Yapay zekâ lisansları') }}</h2></div>
          <RecordTable :rows="result.data.value.seats" :fields="['subject','provider','expires_on']" :label="t('Yapay zekâ lisansları')" />
          <form v-if="canSet" class="panel-pad form-fields" @submit.prevent="saveSeat">
            <div class="form-intro"><h3>{{ t('Tahsis ekle') }}</h3><p>{{ t('Bir kullanıcıya sağlayıcı lisansı atayın; bitiş tarihi boş bırakılabilir.') }}</p></div>
            <label>{{ t('Kullanıcı kimliği') }} <input v-model="seat.subject" required maxlength="160" /></label>
            <label>{{ t('Sağlayıcı') }} <select v-model="seat.provider"><option value="codex">Codex</option><option value="claude">Claude</option><option value="local">{{ t('Yerel') }}</option></select></label>
            <label>{{ t('Bitiş tarihi') }} <input v-model="seat.expires_on" type="date" /></label>
            <Button variant="primary" type="submit" :disabled="busy">{{ t('Tahsis ekle') }}</Button>
          </form>
        </section>
      </template>
      <template v-if="selected.id === 'system'">
        <section class="panel"><div class="panel-head"><h2>{{ t('Depolama ve topoloji') }}</h2></div>
          <div class="panel-pad"><dl class="ledger">
            <dt>{{ t('Veritabanı') }}</dt><dd>PostgreSQL {{ result.data.value.storage?.postgres }}</dd>
            <dt>{{ t('Veritabanı boyutu') }}</dt><dd>{{ number(result.data.value.storage?.database_bytes,0) }} {{ t('bayt') }}</dd>
            <dt>{{ t('Uzantılar') }}</dt><dd>{{ result.data.value.extensions?.join(', ') || '—' }}</dd>
          </dl></div>
          <RecordTable :rows="result.data.value.items" :fields="['source_id','active']" :label="t('Bağlayıcılar')" />
        </section>
        <section v-if="result.data.value.topology?.length" class="panel"><div class="panel-head"><h2>{{ t('Tesis izleme') }}</h2><Button variant="subtle" @click="result.refresh"><RefreshCw :size="14" />{{ t('Yenile') }}</Button></div>
          <RecordTable :rows="result.data.value.topology" :fields="['target','status','reading','observed_at']" :label="t('Tesis izleme')" />
        </section>
        <StateNotice variant="error" v-if="quality.error.value">{{ t(quality.error.value) }}</StateNotice>
        <section class="panel"><div class="panel-head"><h2>{{ t('Ölçüm kaynakları') }}</h2><Button variant="subtle" @click="quality.refresh"><RefreshCw :size="14" />{{ t('Yenile') }}</Button></div><RecordTable :rows="quality.data.value?.sources" :label="t('Ölçüm kaynakları')" /></section>
        <section class="panel"><div class="panel-head"><h2>{{ t('Son kaynak uzlaştırmaları') }}</h2></div><RecordTable :rows="quality.data.value?.latest_checks" :label="t('Son kaynak uzlaştırmaları')" /></section>
        <section class="panel"><div class="panel-head"><h2>{{ t('Kaynak çakışmaları') }}</h2></div><RecordTable :rows="quality.data.value?.conflicts" :label="t('Kaynak çakışmaları')" /></section>
      </template>
    </template>
  </div>
</template>

<style scoped>
.admin-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; }
.admin-kpis .panel { display: grid; align-content: space-between; gap: 12px; min-height: 104px; }
.admin-kpis h2 { font: 560 var(--text-sm) / 1.35 'DM Sans', Arial, sans-serif; letter-spacing: 0; color: var(--dim); }
.admin-kpis strong { display: block; font: 650 var(--text-2xl) / 1.1 var(--body-font); letter-spacing: -.03em; font-variant-numeric: tabular-nums; }
.admin-kpis .panel:first-child { background: var(--tint); border-color: var(--tint-border); }
fieldset { border: 1px solid var(--line); border-radius: 7px; margin: 0; min-width: 0; }
legend { color: var(--dim); font-size: var(--text-sm); }
.check { display: inline-flex; align-items: center; margin-right: 12px; }
.check input { min-height: 28px; accent-color: var(--accent); }
.module-pref { display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid var(--line); padding-block: 4px; }
.module-pref:last-child { border: 0; }
</style>

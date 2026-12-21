<script setup lang="ts">
import { computed, inject, ref, watch } from 'vue'
import { ArrowDown, ArrowUp, X } from 'lucide-vue-next'
import { ApiError, describeError } from '../api'
import { customField, defaultColumns, type FleetColumn } from '../fleetColumns'
import { t } from '../i18n'
import { settingsKey } from '../landing'
const settings = inject(settingsKey)!
const draft=ref<FleetColumn[]>([]),rev=ref(0),dirty=ref(false),busy=ref(false),notice=ref(''),conflict=ref(false),key=ref('')
const newKey=computed(()=>key.value.trim())
const canAdd=computed(()=>customField.test(newKey.value) && !draft.value.some(c=>c.field==='attr.'+newKey.value) && draft.value.length<48)
function load() {
  draft.value=JSON.parse(JSON.stringify(settings.fleetColumns.value))
  rev.value=settings.fleetRevision.value; dirty.value=false; conflict.value=false; notice.value=''
}
watch(settings.fleetRevision,()=>{if(!dirty.value) load()},{immediate:true})
function edit() {dirty.value=true; notice.value=''}
function move(i:number,d:number) { const [c]=draft.value.splice(i,1);draft.value.splice(i+d,0,c);edit() }
function restore() {draft.value=JSON.parse(JSON.stringify(defaultColumns));edit()}
function add() {
  if (!canAdd.value) return
  draft.value.push({field:'attr.'+newKey.value,label:{en:newKey.value,tr:newKey.value},visible:true,format:'text',unit:''})
  key.value='';edit()
}
async function save() {
  busy.value=true
  try {rev.value=await settings.saveColumns(draft.value,rev.value);dirty.value=false;notice.value='Filo kolonları kaydedildi.'}
  catch(e) {notice.value=describeError(e);conflict.value=e instanceof ApiError && e.status===409}
  finally {busy.value=false}
}
async function reload() {await settings.refresh();if(settings.status.value==='online') load()}
</script>
<template>
  <section class="panel fleet-columns-admin">
    <form class="panel-pad" @submit.prevent="save">
      <div v-for="(c,i) in draft" :key="c.field" class="fleet-column-row">
        <label class="fleet-field-check"><input v-model="c.visible" type="checkbox" :aria-label="t('Göster')+' · '+c.field" @change="edit"/><code>{{ c.field }}</code></label>
        <label>TR<input v-model="c.label.tr" :aria-label="'TR · '+c.field" required maxlength="48" @input="edit"/></label>
        <label>EN<input v-model="c.label.en" :aria-label="'EN · '+c.field" required maxlength="48" @input="edit"/></label>
        <div class="column-order"><button type="button" :aria-label="t('Yukarı taşı')+' · '+c.field" :disabled="i===0" @click="move(i,-1)"><ArrowUp :size="14"/></button><button type="button" :aria-label="t('Aşağı taşı')+' · '+c.field" :disabled="i===draft.length-1" @click="move(i,1)"><ArrowDown :size="14"/></button>
          <button v-if="c.field.startsWith('attr.')" type="button" :aria-label="t('Kaldır')+' · '+c.field" @click="draft.splice(i,1);edit()"><X :size="14"/></button></div>
        <template v-if="c.field.startsWith('attr.')"><label>{{ t('Biçim') }}<select v-model="c.format" @change="edit"><option value="text">{{ t('Metin') }}</option><option value="number">{{ t('Sayı') }}</option><option value="date">{{ t('Tarih') }}</option></select></label><label>{{ t('Birim') }}<input v-model="c.unit" maxlength="24" @input="edit"/></label></template>
      </div>
      <div class="fleet-column-add"><label>{{ t('Tesis özelliği') }}<input v-model="key" :placeholder="t('Örn. region')" @keydown.enter.prevent="add"/></label><button type="button" :disabled="!canAdd" @click="add">{{ t('Kolon ekle') }}</button></div>
      <p v-if="notice" role="status" class="notice">{{ t(notice) }}</p>
      <div class="fleet-column-buttons"><button class="primary" type="submit" :disabled="!dirty || !rev || busy || conflict || !draft.some(c=>c.visible)">{{ t('Kaydet') }}</button><button type="button" @click="restore">{{ t('Varsayılan kolonlar') }}</button><button v-if="conflict || !rev" type="button" @click="reload">{{ t('Güncel ayarları yükle') }}</button></div>
    </form>
  </section>
</template>
<style scoped>
.fleet-columns-admin {max-width:920px}
.fleet-column-row {display:grid;grid-template-columns:minmax(92px,.8fr) repeat(2,minmax(0,1fr)) auto;gap:8px;align-items:center;border-bottom:1px solid var(--line);padding:7px 0}
.fleet-column-row label,.fleet-column-add label {display:grid;gap:3px;font-size:var(--text-xs);color:var(--dim)}.fleet-column-row input:not([type=checkbox]) {width:100%}
.fleet-column-row .fleet-field-check {display:flex;align-items:center;overflow-wrap:anywhere;color:var(--text)}.column-order,.fleet-column-add,.fleet-column-buttons {display:flex;align-items:end;gap:6px;flex-wrap:wrap}.column-order button {padding:5px;min-height:30px}
.fleet-column-add,.fleet-column-buttons {margin-top:16px}
@media(max-width:640px){.fleet-column-row {grid-template-columns:repeat(2,minmax(0,1fr))}.fleet-field-check {grid-column:1/-1}.column-order{grid-column:1/-1}}
</style>

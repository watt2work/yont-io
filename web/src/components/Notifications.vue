<script setup lang="ts">
import { assetName } from '../navigation'
import { t } from '../i18n'
import { computed, nextTick, ref } from 'vue'
import { Bell, ChevronRight, RefreshCw, X } from 'lucide-vue-next'
import { request, utc } from '../api'
import { useLoad, useScope } from '../context'

type Notice = { transition_id: string; alarm_id: string; equipment_id: string; kind: string; revision: number; changed_at: string }
const { siteId, assets } = useScope()
const open = ref(false)
const trigger = ref<HTMLButtonElement>()
const closeButton = ref<HTMLButtonElement>()
const items = useLoad(async abort => open.value
  ? await request<{ items: Notice[]; feedback?:{id:string; title:string; at:string; body:string}[] }>('/notifications?site_id=' + encodeURIComponent(siteId.value),'GET',undefined,abort)
  : undefined)
const labels: Record<string,string> = {
  opened: 'Alarm açıldı', corrected: 'Alarm kanıtı güncellendi', returned_to_normal: 'Normal duruma döndü',
  acknowledge: 'Alarm alındı', open_case: 'Bakım vakası açıldı', handover: 'Vardiya devri istendi',
  accept_handover: 'Vardiya devri kabul edildi', close_case: 'Bakım vakası kapandı',
}
const names = computed(() => new Map(assets.value.map(asset => [asset.id, assetName(asset)])))
async function toggle() {
  if (open.value) { close(); return }
  open.value = true
  await nextTick()
  closeButton.value?.focus()
}
function close(focus = true) {
  open.value = false
  if (focus) trigger.value?.focus()
}
</script>
<template>
  <div class="inbox" @keydown.esc.stop="close()">
    <button ref="trigger" type="button" class="icon-button" :aria-label="t('Bildirimler')" aria-controls="alarm-inbox" :aria-expanded="open" @click="toggle"><Bell :size="17" /></button>
    <section v-if="open" id="alarm-inbox" class="panel inbox-popup" :aria-label="t('Bildirim kutusu')">
      <div class="panel-head">
        <div><h2>{{ t('Bildirimler') }}</h2><p>{{ t('Tesis alarm ve bakım geçişleri') }}</p></div>
        <div class="panel-actions">
          <button type="button" class="icon-button" :aria-label="t('Bildirimleri yenile')" @click="items.refresh"><RefreshCw :size="15" /></button>
          <button ref="closeButton" type="button" class="icon-button" :aria-label="t('Bildirimleri kapat')" @click="close()"><X :size="16" /></button>
        </div>
      </div>
      <p v-if="items.loading.value && !items.data.value" class="empty" role="status">{{ t('Bildirimler yükleniyor…') }}</p>
      <p v-else-if="items.error.value" class="notice error" role="alert">{{ t(items.error.value) }}</p>
      <ul v-else-if="items.data.value?.items.length || items.data.value?.feedback?.length" class="notice-list scroll-quiet">
        <li v-for="q in items.data.value.feedback" :key="q.id"><RouterLink :to="{name:'feedback',query:{site:siteId,item:q.id}}" @click="close(false)"><span><strong>{{ t('Geri bildiriminiz hakkında soru') }} · {{ q.title }}</strong><small>{{ q.body }} · {{ utc(q.at) }} UTC</small></span><ChevronRight :size="15"/></RouterLink></li>
        <li v-for="item in items.data.value.items" :key="item.transition_id">
          <RouterLink :to="{name:'events',query:{site:siteId,equipment:item.equipment_id,alarm:item.alarm_id}}" @click="close(false)">
            <span><strong>{{ t(labels[item.kind] || item.kind) }}</strong><small>{{ names.get(item.equipment_id) || item.equipment_id }} · {{ utc(item.changed_at) }} UTC · r{{ item.revision }}</small></span><ChevronRight :size="15" />
          </RouterLink>
        </li>
      </ul>
      <p v-else class="empty">{{ t('Bu tesis için bildirim yok.') }}</p>
    </section>
  </div>
</template>
<style scoped>
.inbox { position: relative; }
.inbox-popup { position: absolute; right: 0; top: 46px; z-index: 5; width: min(370px,calc(100vw - 24px)); box-shadow: 0 14px 32px #0006; }
.notice-list { list-style: none; margin: 0; padding: 0; max-height: min(55vh,430px); overflow: auto; }
.notice-list a { display: flex; justify-content: space-between; align-items: center; gap: 7px; color: var(--text); padding: 10px 15px; border-bottom: 1px solid var(--line); font-size: var(--text-base); }
.notice-list a:hover { background: var(--hover); }
.notice-list small { display: block; color: var(--dim); margin-top: 5px; }
@media (max-width: 680px) { .inbox-popup { position: fixed; top: 74px; right: 12px; } }
</style>

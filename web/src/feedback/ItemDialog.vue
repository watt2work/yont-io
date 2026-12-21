<script setup lang="ts">
import { Button, StateNotice } from '../ui'
import { computed, ref } from 'vue'
import { Download, ExternalLink, MessageCircle } from 'lucide-vue-next'
import { describeError, identity, request, utc, type Alarm } from '../api'
import { useLoad } from '../context'
import { t } from '../i18n'
import { feedbackStatus, signalLabel } from '../navigation'
import Dialog from './Dialog.vue'
import { scanLabel } from './messages'
import { blobUrl, categories, moduleName, transitions, type Detail, type Site } from './model'
const props = defineProps<{
  item: Detail
  action: 'detail' | 'ask' | 'alarm' | 'delete' | 'status'
  admin: boolean
  work: boolean
  sites: Site[]
}>()
const emit = defineEmits<{ close: []; changed: []; deleted: [] }>()
const base = '/feedback/' + props.item.id,
  site = props.item.site_id
const busy = ref(false),
  error = ref(''),
  message = ref(''),
  text = ref(''),
  alarm = ref(props.item.alarm_id || '')
const mode = ref(props.action)
const isOwner = computed(() => props.item.owner === identity.value?.subject)
const next = ref(transitions[props.item.status]?.[0] || '')
const change = ref(props.item.change_ref || ''),
  test = ref(props.item.test_ref || ''),
  release = ref(props.item.release_ref || ''),
  resolution = ref(props.item.resolution || '')
const heading = computed(() =>
  t(
    {
      detail: 'Geri bildirim',
      ask: 'Talep sahibine sor',
      alarm: 'Alarma yönlendir',
      delete: 'Geri bildirimi sil',
      status: 'İşi güncelle',
    }[mode.value],
  ),
)
const alarms = useLoad(async (signal) => {
  if (mode.value !== 'alarm') return []
  const q = new URLSearchParams({ site_id: site })
  if (props.item.equipment_id) q.set('equipment_id', props.item.equipment_id)
  return (await request<{ events: Alarm[] }>('/events?' + q, 'GET', undefined, signal, site)).events
})
async function save() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  message.value = ''
  try {
    if (mode.value === 'delete') {
      await request(base, 'DELETE', undefined, undefined, site)
      emit('deleted')
      return
    }
    if (mode.value === 'alarm')
      await request(base + '/alarm', 'PUT', { alarm_id: alarm.value }, undefined, site)
    else if (mode.value === 'status')
      await request(
        base,
        'PATCH',
        {
          status: next.value,
          change_ref: change.value || null,
          test_ref: test.value || null,
          release_ref: release.value || null,
          resolution: resolution.value || null,
        },
        undefined,
        site,
      )
    else {
      await request(
        base + '/messages',
        'POST',
        { kind: mode.value === 'ask' ? 'question' : 'reply', body: text.value },
        undefined,
        site,
      )
      text.value = ''
    }
    message.value = mode.value === 'ask' ? 'Soru talep sahibine iletildi.' : 'Kaydedildi.'
    mode.value = 'detail'
    emit('changed')
  } catch (cause) {
    error.value = describeError(cause)
  } finally {
    busy.value = false
  }
}
function changeStatus() {
  mode.value = 'status'
  next.value = transitions[props.item.status]?.[0] ?? ''
}
</script>
<template>
  <Dialog :title="heading" :busy="busy" @close="emit('close')">
    <StateNotice variant="error" v-if="error || alarms.error.value">
      {{ t(error || alarms.error.value) }}
    </StateNotice>
    <StateNotice variant="success" v-if="message">{{ t(message) }}</StateNotice>
    <h3 class="fb-detail-title">{{ item.title }}</h3>
    <p class="muted small">
      {{ moduleName(item.module, sites) }} · {{ t(categories[item.kind]) }} · {{ item.owner }} ·
      {{ utc(item.created_at) }} UTC
    </p>
    <StateNotice v-if="mode === 'delete'">{{ t('Bu talep, ekleri ve yazışmaları silinecek.') }}</StateNotice>
    <form v-else-if="mode === 'alarm'" id="fb-item-form" class="fb-form" @submit.prevent="save">
      <label
        >{{ t('Alarm')
        }}<select v-model="alarm" required>
          <option disabled value="">{{ t('Alarm seçin') }}</option>
          <option v-for="a in alarms.data.value" :key="a.alarm_id" :value="a.alarm_id">
            {{ signalLabel(a.signal) }} · {{ a.equipment_id }} · {{ utc(a.opened_at) }}
          </option>
        </select></label
      >
      <p v-if="!alarms.loading.value && !alarms.data.value?.length" class="muted">
        {{ t('Bu kapsamda yönlendirilebilecek alarm yok.') }}
      </p>
    </form>
    <form v-else-if="mode === 'status'" id="fb-item-form" class="fb-form fb-form-grid" @submit.prevent="save">
      <label class="fb-wide"
        >{{ t('Yeni durum')
        }}<select v-model="next" required>
          <option v-for="s in transitions[item.status]" :key="s" :value="s">{{ feedbackStatus(s) }}</option>
        </select></label
      >
      <label
        >{{ t('Değişiklik kaydı')
        }}<input v-model="change" maxlength="300" :required="next === 'tested'" /></label
      ><label
        >{{ t('Test kanıtı') }}<input v-model="test" maxlength="300" :required="next === 'tested'"
      /></label>
      <label
        >{{ t('Sürüm kaydı') }}<input v-model="release" maxlength="300" :required="next === 'released'"
      /></label>
      <label class="fb-wide"
        >{{ t('Sonuç / gerekçe')
        }}<textarea v-model="resolution" maxlength="2000" :required="next === 'rolled_back'" />
      </label>
    </form>
    <template v-else>
      <p class="fb-preserve">{{ item.description }}</p>
      <p v-if="item.resolution" class="fb-preserve">{{ item.resolution }}</p>
      <p v-if="item.change_ref || item.test_ref || item.release_ref" class="muted small">
        {{ [item.change_ref, item.test_ref, item.release_ref].filter(Boolean).join(' · ') }}
      </p>
      <ul v-if="item.blobs.length" class="fb-file-list">
        <li v-for="b in item.blobs" :key="b.id">
          <img v-if="b.media_type.startsWith('image/')" :src="blobUrl(site, item.id, b.id, true)" alt="" />
          <a
            v-if="!b.scan_state || b.scan_state === 'clean'"
            :href="blobUrl(site, item.id, b.id)"
            :download="b.filename"
            ><Download :size="14" /> {{ b.filename }}</a
          >
          <span v-else>{{ b.filename }}</span>
          <small v-if="b.scan_state">{{ t(scanLabel(b.scan_state, b.scan_reason)) }}</small>
          <RouterLink v-if="b.card_available" :to="{ name: 'artifacts', query: { site, study: b.id } }"
            >{{ t('Çalışmayı aç') }} <ExternalLink :size="14"
          /></RouterLink>
        </li>
      </ul>
      <RouterLink
        v-if="item.alarm_id"
        :to="{ name: 'events', query: { site, equipment: item.alarm_equipment, alarm: item.alarm_id } }"
        >{{ t('Bağlı alarmı aç') }} <ExternalLink :size="14"
      /></RouterLink>
      <div class="fb-thread" v-if="item.messages.length">
        <h4><MessageCircle :size="15" /> {{ t('Yazışma') }}</h4>
        <article v-for="(m, i) in item.messages" :key="i">
          <small>{{ m.actor }} · {{ utc(m.at) }} UTC</small>
          <p>{{ m.body }}</p>
        </article>
      </div>
      <form
        v-if="mode === 'ask' || (isOwner && item.messages.length)"
        id="fb-item-form"
        class="fb-form"
        @submit.prevent="save"
      >
        <label
          >{{ t(mode === 'ask' ? 'Sorunuz' : 'Yanıtınız')
          }}<textarea v-model="text" required maxlength="4000" rows="3" />
        </label>
      </form>
    </template>
    <template #actions>
      <button type="button" v-if="mode === 'delete'" class="fb-danger" :disabled="busy" @click="save">
        {{ t('Sil') }}
      </button>
      <Button variant="primary" size="sm"
        v-else-if="mode !== 'detail' || (isOwner && item.messages.length && text.trim())"
        form="fb-item-form"
        type="submit"
        :disabled="busy || (mode === 'alarm' && !alarm)"
      >
        {{ t(mode === 'ask' ? 'Soruyu gönder' : mode === 'detail' ? 'Yanıtı gönder' : 'Kaydet') }}
      </Button>
      <Button size="sm"
        v-else-if="work"
        @click="changeStatus"
      >
        {{ t('İşi güncelle') }}
      </Button>
    </template>
  </Dialog>
</template>

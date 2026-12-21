<script setup lang="ts">
import { Button, StateNotice } from '../ui'
import { message as notice, t, type Message } from '../i18n'
import { computed, ref, watch } from 'vue'
import { Mail, RefreshCw, Save } from 'lucide-vue-next'
import { describeError, request } from '../api'
import { useLoad } from '../context'

type Preferences = { recipient: string; subject_template: string; enabled: boolean; revision: number }
type MailSettingsData = Preferences & { transport_configured: boolean; deliveries: { state: string; count: number }[] }
const load = useLoad(abort => request<MailSettingsData>('/admin/portal/mail','GET',undefined,abort))
const edit = ref<Preferences>()
const busy = ref(false)
const error = ref('')
const message = ref<string | Message>('')
const states: Record<string,string> = { queued: 'Sırada', sending: 'Gönderiliyor', delivered: 'Teslim edildi', review: 'İnceleme gerekli' }
watch(() => load.data.value, mail => {
  if (!mail) return
  const { recipient, subject_template, enabled, revision } = mail
  edit.value = { recipient, subject_template, enabled, revision }
})
const savedInForm = computed(() => load.data.value?.enabled && edit.value?.enabled
  && load.data.value.recipient === edit.value.recipient && load.data.value.subject_template === edit.value.subject_template)
async function save() {
  if (!edit.value) return
  busy.value = true
  error.value = ''; message.value = ''
  try {
    const current = await request<Preferences>('/admin/portal/mail','PUT',edit.value)
    edit.value = current
    message.value = notice('Posta ayarları kaydedildi. Revizyon {revision}.', { revision: current.revision })
    load.refresh()
  } catch (cause) { error.value = describeError(cause) }
  finally { busy.value = false }
}
async function testMail() {
  if (!savedInForm.value) return
  busy.value = true
  error.value = ''; message.value = ''
  try {
    const result = await request<{ id: string; state: string }>('/admin/portal/mail/test','POST')
    message.value = notice('Test iletisi sıraya alındı. İş kimliği {id}.', { id: result.id })
    load.refresh()
  } catch (cause) { error.value = describeError(cause) }
  finally { busy.value = false }
}
</script>
<template>
  <section class="panel" :aria-label="t('Posta bildirimleri')">
    <div class="panel-head"><div><h2>{{ t('Posta bildirimleri') }}</h2><p>{{ t('Tesis alarm geçişlerinin alıcısı ve teslim durumu') }}</p></div><Mail :size="18" class="muted" /></div>
    <p v-if="load.loading.value && !edit" class="empty" role="status">{{ t('Posta ayarları yükleniyor…') }}</p>
    <StateNotice variant="error" v-if="load.error.value || error">{{ t(load.error.value || error) }}</StateNotice>
    <StateNotice variant="success" v-if="message">{{ t(message) }}</StateNotice>
    <template v-if="edit">
      <form class="panel-pad form-fields" @submit.prevent="save">
        <label>{{ t('Bildirim alıcısı') }} <input v-model="edit.recipient" type="email" placeholder="operator@yont-io.test" maxlength="240" required /></label>
        <label>{{ t('Konu şablonu') }} <input v-model="edit.subject_template" maxlength="200" required /></label>
        <label class="check"><input v-model="edit.enabled" type="checkbox" />{{ t('Posta gönderimi etkin') }}</label>
        <div class="panel-actions wide">
          <Button variant="primary" type="submit" :disabled="busy"><Save :size="15" />{{ t('Posta ayarlarını kaydet') }}</Button>
          <Button :disabled="busy || !savedInForm" @click="testMail">{{ t('Test iletisi sıraya al') }}</Button>
        </div>
      </form>
      <div class="panel-footer small muted">
        <span>SMTP {{ load.data.value?.transport_configured ? t('yapılandırıldı') : t('henüz yapılandırılmadı') }}</span>
        <span v-for="row in load.data.value?.deliveries || []" :key="row.state" class="tag">{{ t(states[row.state] || row.state) }} · {{ row.count }}</span>
        <Button variant="subtle" @click="load.refresh"><RefreshCw :size="14" />{{ t('Durumu yenile') }}</Button>
      </div>
    </template>
  </section>
</template>
<style scoped>
.check { display: inline-flex; align-items: center; min-height: 39px; }
.check input { min-height: 20px; accent-color: var(--accent); }
.panel-footer { align-items: center; }
</style>

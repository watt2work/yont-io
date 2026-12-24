<script setup lang="ts">
import { ref } from 'vue'
import { ApiError, request } from '../api'
import { t } from '../i18n'
import { language } from '../preferences'
import { Button, Dialog, Field, Input } from '../ui'

const open = defineModel<boolean>('open', {default: false})
const email = ref('')
const pending = ref(false)
const sent = ref(false)
const error = ref('')

async function submit() {
  if (pending.value || sent.value) return
  pending.value = true
  error.value = ''
  try {
    await request('/santralpilot/demo-requests', 'POST', {email: email.value.trim(), language: language.value})
    sent.value = true
  } catch (cause) {
    if (cause instanceof ApiError && cause.status === 422) error.value = 'Geçerli bir e-posta adresi girin.'
    else if (cause instanceof ApiError && cause.status === 429) error.value = 'Çok fazla talep gönderildi. Lütfen daha sonra tekrar deneyin.'
    else error.value = 'Talebin gönderildiği doğrulanamadı. Tekrar deneyebilir veya ekibe e-posta yazabilirsiniz.'
  } finally {
    pending.value = false
  }
}
</script>

<template>
  <Dialog v-model:open="open" :title="t('SantralPilot AI demosu talep edin')"
    :description="language === 'tr' ? 'Demo için size e-posta ile ulaşıp bir görüşme planlayacağız.' : 'We will email you to arrange a demonstration.'">
    <p v-if="sent" role="status">{{ t('Demo talebiniz gönderildi.') }}</p>
    <form v-else class="demo-request-form grid gap-4" @submit.prevent="submit">
      <Field :label="t('E-posta adresi')" v-slot="{id}">
        <Input :id="id" v-model="email" type="email" name="email" autocomplete="email" required maxlength="254" :disabled="pending" />
      </Field>
      <p v-if="error" role="alert">{{ t(error) }} <a href="mailto:hello@watt2work.com">hello@watt2work.com</a></p>
      <Button type="submit" variant="primary" class="min-h-11" :disabled="pending">{{ t(pending ? 'Gönderiliyor…' : 'Talebi gönder') }}</Button>
    </form>
  </Dialog>
</template>

<script setup lang="ts">
import { UserPlus } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { AccessError, grantPlatformAccess } from '../accessApi'
import { t } from '../i18n'
import { Button, Dialog, toast } from '../ui'

const emit = defineEmits<{ granted: [] }>()
const open = ref(false)
const input = ref('')
const saving = ref(false)
const error = ref('')
const emails = computed(() => [...new Set(input.value.split(/\r?\n/).map(line => line.trim().toLowerCase()).filter(Boolean))])

function start() {
  input.value = ''
  error.value = ''
  open.value = true
}

async function grant() {
  if (saving.value || !emails.value.length) return
  error.value = ''
  saving.value = true
  try {
    const { count } = await grantPlatformAccess(emails.value)
    open.value = false
    toast(t('{n} adres için platform yöneticiliği tanımlandı.', { n: count }), { variant: 'success' })
    emit('granted')
  } catch (cause) {
    if (cause instanceof AccessError && cause.status === 409) {
      error.value = t('{email} hesabı devre dışı. Listeden çıkarıp tekrar deneyin.', { email: cause.message })
    } else if (cause instanceof AccessError && cause.status === 422) {
      error.value = t('Her satıra geçerli bir e-posta adresi girin. En fazla 50 adres ekleyebilirsiniz.')
    } else {
      error.value = t('İşlem tamamlanamadı. Tekrar deneyin.')
    }
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <Button :disabled="saving" @click="start">
    <UserPlus :size="15" aria-hidden="true" />{{ t('Platform yöneticisi ekle') }}
  </Button>
  <Dialog v-model:open="open" :title="t('Platform yöneticisi ekle')" :description="t('Her satıra bir e-posta adresi girin. Adresini doğrulayan kullanıcı Deep Console ve tesis yönetimine erişebilir.')">
    <form class="grid gap-4" @submit.prevent="grant">
      <label class="grid gap-2 text-base font-medium">
        {{ t('E-posta adresleri') }}
        <textarea v-model="input" rows="6" required spellcheck="false" autocapitalize="none" :disabled="saving"
          class="w-full rounded-md border border-input bg-surface px-3 py-2 text-base text-foreground focus-visible:outline-3 focus-visible:outline-ring" />
      </label>
      <p v-if="error" role="alert" class="text-base text-danger">{{ error }}</p>
      <div class="flex flex-wrap justify-end gap-2">
        <Button type="button" variant="subtle" :disabled="saving" @click="open = false">{{ t('İptal') }}</Button>
        <Button type="submit" :disabled="saving || !emails.length">{{ t('{n} adrese yetki ver', { n: emails.length }) }}</Button>
      </div>
    </form>
  </Dialog>
</template>

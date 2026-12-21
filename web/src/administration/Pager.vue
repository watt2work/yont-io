<script setup lang="ts">
import { Button } from '../ui'
import { t } from '../i18n'
defineProps<{ page: number; pages: number }>()
const emit = defineEmits<{ change: [n: number] }>()
</script>
<template>
  <div class="adm-pager">
    <Button :disabled="page <= 1" @click="emit('change', page - 1)">{{ t('Önceki') }}</Button><span>{{ page }} / {{ pages }}</span
    ><Button :disabled="page >= pages" @click="emit('change', page + 1)">{{ t('Sonraki') }}</Button>
  </div>
</template>

<script setup lang="ts">
import { t } from '../i18n'
import { Badge } from '../ui'

defineProps<{ online: boolean }>()
</script>

<template>
  <Badge :variant="online ? 'success' : 'default'">
    <span
      :class="['size-1.5 rounded-full', online ? 'bg-success shadow-[0_0_0_3px_color-mix(in_srgb,var(--success)_25%,transparent)]' : 'bg-dim']"
      aria-hidden="true"
    />
    {{ online ? t('Çevrimiçi') : t('Çevrimdışı') }}
  </Badge>
</template>

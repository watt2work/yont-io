<script setup lang="ts">
import type { RequestFailure } from '../api'
import { t } from '../i18n'
import StateNotice from './StateNotice.vue'

defineProps<{ title: string; failure: RequestFailure }>()
</script>

<template>
  <StateNotice variant="error">
    <div class="min-w-0 flex-auto">
      <p class="font-semibold">{{ title }}</p>
      <p>{{ t(failure.message) }}</p>
      <p v-if="failure.status || failure.requestId" class="mt-1 flex flex-wrap gap-x-3 text-sm text-muted-foreground">
        <span v-if="failure.status">HTTP {{ failure.status }}</span>
        <span v-if="failure.requestId" class="break-all select-all">{{ t('İstek kimliği {id}', {id:failure.requestId}) }}</span>
      </p>
    </div>
    <slot />
  </StateNotice>
</template>

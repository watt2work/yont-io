<script setup lang="ts">
import { Button } from '../ui'
import { BellRing, ExternalLink, MessageCircleQuestion, Pencil, Trash2 } from 'lucide-vue-next'
import { t } from '../i18n'
import type { Entry } from './model'
const props = defineProps<{ item: Entry; admin: boolean; work: boolean; edit: boolean }>()
defineEmits<{ action: [action: 'ask' | 'alarm' | 'edit' | 'delete'] }>()
</script>
<template>
  <div class="fb-actions">
    <RouterLink
      v-if="work"
      class="icon-button"
      :aria-label="t('Geliştirme sekmesini aç')"
      :title="t('Geliştirme sekmesini aç')"
      :to="{
        name: 'admin',
        params: { tab: 'development' },
        query: { site: props.item.site_id, feedback: props.item.id },
      }"
      ><ExternalLink :size="15"
    /></RouterLink>
    <Button variant="ghost" size="icon"
      v-else
      disabled
      :aria-label="t('Geliştirme sekmesini aç')"
      :title="t('Geliştirme sekmesini aç')"
    >
      <ExternalLink :size="15" />
    </Button>
    <Button variant="ghost" size="icon"
      :disabled="!admin"
      :aria-label="t('Talep sahibine sor')"
      :title="t('Talep sahibine sor')"
      @click="$emit('action', 'ask')"
    >
      <MessageCircleQuestion :size="16" />
    </Button>
    <Button variant="ghost" size="icon"
      :disabled="!admin"
      :aria-label="t('Alarma yönlendir')"
      :title="t('Alarma yönlendir')"
      @click="$emit('action', 'alarm')"
    >
      <BellRing :size="15" />
    </Button>
    <Button variant="ghost" size="icon"
      :disabled="!edit"
      :aria-label="t('Düzenle')"
      :title="t('Düzenle')"
      @click="$emit('action', 'edit')"
    >
      <Pencil :size="15" />
    </Button>
    <button type="button"
      class="icon-button fb-delete"
      :disabled="!edit"
      :aria-label="t('Sil')"
      :title="t('Sil')"
      @click="$emit('action', 'delete')"
    >
      <Trash2 :size="15" />
    </button>
  </div>
</template>

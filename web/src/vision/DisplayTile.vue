<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import {
  Folder,
  LayoutDashboard,
  LockKeyhole,
  MonitorPlay,
  Pencil,
  Share2,
  Star,
  Trash2,
  UserRound,
} from 'lucide-vue-next'
import { t } from '../i18n'
import { accountName, boardName } from '../navigation'
import { useLoad } from '../context'
import { bindingKey } from './readings'
import type { PreviewReader } from './thumbnails'
import ThumbnailWidget from './ThumbnailWidget.vue'
import type { Display } from './model'
const props = defineProps<{
  display: Display
  siteName: string
  start: boolean
  busy: boolean
  readPreview: PreviewReader
}>()
defineEmits<{ open: []; edit: []; share: []; remove: []; favourite: [] }>()
const tile = ref<HTMLElement>(),
  visible = ref(false)
let observer: IntersectionObserver | undefined
onMounted(() => {
  observer = new IntersectionObserver((entries) => {
    if (entries.some((e) => e.isIntersecting)) {
      visible.value = true
      observer?.disconnect()
    }
  })
  if (tile.value) observer.observe(tile.value)
})
onBeforeUnmount(() => observer?.disconnect())
const samples = useLoad(async () => {
  if (!visible.value) return {}
  const entries = await Promise.all(
    props.display.cards
      .filter((c) => c.kind !== 'note')
      .map(async (c) => [bindingKey(c), await props.readPreview(props.display.site_id, c)] as const),
  )
  return Object.fromEntries(entries)
})
const rows = computed(() => Math.max(6, ...props.display.cards.map((c) => c.y + c.h)))
</script>
<template>
  <article ref="tile" class="vd-tile" :aria-label="boardName(display.title)" :data-module-site="display.site_id">
    <button
      type="button"
      class="vd-open"
      :aria-label="t('Ekranı aç') + ' · ' + boardName(display.title)"
      @click="$emit('open')"
    >
      <span class="vd-thumb vd-dots" :data-palette="display.palette" aria-hidden="true">
        <span v-if="!display.cards.length" class="vd-thumb-empty"
          ><LayoutDashboard :size="35" :stroke-width="1.2"
        /></span>
        <span v-else class="vd-mini">
          <span
            v-for="card in display.cards"
            :key="card.id"
            class="vd-mini-widget"
            :data-color="card.color"
            :style="{
              left: (card.x / 12) * 100 + '%',
              top: (card.y / rows) * 100 + '%',
              width: (card.w / 12) * 100 + '%',
              height: (card.h / rows) * 100 + '%',
            }"
          >
            <ThumbnailWidget :card="card" :samples="samples.data.value?.[bindingKey(card)] || []" />
          </span>
        </span>
      </span>
      <span class="vd-tile-body">
        <span class="vd-location"
          ><Folder :size="13" />{{ [siteName, display.folder].filter(Boolean).join(' / ') }}</span
        >
        <strong>{{ boardName(display.title) }}</strong>
        <span class="vd-byline" :title="display.owner_name"
          ><UserRound :size="13" />{{ accountName(display.owner, display.owner_name || display.owner)
          }}<span v-if="display.owner_name && display.owner_name !== display.owner" class="vd-username"
            >@{{ display.owner }}</span
          ><span aria-hidden="true">·</span> <component :is="display.shared ? Share2 : LockKeyhole" :size="12" />{{
            t(display.shared ? 'Paylaşılan' : 'Kişisel')
          }}</span
        >
        <span v-if="display.labels.length" class="vd-tags"
          ><span v-for="tag in display.labels" :key="tag">{{ tag }}</span></span
        >
      </span>
    </button>
    <span v-if="start" class="vd-start-mark" :title="t('Başlangıç ekranı')"><MonitorPlay :size="15" /></span>
    <div class="vd-tile-actions">
      <button
        type="button"
        :aria-label="t('Düzenle')"
        :title="t('Düzenle')"
        :disabled="!display.editable || busy"
        @click="$emit('edit')"
      >
        <Pencil />
      </button>
      <button
        type="button"
        :aria-label="t('Paylaş')"
        :title="t('Paylaş')"
        :disabled="busy"
        @click="$emit('share')"
      >
        <Share2 />
      </button>
      <button
        type="button"
        :aria-label="t('Sil')"
        :title="t('Sil')"
        :disabled="!display.editable || busy"
        @click="$emit('remove')"
      >
        <Trash2 />
      </button>
      <button
        type="button"
        :aria-label="t('Favori')"
        :aria-pressed="display.favourite"
        :title="t('Favori')"
        :disabled="busy"
        @click="$emit('favourite')"
      >
        <Star :class="{ 'vd-gold': display.favourite }" :fill="display.favourite ? 'currentColor' : 'none'" />
      </button>
    </div>
  </article>
</template>

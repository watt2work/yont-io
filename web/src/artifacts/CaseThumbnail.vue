<script setup lang="ts">
import { computed } from 'vue'
import { language, type Language } from '../preferences'
import illustrations from './case-illustrations.json'

const props = defineProps<{ caseId: string; detail?: boolean }>()
const source = computed(() => '/case-images/' + encodeURIComponent(props.caseId) + '.webp')
const captions: Record<string, Record<Language, string>> = illustrations
const caption = computed(() => captions[props.caseId]?.[language.value])
</script>

<template>
  <figure v-if="detail" class="case-figure">
    <img :src="source" alt="" width="320" height="240" decoding="async" />
    <figcaption>
      <span>{{ language === 'tr' ? 'Temsili görsel' : 'Illustrative image' }}</span>
      {{ caption }}
    </figcaption>
  </figure>
  <img v-else class="case-thumbnail" :src="source" alt="" width="104" height="78"
    loading="lazy" decoding="async" draggable="false" />
</template>

<style scoped>
.case-thumbnail {
  display: block;
  flex: 0 0 auto;
  inline-size: clamp(82px, 8vw, 104px);
  block-size: auto;
  aspect-ratio: 4 / 3;
  object-fit: contain;
  object-position: center;
  border: 1px solid var(--line);
  border-radius: 6px;
  background: var(--surface-2);
}
.case-figure { inline-size: min(100%, 320px); margin: 0 0 14px; }
.case-figure img { display: block; inline-size: 100%; block-size: auto; border-radius: 6px; }
.case-figure figcaption { margin-block-start: 5px; font-size: var(--text-sm); }
.case-figure figcaption span { display: block; font-weight: 650; color: var(--muted); }
</style>

<script setup lang="ts">
import { t } from '../i18n'

defineProps<{ preview?: boolean }>()
</script>

<template>
  <section v-if="preview" id="atlas-preview" class="atlas-portal" :aria-label="t('Dijital ikiz')">
    <span class="scene-loading" role="status">{{ t('Sahne yükleniyor…') }}</span>
  </section>
  <div v-else id="atlas-workspace"/>
</template>

<style scoped>
#atlas-workspace { display:flex; flex:1; min-width:0; min-height:0; }
#atlas-workspace:empty,#atlas-preview:has(>.scene-loading:only-child) { background:var(--panel) url('./media/earth-overview.webp') center / cover no-repeat; }
.scene-loading { position:absolute; inset:0; display:grid; place-content:center; font-size:var(--text-base); color:#b7cbe1; }
.scene-loading:not(:only-child) { display:none; }
</style>

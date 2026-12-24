<script setup lang="ts">
import { language } from '../preferences'
</script>

<template>
  <aside class="catalog-notice" data-testid="catalog-notice">
    <strong>{{ language === 'tr' ? 'Önceki vaka kataloğu yayından çekildi' : 'Previous case catalog withdrawn' }}</strong>
    <span>{{ language === 'tr'
      ? '79 örnek vaka ve ilgili modeller, kaynakları ve paylaşım izinleri incelenmek üzere kaldırıldı.'
      : 'The 79 examples and related models have been removed for a review of their sources and redistribution rights.' }}</span>
  </aside>
</template>

<style scoped>
.catalog-notice { display:grid; gap:.3rem; padding:.9rem 1.15rem; margin-block:.6rem 1.25rem;
  border-inline-start:3px solid var(--accent); background:var(--panel); font-size:.9rem; line-height:1.5 }
.catalog-notice span { color:var(--dim) }
</style>

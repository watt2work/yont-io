<script setup lang="ts">
import { computed, ref } from 'vue'
import { language, t } from '../../i18n'
import type { Plant } from '../1-equipment'
import { CONCEPTS, type Text, type Viewer, VIEWERS } from './concepts'

// Layer 5 screen: the basic concepts, read through the eyes of one of four people.
const props = defineProps<{ plant: Plant }>()
const viewer = ref<Viewer>('owner')
const open = ref<string | null>(CONCEPTS[0].id)
const say = (text: Text) => text[language.value]
const items = computed(() => CONCEPTS.map((concept) => ({ ...concept, worked: concept.example ? say(concept.example(props.plant)) : '' })))
</script>

<template>
  <section class="layer knowledge">
    <header class="layer-head">
      <h2>{{ t('Temel kavramlar') }}</h2>
      <p>{{ t('SOC, SOH ve diğer temel kavramlar; örnekler seçili tesisin değerleriyle hesaplanır. Kimin gözünden okuyacağınızı seçin.') }}</p>
    </header>
    <fieldset class="viewers"><legend>{{ t('Bakış açısı') }}</legend>
      <button v-for="item in VIEWERS" :key="item.id" type="button" :aria-pressed="viewer === item.id" @click="viewer = item.id">{{ say(item.title) }}</button>
    </fieldset>
    <article v-for="concept in items" :key="concept.id" class="concept" :data-open="open === concept.id || undefined">
      <h3><button type="button" :aria-expanded="open === concept.id" @click="open = open === concept.id ? null : concept.id">{{ say(concept.title) }}</button></h3>
      <div v-if="open === concept.id" class="body">
        <p>{{ say(concept.short) }}</p>
        <code v-if="concept.formula">{{ concept.formula }}</code>
        <p v-if="concept.worked" class="worked"><strong>{{ t('Örnek') }}</strong> {{ concept.worked }}</p>
        <p class="view"><strong>{{ say(VIEWERS.find((item) => item.id === viewer)!.title) }}</strong> {{ say(concept.views[viewer]) }}</p>
      </div>
    </article>
  </section>
</template>

<style scoped>
.viewers { display:flex; flex-wrap:wrap; align-items:center; gap:2px; justify-self:start; margin:0; padding:2px; border:1px solid var(--line, #e2e6ea); border-radius:6px; background:var(--hover, #f2f4f6); }
.viewers legend { float:left; padding:0 8px 0 6px; color:var(--faint, #8b96a2); font-size:var(--text-xs, 11.5px); font-weight:600; }
.viewers button { height:28px; padding:0 12px; border:0; border-radius:4px; background:transparent; color:var(--dim, #5f6b78); font:600 var(--text-sm, 12.5px) var(--body-font, system-ui, sans-serif); cursor:pointer; }
.viewers button[aria-pressed=true] { background:var(--panel, #fff); color:var(--ink, #17202a); box-shadow:var(--shadow, 0 1px 2px rgba(0,0,0,.06)); }
.concept { border:1px solid var(--line, #e2e6ea); border-radius:var(--radius, 6px); background:var(--panel, #fff); box-shadow:var(--shadow, none); }
.concept h3 { margin:0; }
.concept h3 button { width:100%; padding:11px 14px; border:0; background:none; color:inherit; font:600 var(--text-md, 13.5px) var(--body-font, system-ui, sans-serif); text-align:left; cursor:pointer; }
.concept h3 button:hover { background:var(--hover, #f2f4f6); }
.concept[data-open] h3 button { border-bottom:1px solid var(--line, #e2e6ea); }
.body { display:grid; gap:9px; padding:12px 14px 14px; }
.body p { margin:0; line-height:1.55; font-size:var(--text-md, 13.5px); }
.body code { justify-self:start; padding:3px 8px; border-radius:4px; background:var(--hover, #f2f4f6); font-size:var(--text-sm, 12.5px); }
.body .worked, .body .view { padding:8px 11px; border:1px solid var(--tint-border, #b7c8df); border-radius:6px; background:var(--tint, #edf3fd); font-size:var(--text-sm, 12.5px); }
.body .view { border-color:var(--success, #16a34a); background:#f0faf3; }
</style>

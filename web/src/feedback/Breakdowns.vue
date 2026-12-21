<script setup lang="ts">
import { PieChart } from 'lucide-vue-next'
import { computed } from 'vue'
import { t } from '../i18n'
import { label, states, type Entry, type Site } from './model'
const props = defineProps<{ items: Entry[]; sites: Site[] }>()
const groups = [
  { field: 'module', title: 'Modüle göre' },
  { field: 'kind', title: 'Kategoriye göre' },
  { field: 'status', title: 'Duruma göre' },
] as const
const groupsData = computed(() =>
  groups.map(({ field, title }) => {
    const counts = new Map<string, number>()
    for (const r of props.items) counts.set(r[field], (counts.get(r[field]) || 0) + 1)
    let cumulative = 0
    const parts = [...counts]
      .sort(([a, ac], [b, bc]) => bc - ac || a.localeCompare(b))
      .map(([id, n], i) => {
        const start = cumulative
        cumulative += (100 * n) / props.items.length
        return {
          id,
          n,
          name: label(field, id, props.sites),
          color: 'var(--fb-c' + ((field === 'status' ? Math.max(0, states.indexOf(id)) : i) % 8) + ')',
          start,
          end: cumulative,
        }
      })
    return {
      field,
      title,
      parts,
      background: parts.length
        ? 'conic-gradient(' + parts.map((p) => p.color + ' ' + p.start + '% ' + p.end + '%').join(',') + ')'
        : 'var(--line)',
    }
  }),
)
</script>
<template>
  <div class="fb-breakdowns">
    <section v-for="g in groupsData" :key="g.field" class="panel fb-breakdown">
      <h2>{{ t(g.title) }}</h2>
      <div class="fb-pie-body">
        <div
          v-if="g.parts.length"
          class="fb-pie"
          :style="{ background: g.background }"
          role="img"
          :aria-label="t(g.title) + ' · ' + items.length"
        ></div>
        <ul v-if="g.parts.length" class="fb-legend">
          <li v-for="p in g.parts" :key="p.id" :title="p.name + ' · ' + Math.round(p.end - p.start) + '%'">
            <i :style="{ background: p.color }" /><span>{{ p.name }}</span
            ><b>{{ p.n }}</b>
          </li>
        </ul>
        <span v-else class="fb-quiet"><PieChart :size="18" aria-hidden="true" />{{ t('Henüz kayıt yok') }}</span>
      </div>
    </section>
  </div>
</template>

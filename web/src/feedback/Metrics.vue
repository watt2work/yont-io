<script setup lang="ts">
import { computed, ref } from 'vue'
import { language } from '../preferences'
import { feedbackStatus } from '../navigation'
import { moduleName, type Entry, type Site } from './model'
import { reviewQueue, type Lens } from './metrics'

const props=defineProps<{items:Entry[]; sites:Site[]}>()
defineEmits<{open:[row:Entry]}>()
const lens=ref<Lens>('all')
const tr=computed(()=>language.value==='tr')
const queues=computed(()=>reviewQueue(props.items,Date.now()))
const choices:Record<Lens,{tr:string;en:string}>={
  all:{tr:'Açık kayıtlar',en:'Open items'}, unassigned:{tr:'FDE atanmamış',en:'No FDE assigned'},
  quiet:{tr:'7 gündür güncellenmemiş',en:'No update for 7 days'},returned:{tr:'Geri alınan sürümler',en:'Rolled back'},
}
</script>

<template>
  <section class="review-queue">
    <div class="lenses">
      <h3>{{ tr ? 'İnceleme sırası' : 'Review queue' }}</h3>
      <button type="button" v-for="(name,id) in choices" :key="id" :aria-pressed="lens===id" @click="lens=id">
        {{ name[language] }} <b>{{ queues[id].length }}</b>
      </button>
      <small>{{ tr ? 'Yayımlanan ve kapatılan işler hariç. Bir kayıt birden fazla grupta yer alabilir.'
        : 'Released and closed items are excluded. Groups may overlap.' }}</small>
    </div>
    <div class="queue-items">
      <h3>{{ choices[lens][language] }}</h3>
      <p>{{ tr ? 'Son güncellemesi en eski olan kayıtlar önce gelir.' : 'Items with the oldest updates appear first.' }}</p>
      <p v-if="!queues[lens].length" role="status">{{ tr ? 'Bu grupta kayıt yok.' : 'No items in this group.' }}</p>
      <button v-for="{row,days} in queues[lens]" :key="row.site_id+'/'+row.id" type="button" @click="$emit('open',row)">
        <span><strong>{{ row.title }}</strong>
          <small>{{ moduleName(row.module,sites) }} · {{ feedbackStatus(row.status) }} · {{ row.fde || '—' }}</small>
        </span>
        <span>{{ days == null ? '—' : days === 0 ? (tr ? 'Bugün' : 'Today') : days + (tr ? ' gün' : ' d') }}</span>
      </button>
    </div>
  </section>
</template>

<style scoped>
.review-queue { display:grid; grid-template-columns:minmax(12rem,1fr) minmax(0,3fr); gap:1.5rem; align-items:start }
.lenses,.queue-items { display:grid; min-width:0; gap:.5rem }
h3,p { margin:0 0 .3rem } small,p { display:block; color:var(--dim); line-height:1.5; font-size:.86rem }
.review-queue button { display:flex; justify-content:space-between; align-items:center; text-align:start; white-space:normal; padding:.85rem; height:auto; gap:.75rem; background:var(--panel); border:1px solid var(--line) }
.lenses button[aria-pressed=true] { background:var(--tint); border-color:var(--accent) }
.queue-items button span:first-child { min-width:0; overflow-wrap:anywhere }
.queue-items button span:last-child { white-space:nowrap; font-variant-numeric:tabular-nums }
@media(max-width:740px) { .review-queue { grid-template-columns:minmax(0,1fr) } }
</style>

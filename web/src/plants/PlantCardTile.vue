<script setup lang="ts">
import { ref } from 'vue'
import { ArrowUpRight, Heart, Pencil, Star, Trash2, Users } from 'lucide-vue-next'
import { number, utc } from '../api'
import { technologyName } from '../fleetMap'
import { t } from '../i18n'
import { cardIcon, cardStyle, type PlantCard, type CardEntry } from './cards'

defineProps<{ entry: CardEntry; card: PlantCard; admin: boolean; busy: boolean }>()
const emit = defineEmits<{ open: []; edit: []; remove: []; react: [kind: 'like'|'favorite', selected: boolean] }>()
const confirming = ref(false)
</script>
<template>
  <article class="plant-tile" :data-plant-card="'studyId' in entry ? undefined : entry.site.id" :data-study-card="'studyId' in entry ? entry.studyId : undefined" :aria-label="entry.name" :style="cardStyle(card, entry.color)">
    <div class="tile-heading">
      <span class="plant-emblem"><component :is="cardIcon(card.icon, 'technology' in entry ? entry.technology : undefined)" :size="23" aria-hidden="true"/></span>
      <div class="tile-title">
        <h4><button v-if="'studyId' in entry" type="button" class="open-study" @click="emit('open')">{{ entry.name }} <ArrowUpRight :size="15"/></button><RouterLink v-else-if="entry.twin" :to="entry.twin" :title="t('Dijital ikizi aç')">{{ entry.name }} <ArrowUpRight :size="15"/></RouterLink>
          <template v-else>{{ entry.name }}</template></h4>
        <div class="plant-labels"><span>{{ 'studyId' in entry ? (entry.badge || t('Kategorisiz')) : technologyName(entry.technology) }}</span><span v-for="label in card.labels" :key="label">{{ label }}</span></div>
      </div>
      <div v-if="admin" class="tile-admin">
        <button type="button" :disabled="busy" :aria-label="t('Kartı düzenle')" :title="t('Kartı düzenle')" @click="emit('edit')"><Pencil :size="15"/></button>
        <button type="button" :disabled="busy" :aria-label="t('Kaldır')" :title="t('Kaldır')" @click="confirming = true"><Trash2 :size="15"/></button>
      </div>
    </div>
    <p v-if="'studyId' in entry" class="study-file">{{ entry.siteName }} · {{ entry.filename }}</p>
    <p v-if="card.description" class="plant-description">{{ card.description }}</p>
    <p v-if="card.contributors.length" class="plant-contributors">
      <Users :size="15" aria-hidden="true"/><span><b>{{ t('Katkıda bulunanlar') }}</b> · {{ card.contributors.map(person => person.display_name).join(', ') }}</span>
    </p>
    <dl class="plant-dates">
      <div><dt>{{ t('Oluşturulma') }}</dt><dd><time :datetime="card.created_at">{{ utc(card.created_at) }} UTC</time></dd></div>
      <div><dt>{{ t('Güncellenme') }}</dt><dd><time :datetime="card.updated_at">{{ utc(card.updated_at) }} UTC</time></dd></div>
    </dl>
    <div v-if="confirming && admin" class="remove-prompt">
      <p>{{ t('studyId' in entry ? 'Bu kart Artifacts listesinden kaldırılsın mı?' : 'Bu kart tesis listesinin altından kaldırılsın mı?') }}</p>
      <button type="button" :disabled="busy" @click="confirming = false">{{ t('Vazgeç') }}</button>
      <button type="button" :disabled="busy" @click="confirming = false; emit('remove')">{{ t('Kartı kaldır') }}</button>
    </div>
    <div v-else class="tile-reactions">
      <button type="button" :aria-pressed="card.liked" :aria-label="t('Beğen')" :disabled="busy" @click="emit('react', 'like', !card.liked)">
        <Heart :size="16"/>{{ t('Beğen') }} <span class="like-count">{{ number(card.like_count, 0) }}</span>
      </button>
      <button type="button" :aria-pressed="card.favorite" :disabled="busy" @click="emit('react', 'favorite', !card.favorite)">
        <Star :size="16"/>{{ t('Favori') }}
      </button>
    </div>
  </article>
</template>
<style scoped>
.plant-tile {display:flex;flex-direction:column;min-width:0;padding:16px 18px 9px;border:1px solid var(--line);border-radius:9px;background:var(--card-surface);color:var(--card-ink);overflow-wrap:anywhere}
.tile-heading,.tile-admin,.plant-labels,.plant-contributors,.tile-reactions {display:flex;align-items:center}
.tile-heading {align-items:flex-start;gap:11px}
.plant-emblem,.plant-labels span {color:var(--card-accent);background:color-mix(in srgb,var(--badge-surface) 90%,var(--card-accent));border:1px solid color-mix(in srgb,var(--card-accent) 33%,var(--badge-surface))}
.plant-emblem {width:41px;height:41px;display:grid;place-items:center;flex:none;border-radius:9px}
.tile-title {flex:1;min-width:0}
.tile-title h4 {margin:0;font:650 var(--text-lg)/1.25 var(--heading-font);letter-spacing:-.025em}
.tile-title a {color:inherit}.tile-title a:hover {text-decoration:underline}
.tile-title a svg {vertical-align:middle;opacity:.7}
.plant-labels {gap:4px;flex-wrap:wrap;margin-top:5px}
.plant-labels span {border-radius:4px;padding:1px 6px;font-size:var(--text-xs);font-weight:600}
.plant-tile button {color:inherit;background:transparent;border-color:transparent;min-height:32px;padding:4px 6px;font-size:var(--text-sm)}
.plant-tile button:hover:not(:disabled) {background:color-mix(in srgb,var(--card-ink) 10%,var(--card-surface))}
.tile-admin button {width:31px}
.plant-description {margin-top:12px;font-size:var(--text-base);white-space:pre-wrap}
.plant-contributors,.plant-dates {color:color-mix(in srgb,var(--card-ink) 79%,var(--card-surface));font-size:var(--text-sm)}
.plant-contributors {gap:7px;margin-top:10px}.plant-contributors svg {flex:none}.plant-contributors b {font-weight:600}
.plant-dates {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:auto 0 0;padding:14px 0 10px}
.plant-dates dd {margin:2px 0 0;font-variant-numeric:tabular-nums}
.plant-dates dt {font-weight:600}
.tile-reactions,.remove-prompt {border-top:1px solid color-mix(in srgb,var(--card-ink) 20%,var(--card-surface));padding-top:5px}
.tile-reactions {gap:10px}
.tile-reactions button[aria-pressed=true] svg {fill:currentColor}
.like-count {font-variant-numeric:tabular-nums}
.remove-prompt p {font-size:var(--text-base)}.remove-prompt button {text-decoration:underline}
@media(max-width:420px){.plant-tile{padding:12px 11px 7px}.tile-heading{gap:7px}.plant-emblem{width:34px;height:36px}.tile-admin button{width:29px}}
.plant-tile .open-study {display:inline;color:inherit;font:inherit;letter-spacing:inherit;padding:0;min-height:0;text-align:start;border:0}
.open-study:hover {text-decoration:underline}.open-study svg {vertical-align:middle}
.study-file {color:color-mix(in srgb,var(--card-ink) 75%,var(--card-surface));font-size:var(--text-sm);margin:12px 0 0}
</style>

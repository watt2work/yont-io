<script setup lang="ts">
import { ChevronDown, ChevronRight, Columns3, Layers, Radio, Search, Volume2 } from 'lucide-vue-next'
import { identity } from '../api'
import { assetName } from '../navigation'
import { categories, categoryLabel, columns, label, tr, type Category, type Column, type Site } from './model'
import type { useSound } from './sound'
import SoundMenu from './SoundMenu.vue'
import type { Tab } from './tabs'

defineProps<{
  tab: Tab
  preset: string
  live: boolean
  siteId: string
  equipment: string
  sites: Site[]
  units: { id: string; name: string }[]
  category: Category
  visible: Column[]
  player: ReturnType<typeof useSound>
}>()
const from = defineModel<string>('from', { required: true }),
  to = defineModel<string>('to', { required: true }),
  covers = defineModel<'started' | 'overlap'>('covers', { required: true }),
  searchInput = defineModel<string>('searchInput', { required: true }),
  group = defineModel<Column | ''>('group', { required: true }),
  menu = defineModel<'' | 'columns' | 'sound'>('menu', { required: true })
const emit = defineEmits<{
  manualTime: []
  choosePreset: [value: string]
  toggleLive: []
  search: []
  choosePlant: [id: string]
  chooseUnit: [id: string]
  setCategory: [id: Category]
  toggleColumn: [id: Column]
  log: [action: string, detail?: string]
}>()
</script>
<template>
    <div class="ev-controls">
      <div class="ev-filter-row">
        <template v-if="tab !== 'reports'"
          ><label
            >{{ tr('From', 'Başlangıç') }} <small>UTC</small
            ><input v-model="from" type="datetime-local" @change="emit('manualTime')"
          /></label>
          <label
            >{{ tr('To', 'Bitiş') }} <small>UTC</small
            ><input v-model="to" type="datetime-local" @change="emit('manualTime')"
          /></label>
          <label
            >{{ tr('Time preset', 'Hazır dönem')
            }}<select :value="preset" @change="emit('choosePreset', ($event.target as HTMLSelectElement).value)">
              <option value="today">{{ tr('Today', 'Bugün') }}</option>
              <option value="yesterday">{{ tr('Yesterday', 'Dün') }}</option>
              <option value="7d">{{ tr('Last 7 days', 'Son 7 gün') }}</option>
              <option value="30d">{{ tr('Last 30 days', 'Son 30 gün') }}</option>
              <option value="custom">{{ tr('Custom range', 'Özel aralık') }}</option>
            </select></label
          ></template
        >
        <fieldset class="event-window" v-if="tab !== 'log'">
          <legend>{{ tr('Match by','Zaman ölçütü') }}</legend>
          <label><input type="radio" value="overlap" v-model="covers" @change="emit('log','filters','overlap')" />
            {{ tr('Active interval','Etkinlik süresi') }}</label>
          <label><input type="radio" value="started" v-model="covers" @change="emit('log','filters','started')" />
            {{ tr('Opening time','Açılış anı') }}</label>
          <small>{{ covers === 'overlap' ? tr('Includes earlier openings still active.','Önceden açılıp sürenler de listelenir.')
            : tr('Only new openings in this period.','Yalnız bu dönemde açılanlar listelenir.') }}</small>
        </fieldset>
        <button type="button" v-if="tab === 'events'" class="ev-live" :aria-pressed="live" @click="emit('toggleLive')">
          <Radio :size="16" />{{ tr('Live', 'Canlı') }}<i />
        </button>
      </div>
      <div class="ev-filter-row ev-tools">
        <form v-if="tab !== 'log'" class="ev-search" @submit.prevent="emit('search')">
          <Search :size="15" /><input
            v-model="searchInput"
            type="search"
            :aria-label="tr('Find in event records', 'Olay kayıtlarında bul')"
            :placeholder="tr('Find in event records', 'Olay kayıtlarında bul')"
            @search="emit('search')"
          /><button type="submit" :aria-label="tr('Search', 'Ara')"><ChevronRight :size="16" /></button>
        </form>
        <label class="ev-inline"
          >{{ tr('Plant', 'Tesis')
          }}<select
            :value="siteId || (!identity?.site_catalog ? sites[0]?.id : '')"
            @change="emit('choosePlant', ($event.target as HTMLSelectElement).value)"
          >
            <option v-if="identity?.site_catalog" value="">{{ tr('All plants', 'Tüm tesisler') }}</option>
            <option v-for="s in sites" :key="s.id" :value="s.id">{{ s.name }}</option>
          </select></label
        >
        <label v-if="(siteId || !identity?.site_catalog) && units.length" class="ev-inline"
          >{{ tr('Unit', 'Ünite')
          }}<select :value="equipment" @change="emit('chooseUnit', ($event.target as HTMLSelectElement).value)">
            <option value="">{{ tr('All units', 'Tüm üniteler') }}</option>
            <option v-for="u in units" :key="u.id" :value="u.id">{{ assetName(u) || u.id }}</option>
          </select></label
        >
        <label v-if="tab !== 'events' && tab !== 'log'" class="ev-inline">
          {{ tr('Category', 'Kategori') }}
          <select
            :value="category"
            @change="emit('setCategory', ($event.target as HTMLSelectElement).value as Category)"
          >
            <option v-for="(_, id) in categories" :key="id" :value="id">{{ categoryLabel(id) }}</option>
          </select>
        </label>
        <template v-if="tab === 'events'"
          ><div class="ev-menu">
            <button type="button" :aria-expanded="menu === 'columns'" @click="menu = menu === 'columns' ? '' : 'columns'">
              <Columns3 :size="15" />{{ tr('Columns', 'Kolonlar') }}<ChevronDown :size="12" />
            </button>
            <div v-if="menu === 'columns'" class="ev-pop ev-columns">
              <h3>{{ tr('Visible columns', 'Görünür kolonlar') }}</h3>
              <label v-for="id in columns" :key="id" class="ev-check"
                ><input
                  type="checkbox"
                  :checked="visible.includes(id)"
                  :disabled="id === 'event'"
                  @change="emit('toggleColumn', id)"
                />{{ label(id) }}</label
              >
            </div>
          </div>
          <label class="ev-inline"
            ><Layers :size="15" />{{ tr('Group by', 'Grupla')
            }}<select v-model="group" @change="emit('log', 'group', group)">
              <option value="">{{ tr('None', 'Yok') }}</option>
              <option v-for="id in columns" :key="id" :value="id">{{ label(id) }}</option>
            </select></label
          >
          <div class="ev-menu">
            <button type="button" :aria-expanded="menu === 'sound'" @click="menu = menu === 'sound' ? '' : 'sound'">
              <Volume2 :size="15" />{{ tr('Alert sound', 'Alarm sesi') }}<ChevronDown :size="12" /></button
            ><SoundMenu v-if="menu === 'sound'" :player="player" @changed="emit('log', 'sound', $event)" />
          </div>
        </template>
        <label v-else-if="tab !== 'log'" class="ev-inline"
          >{{ tr('Category', 'Kategori')
          }}<select
            :value="category"
            @change="emit('setCategory', ($event.target as HTMLSelectElement).value as Category)"
          >
            <option v-for="(_, k) in categories" :key="k" :value="k">{{ categoryLabel(k) }}</option>
          </select></label
        >
      </div>
    </div>
</template>

<style scoped>
.ev-filter-row .event-window { border:0; padding:0; margin:0; min-width:0; display:flex; flex-wrap:wrap; gap:.35rem .8rem; align-items:center }
.event-window legend { color:var(--dim); font-size:.76rem }
.ev-filter-row .event-window label { display:flex; flex-direction:row; align-items:center; gap:.3rem; cursor:pointer }
.event-window input { min-height:0; width:1rem; height:1rem; accent-color:var(--accent) }
.event-window small { flex-basis:100%; font-size:.77rem }
</style>

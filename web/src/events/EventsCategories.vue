<script setup lang="ts">
import {
  CheckCheck, ChevronDown, CircleCheck, CircleDot, Eye, List, PanelLeftClose, PanelLeftOpen, ShieldAlert,
  SlidersHorizontal, Star, TriangleAlert,
} from 'lucide-vue-next'
import { categories, categoryLabel, tr, type Category } from './model'

defineProps<{ sidebar: boolean; catOpen: boolean; category: Category; counts: Record<Category, number> }>()
const emit = defineEmits<{ toggleSection: []; toggleSidebar: []; select: [id: Category] }>()
const catIcons = {
  all: List,
  open: CircleDot,
  closed: CircleCheck,
  critical: TriangleAlert,
  attention: ShieldAlert,
  acknowledged: CheckCheck,
  favorites: Star,
  watched: Eye,
}
</script>
<template>
        <aside class="ev-categories">
          <div>
            <button type="button" v-if="sidebar" :aria-expanded="catOpen" @click="emit('toggleSection')">
              <SlidersHorizontal :size="15" /><strong>{{ tr('Categories', 'Kategoriler') }}</strong
              ><ChevronDown :size="13" :class="{ folded: !catOpen }" />
            </button>
            <button type="button"
              class="ev-icon"
              :title="
                sidebar
                  ? tr('Hide categories', 'Kategorileri gizle')
                  : tr('Show categories', 'Kategorileri göster')
              "
              :aria-label="
                sidebar
                  ? tr('Hide categories', 'Kategorileri gizle')
                  : tr('Show categories', 'Kategorileri göster')
              "
              @click="emit('toggleSidebar')"
            >
              <component :is="sidebar ? PanelLeftClose : PanelLeftOpen" :size="16" />
            </button>
          </div>
          <nav v-if="sidebar && catOpen" :aria-label="tr('Categories', 'Kategoriler')">
            <button type="button"
              v-for="(_, c) in categories"
              :key="c"
              :aria-pressed="category === c"
              @click="emit('select', c)"
            >
              <component :is="catIcons[c]" :size="14" />{{ categoryLabel(c) }} <span>{{ counts[c] }}</span>
            </button>
          </nav>
        </aside>
</template>

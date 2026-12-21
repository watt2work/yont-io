<script setup lang="ts">
import { watch } from 'vue'
import { request } from '../api'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft } from 'lucide-vue-next'
import Events from '../components/Events.vue'
import Console from '../events/Console.vue'
import { tr, type Site } from '../events/model'
defineProps<{ sites: Site[]; incomplete?: boolean }>()
const route = useRoute(),
  router = useRouter()
watch(
  () => [route.query.alarm, route.query.site],
  ([id, site]) => {
    if (typeof id === 'string' && typeof site === 'string')
      void request(
        '/events/console/activity',
        'POST',
        { action: 'details', alarm_id: id },
        undefined,
        site,
      ).catch(() => {})
  },
  { immediate: true },
)
</script>
<template>
  <template v-if="route.query.alarm && route.query.site && route.query.equipment">
    <button type="button"
      class="subtle"
      @click="
        router.push({ name: 'events', query: { site: route.query.site, equipment: route.query.equipment } })
      "
    >
      <ArrowLeft :size="15" /> {{ tr('Back to Events', 'Events listesine dön') }}
    </button>
    <Events />
  </template>
  <Console v-else :sites="sites" :incomplete="incomplete" />
</template>

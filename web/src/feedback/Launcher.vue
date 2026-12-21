<script setup lang="ts">
import { MessageCirclePlus } from 'lucide-vue-next'
import { useRoute, useRouter } from 'vue-router'
import { t } from '../i18n'
const props = defineProps<{ module?: string }>()
const route = useRoute(),
  router = useRouter()
function open() {
  const source = props.module || (route.name === 'extension' ? route.params.id : route.name)
  void router.push({
    name: 'feedback',
    query: {
      site: route.query.site,
      equipment: route.query.equipment,
      compose: '1',
      from: String(source || 'dashboard'),
    },
  })
}
</script>
<template>
  <button
    type="button"
    class="icon-button fb-launcher"
    :aria-label="t('Geri bildirim yaz')"
    :title="t('Geri bildirim yaz')"
    @click="open"
  >
    <MessageCirclePlus :size="20" />
  </button>
</template>
<style scoped>
.fb-launcher {
  color: var(--accent);
  flex: 0 0 auto;
  min-width: 30px;
  min-height: 32px;
  padding: 5px;
}
</style>

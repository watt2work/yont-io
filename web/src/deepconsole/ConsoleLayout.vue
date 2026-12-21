<script setup lang="ts">
// Deep Console content: its own section navigation inside the shared content container (the app shell
// provides the sidebar, top bar and container), then the page.
import { History, ShieldCheck, Users } from 'lucide-vue-next'
import { useRoute } from 'vue-router'
import { t } from '../i18n'

const items = [
  { to: '/deep-console/users', label: 'Kullanıcılar', icon: Users },
  { to: '/deep-console/login-events', label: 'Giriş olayları', icon: History },
]
const route = useRoute()
const current = (to: string) => route.path === to || route.path.startsWith(to + '/')
</script>

<template>
  <div class="grid content-start gap-6">
    <nav :aria-label="t('Deep Console gezinmesi')" class="-mb-2 flex items-center gap-1 overflow-x-auto border-b border-line">
      <span class="mr-3 inline-flex shrink-0 items-center gap-2 text-base font-semibold text-muted-foreground">
        <ShieldCheck :size="16" aria-hidden="true" />Deep Console
      </span>
      <RouterLink
        v-for="item in items"
        :key="item.to"
        :to="item.to"
        class="-mb-px flex h-10 shrink-0 items-center gap-2 border-b-2 border-transparent px-3 text-base font-semibold whitespace-nowrap text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-3 focus-visible:outline-ring"
        :class="{ '!border-primary !text-foreground': current(item.to) }"
        :aria-current="current(item.to) ? 'page' : undefined"
      >
        <component :is="item.icon" :size="16" aria-hidden="true" />{{ t(item.label) }}
      </RouterLink>
    </nav>
    <RouterView />
  </div>
</template>

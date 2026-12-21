<script setup lang="ts">
// Compound tabs: <Tabs v-model="id" :items="[{ value, label }]"><template #id>panel</template></Tabs>
import { TabsContent, TabsList, TabsRoot, TabsTrigger } from 'reka-ui'

defineProps<{ items: { value: string; label: string; disabled?: boolean }[] }>()
const model = defineModel<string>({ required: true })
</script>

<template>
  <TabsRoot v-model="model" class="grid gap-3">
    <TabsList class="flex flex-wrap gap-1 border-b border-line">
      <TabsTrigger
        v-for="item in items"
        :key="item.value"
        :value="item.value"
        :disabled="item.disabled"
        class="-mb-px min-h-[var(--control-lg)] cursor-pointer rounded-none border-0 border-b-2 border-transparent bg-transparent px-3 py-2 text-base font-semibold text-muted-foreground hover:text-foreground focus-visible:outline-3 focus-visible:outline-offset-[-3px] focus-visible:outline-ring disabled:opacity-50 data-[state=active]:border-primary data-[state=active]:text-foreground"
      >
        {{ item.label }}
      </TabsTrigger>
    </TabsList>
    <TabsContent v-for="item in items" :key="item.value" :value="item.value" class="focus-visible:outline-3 focus-visible:outline-ring">
      <slot :name="item.value" />
    </TabsContent>
  </TabsRoot>
</template>

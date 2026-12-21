<script setup lang="ts">
/**
 * The viewpoint list of every plant's exterior (HES exterior, RES site view): a plain list at the top left of the
 * 3D view, its options optionally in groups (a wind farm's turbines).
 */
defineProps<{ value: string; label: string; options: { id: string; name: string }[]; groups?: { label: string; options: { id: string; name: string }[] }[] }>()
const emit = defineEmits<{ choose: [id: string] }>()
</script>
<template>
  <div class="twin-shot">
    <select :value="value" :aria-label="label" @change="emit('choose', ($event.target as HTMLSelectElement).value)">
      <option v-for="item in options" :key="item.id" :value="item.id">{{ item.name }}</option>
      <optgroup v-for="group in groups ?? []" :key="group.label" :label="group.label">
        <option v-for="item in group.options" :key="item.id" :value="item.id">{{ item.name }}</option>
      </optgroup>
    </select>
  </div>
</template>

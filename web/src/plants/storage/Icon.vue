<script lang="ts">
// Thin line icons on a 24 grid, drawn here so the project carries no icon library. Shared by every layer and the app.
const PATHS = {
  temperature: ['M9 14V5a3 3 0 0 1 6 0v9a5 5 0 1 1-6 0Z', 'M12 10v8', 'M18 5h3m-3 4h2'],
  sliders: ['M3 7h4m4 0h10M3 17h10m4 0h4', 'M11 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0Zm6 10a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z'],
  check: ['M12 2a10 10 0 1 1 0 20 10 10 0 0 1 0-20Z', 'm7.5 12 3 3 6-6'],
  down: ['m6 9 6 6 6-6'],
  equipment: ['M5 7h12a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2z', 'M21 11v2', 'M7 10v4', 'M11 10v4'],
  grid: ['M12 2 7 22', 'M12 2l5 20', 'M8.6 16h6.8', 'M9.9 9.5h4.2', 'M5 6h14'],
  calc: ['M18 5H6l6 7-6 7h12'],
  scene: ['M12 2 3 7v10l9 5 9-5V7z', 'M3 7l9 5 9-5', 'M12 12v10'],
  section: ['M4 7l8-5 8 5v10l-8 5-8-5z', 'M4 7l8 5 8-5', 'M12 12v10', 'M15 13l3-2', 'M15 17l3-2'],
  cable: ['M3 8h6a4 4 0 0 1 0 8H5', 'M21 16h-6a4 4 0 0 1 0-8h4', 'M3 5v6', 'M21 13v6'],
  transformer: ['M3 5h18v14H3z', 'M7 8v8', 'M17 8v8', 'M10 8h4', 'M10 12h4', 'M10 16h4'],
  fan: ['M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18', 'M12 12c-2-4 0-6 2-4l-2 4c4-1 6 1 4 3l-4-3c-1 4-4 5-5 2z'],
  shield: ['M12 3l8 3v5c0 4-3 7-8 10-5-3-8-6-8-10V6z', 'M12 8v7', 'M8.5 11.5h7'],
  network: ['M9 3h6v5H9z', 'M3 16h6v5H3z', 'M15 16h6v5h-6z', 'M12 8v4', 'M6 16v-4h12v4'],
  knowledge: ['M4 5a2 2 0 0 1 2-2h13v15H6a2 2 0 0 0-2 2z', 'M4 20a2 2 0 0 0 2 1h13'],
  flow: ['M13 2 4 14h7l-1 8 9-12h-7z'],
  xray: ['M12 2 3 7v10l9 5 9-5V7z', 'M12 8l-4 2v4l4 2 4-2v-4z', 'M3 7l5 3', 'M21 7l-5 3', 'M12 22v-6'],
  build: ['M3 21h18', 'M5 21V11h6v10', 'M13 21V7h6v14', 'M8 11V3l9 4'],
  tour: ['M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0', 'M10 8l6 4-6 4z'],
  home: ['M3 11l9-8 9 8', 'M5 10v10h14V10'],
  locate: ['M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0', 'M12 2v4', 'M12 18v4', 'M2 12h4', 'M18 12h4'],
  enter: ['M10 17l5-5-5-5', 'M15 12H3', 'M14 4h5a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-5'],
  close: ['M6 6l12 12', 'M18 6 6 18'],
  panel: ['M4 5h16a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1z', 'M15 5v14'],
  reset: ['M3 12a9 9 0 1 0 3-6.7L3 8', 'M3 3v5h5'],
  back: ['M15 6l-6 6 6 6'],
  alert: ['M12 3 2 20h20z', 'M12 10v4', 'M12 17.5v.01'],
  play: ['M7 5v14l11-7z'],
  pause: ['M8 5v14', 'M16 5v14'],
  restart: ['M4 4v6h6', 'M4.5 15a8 8 0 1 0 1.9-8.3L4 10'],
  records: ['M9 3h6v3H9z', 'M8 4.5H5v16.5h14V4.5h-3', 'M8 11h8', 'M8 15h5'],
  info: ['M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0', 'M12 11v5', 'M12 8v.01'],
} as const
export type IconName = keyof typeof PATHS
</script>

<script setup lang="ts">
withDefaults(defineProps<{ name: IconName; size?: number }>(), { size: 16 })
</script>

<template>
  <svg :width="size" :height="size" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"
    stroke-linejoin="round" aria-hidden="true" focusable="false">
    <path v-for="d in PATHS[name]" :key="d" :d="d"/>
  </svg>
</template>

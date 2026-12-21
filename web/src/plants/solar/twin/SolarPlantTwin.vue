<script setup lang="ts">
// The solar plant's layered digital twin: equipment, site, calculations and a 3D scene of a representative plant. It
// runs in the browser and sends no commands to the plant.
import App from './app/App.vue'
import './app/app.css'
import type { GesFeed } from './feed'

// The host names the site, gives the plant's AC rating and feeds it the time and the plant's readings.
defineProps<{ siteName?: string; acMw?: number; feed?: GesFeed }>()
</script>

<template>
  <div class="ges-twin"><App :site-name="siteName" :ac-mw="acMw" :feed="feed"/></div>
</template>

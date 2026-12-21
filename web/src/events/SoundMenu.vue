<script setup lang="ts">
import { Volume2, Play, RotateCcw } from 'lucide-vue-next'
import { tr } from './model'
import { voices, type Player } from './sound'
const props = defineProps<{ player: Player }>()
const emit = defineEmits<{ changed: [string] }>()
const settings = props.player.config
const sliders = [
  { key: 'volume', en: 'Volume', tr: 'Ses düzeyi', unit: '%', min: 0, max: 100, step: 1 },
  { key: 'bursts', en: 'Bursts', tr: 'Tekrar', unit: '', min: 1, max: 5, step: 1 },
  { key: 'pitch', en: 'Pitch', tr: 'Perde', unit: ' Hz', min: 120, max: 1800, step: 10 },
  { key: 'spacing', en: 'Spacing', tr: 'Tekrar aralığı', unit: ' ms', min: 100, max: 2000, step: 20 },
] as const
function save() {
  props.player.save()
  emit('changed', JSON.stringify(settings.value))
}
function setMinutes(e: Event) {
  const value = (e.target as HTMLInputElement).valueAsNumber
  settings.value.minutes = Math.max(1, Math.min(10080, Math.round(value) || 60))
  save()
}
function testSound() {
  void props.player.test()
  emit('changed', 'test')
}
function resetSound() {
  props.player.reset()
  save()
}
</script>
<template>
  <div class="ev-pop ev-sound">
    <h3><Volume2 :size="16" />{{ tr('Alert sound', 'Alarm sesi') }}</h3>
    <label
      >{{ tr('Sound', 'Ses')
      }}<select v-model="settings.voice" @change="save">
        <option v-for="v in voices" :key="v">{{ v }}</option>
      </select></label
    >
    <label v-for="s in sliders" :key="s.key" class="ev-slider"
      ><span
        >{{ tr(s.en, s.tr) }} <output>{{ settings[s.key] }}{{ s.unit }}</output></span
      ><input
        v-model.number="settings[s.key]"
        type="range"
        :min="s.min"
        :max="s.max"
        :step="s.step"
        @change="save"
    /></label>
    <label class="ev-check"
      ><input v-model="settings.critical" type="checkbox" @change="save" />{{
        tr('Sound for critical alarms', 'Kritik alarmlarda ses')
      }}</label
    >
    <label class="ev-check"
      ><input v-model="settings.absence" type="checkbox" @change="save" />{{
        tr('Sound when an alarm returns after a long absence', 'Aynı alarm uzun aradan sonra döndüğünde ses')
      }}</label
    >
    <label
      >{{ tr('Counts as a long absence after (minutes)', 'Uzun ara eşiği (dakika)')
      }}<input type="number" min="1" max="10080" :value="settings.minutes" @change="setMinutes"
    /></label>
    <div class="ev-actions">
      <button type="button" @click="testSound"><Play :size="14" />{{ tr('Test', 'Dene') }}</button
      ><button type="button" @click="resetSound">
        <RotateCcw :size="14" />{{ tr('Reset to default', 'Varsayılana dön') }}
      </button>
    </div>
    <small v-if="!player.ready.value">{{
      tr('Use Test to enable browser audio.', 'Tarayıcı sesini etkinleştirmek için Dene’ye basın.')
    }}</small>
  </div>
</template>

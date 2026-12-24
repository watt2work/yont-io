<script setup lang="ts">
import { Play, RotateCcw } from 'lucide-vue-next'
import { tr } from './model'
import { cues, type Player } from './sound'
const props=defineProps<{player:Player}>()
const emit=defineEmits<{changed:[string]}>()
const settings=props.player.config
function save() {props.player.save();emit('changed',JSON.stringify(settings.value))}
function minutes(event:Event) {
  const value=(event.target as HTMLInputElement).valueAsNumber
  settings.value.minutes=Math.max(1,Math.min(10080,Math.round(value)||60))
  save()
}
</script>

<template>
  <div class="ev-pop ev-sound">
    <label class="ev-check"><input type="checkbox" v-model="settings.enabled" @change="save" />
      {{ tr('Play alerts on this device','Bu cihazda uyarıları çal') }}
    </label>
    <div class="cue-options" role="group" :aria-label="tr('Recording','Ses kaydı')">
      <button type="button" v-for="item in cues" :key="item.id" :aria-pressed="settings.cue === item.id"
        @click="settings.cue=item.id;save()">{{ tr(item.en,item.tr) }}</button>
    </div>
    <label class="ev-slider"><span>{{ tr('Playback level','Çalma düzeyi') }} <output>{{ settings.level }}%</output></span>
      <input type="range" min="0" max="100" v-model.number="settings.level" @change="save" />
    </label>
    <label class="ev-check"><input type="checkbox" v-model="settings.critical" @change="save" />
      {{ tr('Sound for critical alarms','Kritik alarmlarda ses') }}</label>
    <label class="ev-check"><input type="checkbox" v-model="settings.absence" @change="save" />
      {{ tr('Repeat after a quiet period','Sessiz aradan sonra tekrarla') }}</label>
    <label v-if="settings.absence">{{ tr('Quiet period (min)','Sessiz süre (dk)') }}
      <input type="number" min="1" max="10080" :value="settings.minutes" @change="minutes" /></label>
    <small v-if="player.blocked.value" role="alert">{{ tr('Playback failed. Try previewing again.','Ses çalınamadı. Önizlemeyi yeniden deneyin.') }}</small>
    <div class="ev-actions">
      <button type="button" @click="player.test()"><Play :size="14" />{{ tr('Preview','Dinle') }}</button>
      <button type="button" @click="player.reset();emit('changed','reset')"><RotateCcw :size="14" />{{ tr('Reset to default','Varsayılana dön') }}</button>
    </div>
  </div>
</template>

<style scoped>
.cue-options { display:grid; gap:.45rem; grid-template-columns:1fr 1fr; margin-block:.6rem }
.cue-options button[aria-pressed=true] { border-color:var(--accent); background:color-mix(in srgb,var(--accent) 13%,transparent); font-weight:650 }
</style>

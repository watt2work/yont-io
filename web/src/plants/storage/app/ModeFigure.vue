<script setup lang="ts">
import type { Solution } from './presentation'
defineProps<{ mode: Solution }>()
</script>

<template>
  <svg viewBox="0 0 600 310" aria-hidden="true">
    <title>BESS</title>
    <defs>
      <linearGradient id="steel" x2="0" y2="1"><stop stop-color="#b9e7fc"/><stop offset="1" stop-color="#5188b7"/></linearGradient>
      <pattern id="floor" width="60" height="30" patternUnits="userSpaceOnUse"><path d="M0 15 30 0 60 15 30 30Z" fill="none" stroke="#407493" stroke-opacity=".4"/></pattern>
      <g id="tower" stroke="#a1d6f6" stroke-width="4" fill="none" stroke-linejoin="round">
        <path d="M-34 0 0-170 34 0M-30-20 20-70H-20L30-20ZM-48-110H48L0-135ZM-36-142H36L0-170Z"/>
        <path stroke="#5ff7cc" d="M-46-110v14m92-14v14m-80-46v14m68-14v14"/>
      </g>
    </defs>
    <path fill="url(#floor)" d="M0 200 300 50 600 200 300 310Z"/>
    <path class="wire" d="M125 221 244 280 504 150M244 280 410 198"/>
    <g v-if="mode === 'datacenter'">
      <g v-for="n in 4" :key="n" :transform="'translate(' + (104+n*76) + ' ' + (94-n*13) + ')'">
        <path fill="#407698" d="M0 0 34-18 100-6 66 14Z"/><path fill="#163652" d="M66 14 100-6V151L66 171Z"/>
        <g transform="skewY(12)">
          <rect width="66" height="157" rx="4" fill="#82bdda"/>
          <g v-for="i in 8" :key="i" :transform="'translate(4 ' + (i*18-12) + ')'">
            <rect width="58" height="15" rx="2" fill="#102942"/><path stroke="#51748c" d="M5 6h32M5 10h32"/>
            <circle class="led" :style="{animationDelay: (i+n)*.17+'s'}" cx="49" cy="7" r="2.5" fill="#53fdd1"/>
          </g>
        </g>
      </g>
    </g>
    <g v-else-if="mode === 'ci'">
      <path fill="#447fa6" d="M377 178V32h25v146m22 0V58h25v120"/><path stroke="#ff935c" stroke-width="10" d="M377 44h25m22 26h25"/>
      <path fill="url(#steel)" d="M170 222V113l90 41v-41l90 41v-41l90 41v68Z"/>
      <path fill="#365e87" d="M440 154l71-34v69l-71 33Z"/>
      <path v-for="i in 7" :key="i" stroke="#164360" stroke-width="24" :d="'M'+(157+i*37)+' 169v36'"/>
    </g>
    <g v-else-if="mode === 'microgrid'">
      <circle cx="425" cy="65" r="36" fill="#ffbb65"/>
      <path stroke="#d6f2ff" stroke-width="7" d="M257 85v136"/>
      <g class="rotor" fill="#b8ecff"><path v-for="i in 3" :key="i" :transform="'rotate('+i*120+' 257 85)'" d="M257 85 245 54 257 5 262 78Z"/></g>
      <g transform="translate(325 140) skewX(-25)"><rect width="177" height="91" fill="#2263aa" stroke="#95eaff" stroke-width="4"/>
        <path v-for="i in 5" :key="i" :d="'M'+i*29+' 0v91'" stroke="#93dcff"/><path d="M0 30h177M0 60h177" stroke="#93dcff"/></g>
    </g>
    <g v-else-if="mode === 'renewable'">
      <circle cx="470" cy="52" r="30" fill="#ffbb65"/>
      <path stroke="#d6f2ff" stroke-width="7" d="M257 85v136"/>
      <g class="rotor" fill="#b8ecff"><path v-for="i in 3" :key="i" :transform="'rotate('+i*120+' 257 85)'" d="M257 85 245 54 257 5 262 78Z"/></g>
      <g v-for="row in 3" :key="row" :transform="'translate(' + (300 + row * 34) + ' ' + (110 + row * 30) + ') skewX(-25)'">
        <rect width="190" height="26" fill="#2263aa" stroke="#95eaff" stroke-width="3"/>
        <path v-for="i in 6" :key="i" :d="'M'+i*27+' 0v26'" stroke="#93dcff"/>
      </g>
      <path class="wire" d="M300 236 410 198"/>
    </g>
    <g v-else-if="mode === 'ev'">
      <path fill="#365e87" d="M250 96 470 40l60 28-220 58Z"/>
      <path stroke="#9cc6e0" stroke-width="6" d="M262 104v92m200-150v100"/>
      <g v-for="n in 3" :key="n" :transform="'translate(' + (250 + n * 62) + ' ' + (196 - n * 18) + ')'">
        <rect width="22" height="52" rx="4" fill="#d4efff"/><rect x="5" y="8" width="12" height="10" rx="2" fill="#0b243e"/>
        <circle class="led" :style="{animationDelay: n*.3+'s'}" cx="11" cy="30" r="3" fill="#53fdd1"/>
        <path fill="#2b7fb0" :transform="'translate(30 22)'" d="M0 22 8 6h34l10 16v12H0Z"/><circle cx="40" cy="58" r="6" fill="#0b243e"/><circle cx="70" cy="58" r="6" fill="#0b243e"/>
      </g>
    </g>
    <g v-else>
      <path d="M151 82Q261 154 361 56Q470 120 539 66M151 114Q261 186 361 88Q470 152 539 98" stroke="#70a6c4" fill="none" stroke-width="2"/>
      <use href="#tower" x="361" y="198"/><use href="#tower" x="151" y="224"/>
      <use v-if="mode === 'utility'" href="#tower" x="539" y="208"/>
      <g v-else transform="translate(385 176)"><path fill="url(#steel)" d="M0 0 54-45 108 0V68H0Z"/><path d="M-8 5 54-52 116 5" stroke="#ff9258" stroke-width="11" fill="none"/><path stroke="#12395a" stroke-width="23" d="M35 24v44m41-44v20"/></g>
    </g>
    <g transform="translate(42 174)">
      <path fill="#d4efff" d="M0 0 44-21 148 5 104 28Z"/><path fill="#5483a5" d="M104 28 148 5v63l-44 24Z"/>
      <g transform="skewY(15)"><rect width="104" height="64" fill="url(#steel)"/><path stroke="#366483" stroke-width="4" d="M10 11h33m-33 8h33m-33 8h33m-33 8h33m-33 8h33"/><path fill="#064765" d="M77 7 56 36h14l-3 22 22-31H75Z"/></g>
    </g>
  </svg>
</template>

<style scoped>
svg { width:100%; overflow:visible; }
.wire { fill:none; stroke:#59ffd9; stroke-width:4; stroke-dasharray:12 7; }
.rotor { transform-origin:257px 85px; }
@media(prefers-reduced-motion:no-preference) {
  .rotor { animation:spin 12s linear infinite; }
  .wire { animation:current 1.6s linear infinite; }
  .led { animation:pulse 1.6s alternate infinite; }
}
@keyframes current { to { stroke-dashoffset:-76; } }
@keyframes spin { to { transform:rotate(360deg); } }
@keyframes pulse { to { opacity:.25; } }
</style>

<script setup lang="ts">
// The paths share junctions so the pulses travel along one continuous network.
const paths = [
  'M-40 244H75l70-70h150l42-42h186l66 66h172l60-60h108l50-50h225l53 53h210',
  'M-30 380l95-95v-41l80-70V35m0 139 58 58h200l34 34h102',
  'M215 64h208l55 55h46v13m65 66 30 30h134m68-90 57-57V-8',
  'M-30 779h130l67-67h145l44 44h156l50-50h189l62 62h155l42-42h240l96 96h145',
  'M106 920V774m61-62 62-62h156m127 106 49 49h121l96 96m32-135 65-65h175',
  'M1125-40v110l80 80v67l145 145h138m-105 410-90-90v-68l-55-55h-100',
]
const points = [
  [75,244,'N-0147'],[337,132,''],[589,198,'PLT-01'],[821,138,''],[979,88,'HPP-03'],
  [203,232,''],[437,266,'G-01'],[167,712,'T-208'],[356,756,''],[562,706,'VLV-17'],
  [813,768,''],[1010,726,'P-004'],[1250,726,'S-077'],[1205,217,''],[1293,614,''],
] as const
</script>
<template>
  <svg class="network-field" viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice" aria-hidden="true" focusable="false">
    <g v-for="(path, i) in paths" :key="path" fill="none"><path :d="path"/><path class="network-pulse" :d="path" :style="{'animation-delay':(-i*2.7)+'s'}"/></g>
    <g v-for="([x,y,code], i) in points" :key="x" :transform="'translate('+x+' '+y+')'">
      <circle r="2.5"/><g v-if="code" :style="{'--delay':(-i*1.6)+'s'}">
        <text x="9" y="-7">{{ code }}</text><text class="alternate" x="9" y="-7">{{ '0'+(i%2)+' · '+code.slice(0,3) }}</text>
      </g>
    </g>
  </svg>
</template>
<style scoped>
.network-field { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; color: var(--network-ink); }
path { stroke: currentColor; stroke-width: 1; opacity: .3; }
.network-pulse { opacity: .7; stroke-dasharray: 52 1600; animation: travel 18s linear infinite; }
circle { fill: currentColor; opacity: .7; }
text { fill: currentColor; font: var(--text-sm) ui-monospace, monospace; letter-spacing: 1px; animation: code 12s var(--delay) ease-in-out infinite; }
text.alternate { animation-name: alternate; opacity: 0; }
@keyframes travel { from {stroke-dashoffset:1652} to {stroke-dashoffset:0} }
@keyframes code { 0%,46%,100% {opacity:.85} 55%,93% {opacity:0} }
@keyframes alternate { 0%,46%,100% {opacity:0} 55%,93% {opacity:.7} }
@media (prefers-reduced-motion:reduce) { .network-pulse, text { animation:none; } .network-pulse, text.alternate { display:none; } }
</style>

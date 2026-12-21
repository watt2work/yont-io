<script setup lang="ts">
import { computed } from 'vue'
import { t } from '../i18n'
import { bearingFacts, number } from './metrics'

const props = defineProps<{ position: number; facts: ReturnType<typeof bearingFacts> }>()
const emit = defineEmits<{ select: [position: number] }>()
const questions = [
  { title: 'Neden bu alarmı inceliyoruz?', start: 0 },
  { title: 'Nasıl inceliyoruz?', start: 1 },
  { title: 'Ne sonuç çıktı?', start: 5 },
] as const
const current = computed(() => questions.filter(question => question.start <= props.position).at(-1))
const difference = computed(() => {
  if (!props.facts?.peer) return null
  const change = props.facts.last.value - props.facts.peer.value
  return (change > 0 ? '+' : '') + number(change)
})
</script>

<template>
  <nav class="questions" :aria-label="t('İncelemenin üç sorusu')">
    <ol>
      <li v-for="question in questions" :key="question.start">
        <button type="button" :aria-current="question === current ? 'step' : undefined" @click="emit('select', question.start)">
          {{ t(question.title) }}
        </button>
      </li>
    </ol>
  </nav>
  <div v-if="position === 0" class="chapter-intro">
    <p>{{ t('Vardiya, ısınmanın tek bir yatak pedinde yoğunlaşıp yoğunlaşmadığını ve alarmı kimin inceleyeceğini belirlemeli.') }}</p>
    <dl v-if="facts && (facts.span > 0 || facts.peer)" class="why-evidence">
      <div v-if="facts.span > 0">
        <dt>{{ t('Aynı pad') }} · {{ number(facts.span / 60) }} {{ t('dk') }}</dt>
        <dd>{{ number(facts.first.value) }} → {{ number(facts.last.value) }} °C</dd>
        <small>{{ facts.first.id }} → {{ facts.last.id }}</small>
      </div>
      <div v-if="facts.peer">
        <dt>{{ t('Komşu pad ile fark') }}</dt>
        <dd>{{ difference }} °C</dd>
        <small>{{ facts.last.id }} − {{ facts.peer.id }}</small>
      </div>
    </dl>
  </div>
  <section v-else-if="position < 5" class="method" aria-labelledby="c01-method">
    <h3 id="c01-method">{{ t('Tek ölçümden çok sayıda alarma') }}</h3>
    <ol>
      <li><strong>{{ t('Bir padde sapmayı bul') }}</strong>
        <p>{{ t('C01’de aynı padin dört dakikadaki değişimini ve komşu padle farkını ölçün.') }}</p></li>
      <li><strong>{{ t('Bir alarmı değerlendir') }}</strong>
        <p>{{ t('C01’de yont.io yük, yağ, soğutma ve ölçüm kalitesini bir araya getirir. Yerel model alarmı hangi ekibin inceleyeceğini önerir.') }}</p></li>
      <li><strong>{{ t('Birden çok olayda örüntü ara') }}</strong>
        <p>{{ t('Tesis pilotunda geçmiş olayları yük rejimine göre gruplandırıp sapmaları sınayabiliriz. Yanlış alarmları, kaçırılan olayları ve tespit gecikmesini birlikte ölçeriz.') }}</p></li>
    </ol>
  </section>
</template>

<style scoped>
.questions ol{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));list-style:none;margin:0;padding:0;border-block:1px solid var(--line)}
.questions li{min-width:0}.questions li+li{border-inline-start:1px solid var(--line)}
.questions button{width:100%;height:100%;min-height:48px;padding:.65rem 1rem;border:0;border-radius:0;background:transparent;color:var(--dim);text-align:start;white-space:normal;overflow-wrap:anywhere;font:600 clamp(.95rem,1.7vw,1.25rem)/1.24 var(--heading-font);cursor:pointer}
.questions button[aria-current=step]{box-shadow:inset 0 -3px var(--accent);color:var(--text);background:var(--surface-raised,var(--panel))}
.questions button:hover{color:var(--text)}.questions button:focus-visible{position:relative;z-index:1;outline:2px solid var(--focus);outline-offset:6px}
.chapter-intro{display:flex;align-items:center;justify-content:space-between;gap:.75rem 2rem;flex-wrap:wrap;padding:1rem}
.chapter-intro p{margin:0;line-height:1.45;flex:1 1 17rem;max-width:52ch}.method{padding:.85rem 1rem}
.method h3{margin:0 0 .65rem;font:650 clamp(1rem,1.65vw,1.28rem)/1.2 var(--heading-font)}
.method ol{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.75rem 1.35rem;margin:0;padding:0;list-style-position:inside}
.method li::marker{color:var(--accent);font:650 .93rem var(--heading-font)}.method strong{font:650 1rem var(--heading-font)}
.method p{margin:.28rem 0 0;line-height:1.42;font-size:.91rem;color:var(--dim)}
@media(max-width:700px){.method ol{grid-template-columns:minmax(0,1fr)}}
.why-evidence{display:flex;gap:.65rem 1.6rem;flex-wrap:wrap;margin:0}.why-evidence div{background:var(--surface);border-radius:6px;padding:.4rem .75rem}
.why-evidence dt,.why-evidence small{font-size:.78rem;color:var(--dim)}.why-evidence dd{margin:.15rem 0;font:650 clamp(1.1rem,2vw,1.55rem)/1.2 var(--heading-font);font-variant-numeric:tabular-nums}
@media(max-width:510px){.questions button{padding:.6rem .42rem;font-size:.91rem}.chapter-intro,.method{padding:.7rem}.why-evidence{gap:.65rem}}
</style>

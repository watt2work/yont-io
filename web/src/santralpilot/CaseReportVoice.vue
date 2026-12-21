<script setup lang="ts">
import { watch } from 'vue'
import { Volume2, VolumeX } from 'lucide-vue-next'
import { t } from '../i18n'
import { language } from '../preferences'
import { useReportSpeech, type TurkishAudio } from '../reports/speech'

const props = defineProps<{ text: string; turkishAudio: TurkishAudio }>()
const { speaking, failed, play, stop } = useReportSpeech()
watch([language, () => props.text], stop, { flush: 'sync' })
</script>

<template>
  <section class="case-voice" :aria-label="t('C01 vaka raporu')">
    <button type="button" @click="speaking ? stop() : play(text, language, turkishAudio)">
      <component :is="speaking ? VolumeX : Volume2" :size="18" :stroke-width="1.7" aria-hidden="true"/>
      {{ t(speaking ? 'Sesi durdur' : 'C01 raporunu dinle') }}
    </button>
    <details><summary>{{ t('Rapor metni') }}</summary><p>{{ text }}</p></details>
    <p v-if="failed" role="alert">{{ t('Ses oynatılamadı. Yeniden deneyebilir veya rapor metnini okuyabilirsiniz.') }}</p>
  </section>
</template>

<style scoped>
.case-voice{display:flex;align-items:baseline;gap:0 1rem;flex-wrap:wrap;padding:.5rem 1rem;border-block-end:1px solid var(--line);color:var(--text)}
.case-voice button,.case-voice summary{min-height:44px;align-content:center;cursor:pointer;color:var(--text);font:inherit}
.case-voice button{display:inline-flex;align-items:center;gap:.5rem;padding:.5rem .75rem;background:var(--panel);border:1px solid var(--line);border-radius:0;font-weight:600}
.case-voice summary{width:fit-content;text-decoration:underline;text-underline-offset:3px}
.case-voice details{max-width:100%}.case-voice p{max-width:68ch;line-height:1.5;margin:.25rem 0 .65rem;overflow-wrap:anywhere}
.case-voice :focus-visible{outline:2px solid var(--focus);outline-offset:6px}
</style>

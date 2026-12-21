<script setup lang="ts">
import { computed, provide, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Activity, Waves, Route, RotateCcw } from 'lucide-vue-next'
import { t } from '../i18n'
import { language } from '../preferences'
import WellEvidence from './WellEvidence.vue'
import BasinEvidence from './BasinEvidence.vue'
import RouteEvidence from './RouteEvidence.vue'
import CaseMap from './CaseMap.vue'
import SiteTwin from './SiteTwin.vue'
import { sites, type SiteId } from './caseSites'
import { canPresent } from './caseTransport'
import './decision-case.css'

const cases = [
  {
    id: 'well', icon: Activity, component: WellEvidence,
    label: 'Jeotermal kuyu', title: 'İki ölçüm aynı ana mı ait?',
    question: 'Son debi değişimini kim fark etti? Hangi kayıt, incelemeyi kimin sürdüreceğini belirledi?',
  },
  {
    id: 'basin', icon: Waves, component: BasinEvidence,
    label: 'HES planı', title: 'Ek 8 MW plana girer mi?',
    question: 'Son plan revizyonunda hangi teyit geç geldi? Teyit gelmezse planı kim kesinleştiriyor?',
  },
  {
    id: 'route', icon: Route, component: RouteEvidence,
    label: 'Yol keşfi', title: 'Sahada hangi varsayım değişti?',
    question: 'Son keşifte hangi varsayım değişti? Sonraki ekip bu bilgiyi nerede buldu?',
  },
] as const
const route = useRoute()
const current = computed(() => cases.find(item => item.id === route.params.scenario)!)
const revision = ref(0)
const stage = ref(0)
provide('liveReview',computed(()=>canPresent.value && stage.value===3))
const site = ref<SiteId>(current.value.id)
const info = computed(()=>sites[site.value])
const phases = ['Map · Harita', 'Plants · Tesis', 'Dijital ikiz', 'Kanıt ve yerel AI']
const openedBend = ref(false)
const field = ref(true)
function start() {
  revision.value++
  site.value=current.value.id
  openedBend.value=false
  field.value=true
  stage.value=0
}
watch(()=>current.value.id,start)
function selectSite(id:SiteId) {
  site.value=id
  stage.value=1
}
function go(step:number) {
  if(step===3 && stage.value===2 && site.value==='route') openedBend.value=true
  if(step===3 && site.value==='upstream') site.value='basin'
  if(step!==2) field.value=true
  stage.value=step
}
</script>

<template>
  <article class="decision-case" :class="{reviewing:stage===3}">
    <header>
      <b>SantralPilot AI</b>
      <nav :aria-label="t('Etkileşimli vakalar')">
        <RouterLink v-for="item in cases" :key="item.id"
          :to="{ name:'decision-case', params:{scenario:item.id}, query:{lang:language} }">
          <component :is="item.icon" :size="18" aria-hidden="true"/>{{ t(item.label) }}
        </RouterLink>
      </nav>
      <button type="button" @click="start"><RotateCcw :size="16" aria-hidden="true"/>{{ t('Yeniden başlat') }}</button>
    </header>
    <h1>{{ t(current.title) }}</h1>
    <p class="review-mode">{{ t('Sentetik veri') }} · {{ t('Temsili dijital ikiz') }} · {{ canPresent ? t('Yerel model eğitimi ve çıkarım') : t('Kurallı inceleme') }}</p>
    <div class="case-phases">
      <button v-for="(phase,i) in phases" :key="phase" type="button" :aria-current="i===stage?'step':undefined" @click="go(i)">0{{ i+1 }}　{{ t(phase) }}</button>
    </div>
    <div v-if="stage<3" class="exploration">
      <CaseMap v-if="stage===0" :key="current.id" :scenario="current.id" @select="selectSite"/>
      <SiteTwin v-else :key="site" :site="site" :detail="stage===2" v-model:field="field" @inspect="go(2)"/>
      <div v-if="stage===0" class="plant-info">
        <h2>{{ t('Haritadan tesisi seçin') }}</h2>
        <p>{{ t(sites[current.id].detail) }}</p>
        <button class="primary" type="button" @click="selectSite(current.id)">{{ t('Tesisi aç') }} · {{ t(sites[current.id].name) }}</button>
        <p class="muted">{{ t('Konumlar ve tesisler kurgusaldır. Gerçek saha verisi kullanılmaz.') }}</p>
      </div>
      <div v-else class="plant-info">
        <div v-if="current.id==='basin'" class="switch-sites">
          <button v-for="id in (['upstream','basin'] as const)" :key="id" type="button" :aria-pressed="site===id" @click="selectSite(id)">{{ t(sites[id].name) }}</button>
        </div>
        <h2>{{ t(info.name) }} · {{ stage===2 ? t(info.point) : info.code }}</h2>
        <p class="delta">{{ t(info.source) }}</p>
        <template v-if="stage===2 && site==='route' && !field">
          <b>{{ t('2 Aralık · Ofis') }}</b>
          <p>{{ t('İlk rota mevcut yolu izliyor. Harita virajdaki geçiş genişliğini doğrulamıyor. Saha gözlemini açın.') }}</p>
        </template>
        <template v-else>
          <b>{{ t(info.signal) }}</b>
          <p>{{ t(stage===1 ? info.detail : info.focus) }}</p>
        </template>
        <button v-if="stage===1" class="primary" type="button" @click="go(2)">{{ t('Yakından incele') }} · {{ t(info.point) }}</button>
        <button v-else-if="site==='upstream'" class="primary" type="button" @click="selectSite('basin')">{{ t('HES B’ye geç') }}</button>
        <button v-else type="button" class="primary" @click="go(3)">{{ t('Kanıtları incele') }}</button>
      </div>
    </div>
    <div v-show="stage===3" :key="current.id+revision" class="analysis-stage">
      <div class="evidence">
        <RouteEvidence v-if="current.id==='route'" :from-twin="openedBend"/>
        <component v-else :is="current.component"/>
      </div>
      <details>
        <summary>{{ t('Birlikte değerlendirelim') }}</summary>
        <p>{{ t(current.question) }}</p>
      </details>
    </div>
    <footer>{{ t('Kararı yetkili uzman verir. Sistem OT komutu göndermez.') }}</footer>
  </article>
</template>

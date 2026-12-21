<script setup lang="ts">
import { computed } from 'vue'
import { number } from '../format'
import { t } from '../i18n'
import { type Check, checks } from '../layers/1-equipment'
import { plant } from './state'

const list = computed(() => checks(plant.value))

const name = (key: Check['key']) =>
  ({
    'string-voltage': t('String gerilimi (soğukta)'),
    'mppt-window': t('MPPT penceresi'),
    'mppt-inputs': t('MPPT girişleri'),
    'dc-ac': t('DC/AC oranı'),
    'structure-strings': t('Yapı ve string uyumu'),
    transformer: t('Trafo gücü'),
    'lv-match': t('Trafo AG tarafı'),
    export: t('İhracat sınırına ulaşılabilir'),
    weather: t('Hava istasyonu sayısı'),
  })[key]

function detail(check: Check) {
  const d = check.detail
  const n = (key: string, digits = 0) => number(d[key], digits)
  switch (check.key) {
    case 'string-voltage': return t('{v} V, sınır {l} V', { v: n('vocCold'), l: n('limit') })
    case 'mppt-window': return t('sıcakta {a} V, soğukta {b} V, pencere {min}–{max} V', { a: n('vmpHot'), b: n('vmpCold'), min: n('min'), max: n('max') })
    case 'mppt-inputs': return t('{s} string, {i} giriş · MPPT başına {c} A (sınır {m} A)', { s: n('strings'), i: n('inputs'), c: n('iscPerMppt', 1), m: n('maxIsc') })
    case 'dc-ac': return t('{r} (sınır {m})', { r: n('ratio', 2), m: n('max', 2) })
    case 'structure-strings': return t('{m} modüllük yapıya {s} modüllük string, inverter başına {n} string', { m: n('modulesPerStructure'), s: n('stringModules'), n: n('stringsPerInverter') })
    case 'transformer': return t('{need} kVA gerekli, {have} kVA var', { need: n('need'), have: n('have') })
    case 'lv-match': return t('trafo {a} V, inverter {b} V', { a: n('trafoLV'), b: n('inverterAC') })
    case 'export': return t('kurulu AC {i} MW, sınır {e} MW', { i: n('installedMW', 1), e: n('exportMW', 1) })
    case 'weather': return t('{h} var, {n} gerekli', { h: n('have'), n: n('need') })
  }
}
</script>

<template>
  <div class="checks">
    <p class="note">{{ t('Seçilen modeller ve sayılar birbirine uyuyor mu? Ayarları değiştirip bozulduğunu gör.') }}</p>
    <ul>
      <li v-for="check in list" :key="check.key" :class="check.ok ? 'ok' : 'bad'">
        <span class="mark">{{ check.ok ? '✓' : '✕' }}</span>
        <div>
          <b>{{ name(check.key) }}</b>
          <small>{{ detail(check) }}</small>
        </div>
      </li>
    </ul>
  </div>
</template>

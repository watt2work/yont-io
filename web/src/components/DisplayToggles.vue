<script setup lang="ts">
import { Moon, Sun } from 'lucide-vue-next'
import { t } from '../i18n'
import { language, theme, toggleLanguage, toggleTheme } from '../preferences'
</script>

<template>
  <div class="display-toggles" role="group" :aria-label="t('Görünüm tercihleri')">
    <button type="button" role="switch" class="display-switch" data-preference="language"
      :aria-label="t('Türkçe arayüz')" :aria-checked="language === 'tr'"
      :title="language === 'en' ? 'Türkçe' : 'English'" @click="toggleLanguage">
      <span aria-hidden="true" :class="{ chosen: language === 'en' }">EN</span>
      <span aria-hidden="true" :class="{ chosen: language === 'tr' }">TR</span>
    </button>
    <button type="button" role="switch" class="display-switch" data-preference="theme"
      :aria-label="t('Açık tema')" :aria-checked="theme === 'light'"
      :title="theme === 'dark' ? t('Açık temaya geç') : t('Koyu temaya geç')" @click="toggleTheme">
      <span aria-hidden="true" :class="{ chosen: theme === 'dark' }"><Moon :size="15" /></span>
      <span aria-hidden="true" :class="{ chosen: theme === 'light' }"><Sun :size="16" /></span>
    </button>
  </div>
</template>

<style scoped>
/* One compact control: language and theme share a single bordered group of two 32px switches. */
.display-toggles { display: inline-flex; align-items: center; flex: none; overflow: hidden; border: 1px solid var(--control-line); border-radius: 8px; background: var(--surface); }
.display-switch { display: inline-flex; align-items: center; gap: 2px; padding: 0 3px; min-height: var(--control-sm); height: var(--control-sm); border: 0; border-radius: 0; background: transparent; color: var(--dim); }
.display-switch + .display-switch { border-left: 1px solid var(--line); }
.display-switch:hover:not(:disabled) { background: var(--hover); }
.display-switch span { display: grid; place-items: center; min-width: 26px; height: 24px; padding: 0 4px; border-radius: 5px; font-size: var(--text-sm); font-weight: 700; letter-spacing: .02em; }
.display-switch .chosen { background: var(--action); color: var(--on-action); }
@media (max-width:420px) {
  .display-switch span:not(.chosen) { display:none; }
  .display-switch span { min-width:28px; }
}
@media (forced-colors: active) { .display-switch .chosen { outline: 1px solid Highlight; } }
</style>

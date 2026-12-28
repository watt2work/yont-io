<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowUpRight, BookOpen, Mail } from 'lucide-vue-next'
import { t } from '../i18n'
import { language } from '../preferences'
import { installationGuide } from '../distribution'
import { Dialog } from '../ui'

defineProps<{ empty?: boolean }>()
const open = ref(false)
const address = 'hello@watt2work.com'
// Use fixed copy only. The mail client owns the draft and the user decides whether to send it.
const draft = computed(() => 'mailto:' + address + '?subject=' +
  encodeURIComponent(t('SantralPilot AI yerel kurulum başvurusu')) + '&body=' +
  encodeURIComponent(t('Merhaba, tesisimizdeki yont.io kurulumunda SantralPilot AI kullanmak istiyoruz. Görüşmek için bana bu adresten ulaşabilirsiniz.')))
</script>

<template>
  <section class="site-access" :class="{ 'site-access-empty': empty }">
    <h2>{{ empty ? t('Henüz bir tesis tanımlanmadı.') : t('Tesisinizde SantralPilot AI') }}</h2>
    <p v-if="empty">{{ t('Ekipman ve veri kaynaklarını tanımlamak için yerel tesis paketinizi ekleyin.') }}</p>
    <p>{{ t('SantralPilot AI isteğe bağlıdır. Başvuru tesis verisi paylaşmaz ve uzaktan erişim izni vermez.') }}</p>
    <div class="site-links">
      <a v-if="empty" :href="installationGuide(language)" target="_blank" rel="noopener noreferrer">
        <BookOpen :size="16" aria-hidden="true" />{{ t('Kurulum kılavuzu') }}
      </a>
      <button type="button" aria-haspopup="dialog" @click="open = true">
        {{ t('SantralPilot AI için başvur') }} <ArrowUpRight :size="16" aria-hidden="true" />
      </button>
    </div>
    <Dialog v-model:open="open" :title="t('SantralPilot AI yerel kurulum başvurusu')"
      :description="t('Watt2Work ile bir görüşme planlamak için e-posta taslağını açın. Mesajı inceleyip gönderdiğinizde başvurunuz iletilir.')">
      <p>{{ t('İlk görüşme için iletişim adresiniz yeterli. Tesis verisi veya erişim bilgisi eklemeyin.') }}</p>
      <a class="draft-link" :href="draft"><Mail :size="18" aria-hidden="true" />{{ t('E-posta taslağını aç') }}</a>
      <span class="draft-address">{{ address }}</span>
    </Dialog>
  </section>
</template>

<style scoped>
.site-access { min-width:0; max-width:54ch; color:var(--text); }
.site-access-empty { max-width:64ch; padding:clamp(20px,5vw,64px); }
.site-access h2 { margin:0; font:650 1.22rem/1.22 var(--heading-font); letter-spacing:-.03em; }
.site-access-empty h2 { font-size:clamp(1.7rem,3vw,2.6rem); text-wrap:balance; }
.site-access p,.draft-address { margin:8px 0; color:var(--dim); line-height:1.5; }
.site-links,.site-links a,.site-links button,.draft-link { display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
.site-links { gap:6px 18px; margin-top:10px; }
.site-links button,.site-links a,.draft-link { min-height:42px; font-weight:650; color:var(--accent); }
.site-links button { padding:0; border:none; background:transparent; }
.site-links button:hover,.site-links a:hover,.draft-link:hover { text-decoration:underline; text-underline-offset:4px; }
.draft-address { user-select:all; font-size:.92rem; margin:0; }
@media (max-width:820px), (max-height:599px) {
  .project-home .site-access h2 { font-size:1rem; }
  .project-home .site-access p { font-size:.85rem; line-height:1.35; margin:4px 0; }
  .project-home .site-links { margin:0; }
}
@media (max-width:820px) and (max-height:639px) {
  .project-home .site-access p { margin:2px 0; font-size:.8125rem; line-height:1.3; }
}
</style>

<script setup lang="ts">
// Sign-in. The modern flow (email code, optional Google) is driven by `provider.methods` from
// GET /session/providers. While that list is empty the earlier username/password pilot form and the
// OIDC button render exactly as before, so nothing breaks during the transition.
import { Activity, ArrowLeft, ArrowRight, Bell, Database, LoaderCircle, Mail, ShieldCheck, TriangleAlert } from 'lucide-vue-next'
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { AccessError, googleUrl, startEmail, verifyEmail } from '../accessApi'
import { API_BASE, describeError, identity, request, type Session } from '../api'
import { t } from '../i18n'
import { language } from '../preferences'
import { Badge, Button, Field, Input } from '../ui'
import CodeInput from './CodeInput.vue'
import hydroImage from '../components/atlas-hydro.webp'

const props = defineProps<{
  provider?: { methods?: string[]; synthetic?: boolean; mode?: 'pilot' | 'oidc' }
  authError: string
  compact?: boolean
  showHydro?: boolean
}>()
const emit = defineEmits<{ retry: []; 'before-redirect': []; 'signed-in': [] }>()
const router = useRouter()

const methods = computed(() => props.provider?.methods ?? [])
const modern = computed(() => methods.value.length > 0)
const hasEmail = computed(() => methods.value.includes('email'))
const hasGoogle = computed(() => methods.value.includes('google'))

// Modern flow state.
const step = ref<'email' | 'code'>('email')
const email = ref('')
const code = ref('')
const busy = ref(false)
const error = ref('')
const codeInvalid = ref(false)
const resendAt = ref(0)
const blockedUntil = ref(0)
const now = ref(Date.now())
const emailInput = ref<InstanceType<typeof Input>>()
const codeBoxes = ref<InstanceType<typeof CodeInput>>()
let ticker = 0
const seconds = (until: number) => Math.max(0, Math.ceil((until - now.value) / 1000))
const resendIn = computed(() => seconds(resendAt.value))
const blockedFor = computed(() => seconds(blockedUntil.value))
function tick() {
  now.value = Date.now()
  if (!seconds(resendAt.value) && !seconds(blockedUntil.value)) {
    window.clearInterval(ticker)
    ticker = 0
  }
}
function startTicker() {
  now.value = Date.now()
  if (!ticker) ticker = window.setInterval(tick, 500)
}
onBeforeUnmount(() => window.clearInterval(ticker))

onMounted(() => {
  if (new URLSearchParams(location.search).get('login_error')) {
    error.value = t('Google ile giriş tamamlanamadı. Tekrar deneyin veya e-posta kodunu kullanın.')
    const { login_error: _drop, ...query } = router.currentRoute.value.query
    void router.replace({ query })
  }
  if (modern.value && !props.compact) void nextTick(() => emailFocus())
})
function emailFocus() {
  ;(emailInput.value?.$el as HTMLInputElement | undefined)?.focus()
}

function failure(cause: unknown, fallback: string) {
  if (!(cause instanceof AccessError)) return fallback
  if (cause.status === 0) return t('Sunucu ile bağlantı kurulamadı.')
  if (cause.status === 429) {
    const wait = cause.retryAfter ?? 30
    blockedUntil.value = Date.now() + wait * 1000
    startTicker()
    return t('Çok fazla deneme. {n} saniye sonra tekrar deneyin.', { n: wait })
  }
  if (cause.status === 422) return t('Geçerli bir e-posta adresi girin.')
  return fallback
}

async function sendCode() {
  error.value = ''
  const address = email.value.trim()
  if (!/^\S+@\S+\.\S+$/.test(address)) {
    error.value = t('Geçerli bir e-posta adresi girin.')
    emailFocus()
    return
  }
  busy.value = true
  try {
    const result = await startEmail(address)
    email.value = address
    resendAt.value = Date.now() + (result.resend_after || 60) * 1000
    startTicker()
    code.value = ''
    codeInvalid.value = false
    step.value = 'code'
    busy.value = false
    await nextTick()
    codeBoxes.value?.focus()
  } catch (cause) {
    error.value = failure(cause, t('Kod gönderilemedi. Tekrar deneyin.'))
  } finally {
    busy.value = false
  }
}

async function verify(value = code.value) {
  if (busy.value || value.length !== 8) return
  error.value = ''
  codeInvalid.value = false
  busy.value = true
  try {
    identity.value = await verifyEmail(email.value, value)
    emit('signed-in')
  } catch (cause) {
    codeInvalid.value = true
    error.value =
      cause instanceof AccessError && cause.status === 400
        ? t('Kod geçersiz veya süresi doldu.')
        : failure(cause, t('Giriş tamamlanamadı. Tekrar deneyin.'))
    code.value = ''
    busy.value = false
    await nextTick()
    codeBoxes.value?.focus()
  } finally {
    busy.value = false
  }
}

function changeEmail() {
  step.value = 'email'
  code.value = ''
  error.value = ''
  codeInvalid.value = false
  void nextTick(emailFocus)
}
function returnPath() {
  try {
    return sessionStorage.getItem('yont-io.after-login') || location.pathname + location.search
  } catch {
    return location.pathname + location.search
  }
}
const googleHref = computed(() => googleUrl(returnPath()))

// Earlier username/password pilot form.
const username = ref('')
const password = ref('')
const working = ref(false)
const pilotError = ref('')
async function signIn() {
  pilotError.value = ''
  working.value = true
  try {
    await request('/session/login', 'POST', { username: username.value.trim(), password: password.value })
    identity.value = await request<Session>('/session')
    password.value = ''
    emit('signed-in')
  } catch (cause) {
    pilotError.value = describeError(cause)
  } finally {
    working.value = false
  }
}
const highlights = [
  { icon: Activity, label: 'Canlı izleme' },
  { icon: Bell, label: 'Alarm ve vaka yönetimi' },
  { icon: Database, label: 'Veri sorgulama ve trend' },
]
</script>

<template>
  <section v-if="!modern" class="login-card">
    <slot name="pilot" />
    <h1>{{ t('Operasyon portalına giriş') }}</h1>
    <p class="muted">{{ t('Yetkili tesislerinize ve çalışma alanlarınıza erişin.') }}</p>
    <form v-if="provider?.mode === 'pilot'" @submit.prevent="signIn">
      <label>{{ t('Kullanıcı adı') }} <input v-model="username" autocomplete="username" required /></label>
      <label>{{ t('Parola') }} <input v-model="password" autocomplete="current-password" type="password" required /></label>
      <p v-if="pilotError || authError" class="notice error" role="alert">{{ t(pilotError || authError) }}</p>
      <button type="submit" class="primary" :disabled="working">{{ working ? t('Giriş yapılıyor…') : t('Giriş yap') }}</button>
    </form>
    <a v-else-if="provider?.mode === 'oidc'" :href="API_BASE + '/session/oidc?language=' + language" class="button primary" @click="emit('before-redirect')">{{ t('Kurumsal oturum aç') }}</a>
    <p v-else-if="authError" class="notice error" role="alert">{{ t(authError) }}</p>
    <button v-if="!provider" type="button" @click="emit('retry')">{{ t('Yeniden dene') }}</button>
  </section>

  <div
    v-else
    class="min-w-0 text-card-foreground"
    :class="compact
      ? 'compact-login'
      : 'grid max-h-full w-full max-w-[920px] overflow-auto rounded-lg border border-line bg-card shadow-popover md:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]'"
  >
    <aside v-if="!compact" class="lp-brand relative hidden flex-col justify-between gap-10 overflow-hidden p-9 md:flex">
      <div class="relative grid gap-4">
        <img src="/favicon.svg?yont-v1" alt="" width="52" height="52" class="rounded-xl" />
        <div>
          <p class="font-heading text-2xl font-semibold tracking-tight">yont.io <span class="brand-credit" lang="en">by watt2work</span></p>
          <p lang="en" class="text-sm text-muted-foreground">Your Own Neural Toolkit for Industrial Operations</p>
        </div>
      </div>
      <figure v-if="showHydro" class="hydro-intro">
        <img :src="hydroImage" width="1200" height="800" :alt="t('Hidroelektrik santralinin temsili kesiti')"/>
        <figcaption><strong>{{ t('Hidroelektrik santrali') }}</strong><span>{{ t('HES dijital ikizi') }}</span></figcaption>
      </figure>
      <div v-else class="relative grid gap-5">
        <h2 class="font-heading text-xl font-semibold leading-snug">{{ t('Tüm tesisleriniz, tek portalda') }}</h2>
        <p class="text-md text-muted-foreground">
          {{ t('Güneş, rüzgâr, hidro ve termik santralleri canlı izleyin, alarmları yönetin ve verilerinizi sorgulayın.') }}
        </p>
        <ul class="m-0 grid list-none gap-3 p-0">
          <li v-for="item in highlights" :key="item.label" class="flex items-center gap-3 text-md">
            <span class="inline-flex size-8 items-center justify-center rounded-md border border-tint-border bg-tint text-accent">
              <component :is="item.icon" :size="16" aria-hidden="true" />
            </span>
            {{ t(item.label) }}
          </li>
        </ul>
      </div>
    </aside>

    <section class="grid min-w-0 grid-cols-1 content-center" :class="{ 'gap-6 p-6 sm:p-10': !compact }">
      <slot v-if="step==='email'" name="pilot" />
      <div class="grid gap-2">
        <div class="flex items-center justify-between gap-3">
          <h1 class="!m-0 font-heading !text-2xl font-semibold !tracking-tight">
            {{ step === 'email' ? t('Hesabınıza giriş yapın') : t('Giriş kodunuzu girin') }}
          </h1>
          <Badge v-if="provider?.synthetic" variant="warning">{{ t('Sentetik') }}</Badge>
        </div>
        <p v-if="step === 'email'" class="login-explainer text-md text-muted-foreground">
          {{ t('Yetkili tesislerinize ve çalışma alanlarınıza erişin.') }}
        </p>
        <p v-else class="text-md text-muted-foreground [overflow-wrap:anywhere]">
          {{ t('{email} adresine 8 haneli bir kod gönderdik. Gelen kutunuzu kontrol edin.', { email }) }}
        </p>
      </div>

      <p
        v-if="error || authError"
        role="alert"
        class="flex items-start gap-2.5 rounded-md border border-danger bg-error-bg px-3 py-2.5 text-base text-danger"
      >
        <TriangleAlert :size="16" class="mt-0.5 shrink-0" aria-hidden="true" />
        <span>{{ error || t(authError) }}</span>
      </p>

      <form v-if="hasEmail && step === 'email'" class="grid" :class="compact ? 'gap-2.5' : 'gap-4'" novalidate @submit.prevent="sendCode()">
        <Field v-slot="{ id }" :label="t('E-posta adresi')">
          <Input
            :id="id"
            ref="emailInput"
            v-model="email"
            type="email"
            name="email"
            autocomplete="email"
            inputmode="email"
            placeholder="ad@sirket.example"
            :invalid="Boolean(error) && !blockedFor"
            :disabled="busy"
          />
        </Field>
        <Button type="submit" variant="primary" class="min-h-11 w-full" :disabled="busy || blockedFor > 0">
          <LoaderCircle v-if="busy" :size="16" class="animate-spin" aria-hidden="true" />
          <Mail v-else :size="16" aria-hidden="true" />
          {{ busy ? t('Kod gönderiliyor…') : blockedFor > 0 ? t('{n} sn bekleyin', { n: blockedFor }) : t('Giriş kodu gönder') }}
          <ArrowRight v-if="!busy && !blockedFor" :size="16" aria-hidden="true" />
        </Button>
        <p class="login-explainer flex items-center gap-2 text-sm text-muted-foreground">
          <ShieldCheck :size="14" class="shrink-0" aria-hidden="true" />
          {{ t('Parola gerekmez. E-postanıza tek kullanımlık bir kod göndeririz.') }}
        </p>
      </form>

      <form v-else-if="hasEmail" class="grid gap-5" @submit.prevent="verify()">
        <CodeInput ref="codeBoxes" v-model="code" :label="t('Giriş kodu')" :invalid="codeInvalid" :disabled="busy" @complete="verify" />
        <Button type="submit" variant="primary" class="min-h-11 w-full" :disabled="busy || code.length !== 8 || blockedFor > 0">
          <LoaderCircle v-if="busy" :size="16" class="animate-spin" aria-hidden="true" />
          {{ busy ? t('Doğrulanıyor…') : blockedFor > 0 ? t('{n} sn bekleyin', { n: blockedFor }) : t('Giriş yap') }}
        </Button>
        <div class="flex flex-wrap items-center justify-between gap-2">
          <Button type="button" variant="ghost" size="sm" @click="changeEmail">
            <ArrowLeft :size="14" aria-hidden="true" />{{ t('Farklı e-posta kullan') }}
          </Button>
          <Button type="button" variant="ghost" size="sm" :disabled="busy || resendIn > 0 || blockedFor > 0" @click="sendCode()">
            {{ resendIn > 0 ? t('{n} sn sonra yeniden gönder', { n: resendIn }) : t('Kodu yeniden gönder') }}
          </Button>
        </div>
        <p class="text-sm text-muted-foreground">
          {{ t('Kod gelmediyse gereksiz posta klasörüne bakın. Ağınızdan kısa sürede çok sayıda yeni kişi kod istediyse bir saat sonra yeniden deneyin.') }}
          <template v-if="hasGoogle">{{ t('Beklemeden girmek için geri dönüp Google ile devam edin.') }}</template>
        </p>
      </form>

      <template v-if="hasGoogle && step === 'email'">
        <div v-if="hasEmail" class="login-divider items-center gap-3 text-sm text-muted-foreground" aria-hidden="true">
          <span class="h-px flex-1 bg-line" />{{ t('veya') }}<span class="h-px flex-1 bg-line" />
        </div>
        <Button as="a" :href="googleHref" variant="default" class="min-h-11 w-full" @click="emit('before-redirect')">
          <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true">
            <path fill="#EA4335" d="M24 9.5c3.5 0 6.6 1.2 9.1 3.6l6.8-6.8C35.8 2.4 30.3 0 24 0 14.6 0 6.5 5.4 2.6 13.2l7.9 6.1C12.4 13.6 17.7 9.5 24 9.5z" />
            <path fill="#4285F4" d="M46.1 24.5c0-1.6-.1-3.1-.4-4.5H24v9h12.4c-.5 2.9-2.2 5.3-4.6 7l7.4 5.7c4.3-4 6.9-9.9 6.9-17.2z" />
            <path fill="#FBBC05" d="M10.5 28.7c-.5-1.4-.8-3-.8-4.7s.3-3.2.8-4.7l-7.9-6.1C.9 16.4 0 20.1 0 24s.9 7.6 2.6 10.8l7.9-6.1z" />
            <path fill="#34A853" d="M24 48c6.3 0 11.6-2.1 15.5-5.7l-7.4-5.7c-2.1 1.4-4.8 2.3-8.1 2.3-6.3 0-11.6-4.1-13.5-9.9l-7.9 6.1C6.5 42.6 14.6 48 24 48z" />
          </svg>
          {{ t('Google ile devam et') }}
        </Button>
      </template>
    </section>
  </div>
</template>

<style scoped>
.login-divider { display:flex; }
.lp-brand {
  background:
    radial-gradient(circle at 12% 8%, color-mix(in srgb, var(--action) 26%, transparent), transparent 55%),
    linear-gradient(160deg, var(--tint), var(--sidebar));
  border-right: 1px solid var(--line);
}
.lp-brand::before {
  content: '';
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(var(--tint-border) 1px, transparent 1px),
    linear-gradient(90deg, var(--tint-border) 1px, transparent 1px);
  background-size: 34px 34px;
  opacity: 0.16;
  mask-image: radial-gradient(circle at 80% 100%, #000, transparent 70%);
}
.hydro-intro{position:relative;margin:0;min-width:0}.hydro-intro img{display:block;width:100%;height:auto;aspect-ratio:1.36;object-fit:cover}
.hydro-intro figcaption{padding:.7rem 0;border-top:1px solid var(--line)}.hydro-intro strong,.hydro-intro span{display:block}
.hydro-intro strong{font:650 clamp(1.35rem,2.2vw,1.8rem)/1.15 var(--heading-font)}.hydro-intro span{margin-top:.25rem;color:var(--dim)}
</style>

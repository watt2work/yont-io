import { onBeforeUnmount, onMounted, ref } from 'vue'
import { language } from '../preferences'
import { readPref, writePref, type Arrival } from './model'

export const voices = ['Siren', 'Announcement', 'Ding-dong', 'Terminal', 'Bell', 'Beep'] as const
export type Voice = (typeof voices)[number]
export const defaults = {
  voice: 'Siren' as Voice,
  volume: 45,
  bursts: 2,
  pitch: 660,
  spacing: 280,
  critical: true,
  absence: false,
  minutes: 60,
}
export type Sound = typeof defaults
const clamp = (v: unknown, min: number, max: number, def: number) =>
  typeof v === 'number' && Number.isFinite(v) ? Math.max(min, Math.min(max, Math.round(v))) : def
export function useSound(key: string) {
  const saved = readPref<Partial<Sound> | null>(key, {}) || {}
  const config = ref<Sound>({
    voice: voices.includes(saved.voice as Voice) ? saved.voice! : defaults.voice,
    volume: clamp(saved.volume, 0, 100, defaults.volume),
    bursts: clamp(saved.bursts, 1, 5, defaults.bursts),
    pitch: clamp(saved.pitch, 120, 1800, defaults.pitch),
    spacing: clamp(saved.spacing, 100, 2000, defaults.spacing),
    minutes: clamp(saved.minutes, 1, 10080, defaults.minutes),
    critical: saved.critical ?? true,
    absence: saved.absence ?? false,
  })
  let ctx: AudioContext | undefined,
    speechTimer: number | undefined,
    serial = 0
  const ready = ref(false)
  async function unlock() {
    try {
      ctx ??= new AudioContext()
      if (ctx.state === 'suspended') await ctx.resume()
      ready.value = ctx.state === 'running'
    } catch {
      ready.value = false
    }
  }
  const unlockOnGesture = () => {
    if (!ready.value) void unlock()
  }
  onMounted(() => {
    window.addEventListener('pointerdown', unlockOnGesture)
    window.addEventListener('keydown', unlockOnGesture)
  })
  onBeforeUnmount(() => {
    window.removeEventListener('pointerdown', unlockOnGesture)
    window.removeEventListener('keydown', unlockOnGesture)
    serial++
    clearTimeout(speechTimer)
    if (ctx) void ctx.close()
  })
  function play() {
    if (!ctx || !ready.value || !config.value.volume) return
    const { voice, volume, bursts, pitch, spacing } = config.value
    if (voice === 'Announcement' && 'speechSynthesis' in window) {
      const seq = ++serial
      clearTimeout(speechTimer)
      window.speechSynthesis.cancel()
      function speak(i: number) {
        if (seq !== serial) return
        const u = new SpeechSynthesisUtterance(
          language.value === 'tr' ? 'Alarm bildirimi' : 'Alarm notification',
        )
        u.lang = language.value === 'tr' ? 'tr-TR' : 'en-GB'
        u.volume = volume / 100
        u.pitch = Math.min(2, Math.max(0.1, pitch / 660))
        u.onend = () => {
          if (i + 1 < bursts && seq === serial) speechTimer = window.setTimeout(() => speak(i + 1), spacing)
        }
        window.speechSynthesis.speak(u)
      }
      speak(0)
      return
    }
    const length = voice === 'Siren' ? 0.55 : voice === 'Ding-dong' ? 0.48 : voice === 'Bell' ? 0.45 : 0.16
    for (let i = 0; i < bursts; i++) {
      const at = ctx.currentTime + 0.02 + i * (length + spacing / 1000)
      const osc = ctx.createOscillator(),
        gain = ctx.createGain()
      osc.type = voice === 'Terminal' ? 'square' : voice === 'Siren' ? 'triangle' : 'sine'
      osc.frequency.setValueAtTime(pitch, at)
      if (voice === 'Siren') {
        osc.frequency.exponentialRampToValueAtTime(pitch * 1.7, at + length / 2)
        osc.frequency.exponentialRampToValueAtTime(pitch, at + length)
      }
      if (voice === 'Ding-dong') osc.frequency.setValueAtTime(pitch * 0.75, at + 0.21)
      if (voice === 'Bell') osc.frequency.exponentialRampToValueAtTime(pitch * 0.96, at + length)
      gain.gain.setValueAtTime(0.0001, at)
      gain.gain.exponentialRampToValueAtTime((volume / 100) * 0.18, at + 0.012)
      gain.gain.exponentialRampToValueAtTime(0.0001, at + length)
      osc.connect(gain).connect(ctx.destination)
      osc.onended = () => {
        osc.disconnect()
        gain.disconnect()
      }
      osc.start(at)
      osc.stop(at + length + 0.01)
    }
  }
  function notify(arrivals: Arrival[]) {
    if (
      arrivals.some(
        (e) =>
          e.watched ||
          (config.value.critical && e.severity === 'critical') ||
          (config.value.absence && e.absence != null && e.absence >= config.value.minutes * 60),
      )
    )
      play()
  }
  return {
    config,
    ready,
    notify,
    save: () => writePref(key, config.value),
    test: async () => {
      await unlock()
      play()
    },
    reset: () => {
      config.value = { ...defaults }
      writePref(key, config.value)
    },
  }
}
export type Player = ReturnType<typeof useSound>

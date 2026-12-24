import { onBeforeUnmount, ref } from 'vue'
import { readPref, writePref, type Arrival } from './model'

export const cues = [
  { id: 'drop', en: 'Water drop', tr: 'Su damlası' },
  { id: 'latch', en: 'Latch', tr: 'Mandal' },
  { id: 'ratchet', en: 'Ratchet', tr: 'Cırcır' },
  { id: 'wood', en: 'Wood taps', tr: 'Ahşap vuruşu' },
] as const
type Cue = (typeof cues)[number]['id']
const defaults = { cue: 'drop' as Cue, enabled: false, critical: true, absence: false, minutes:60, level:35 }
type Settings = typeof defaults
const bounded = (value: unknown, min:number, max:number, fallback:number) =>
  typeof value === 'number' && Number.isFinite(value) ? Math.min(max, Math.max(min,Math.round(value))) : fallback

export function useSound(key:string) {
  const storage = key + '.recordings.v1'
  const saved = readPref<Partial<Settings>|null>(storage,{}) || {}
  const config = ref<Settings>({
    cue: cues.find(item => item.id === saved.cue)?.id ?? defaults.cue,
    enabled: saved.enabled === true,
    absence: saved.absence === true,
    critical: saved.critical !== false,
    minutes: bounded(saved.minutes,1,10080,60),
    level: bounded(saved.level,0,100,35),
  })
  const blocked = ref(false)
  let audio:HTMLAudioElement | undefined
  function stop() { audio?.pause(); audio = undefined }
  onBeforeUnmount(stop)
  async function play() {
    stop()
    const {cue,level}=config.value
    const clip = new Audio('/event-audio/' + cue + '.wav')
    audio = clip
    clip.volume = level/100
    try {
      await clip.play()
      if (audio === clip) blocked.value = false
    } catch {
      if (audio === clip) blocked.value = true
    }
  }
  function notify(arrivals:Arrival[]) {
    const settings=config.value
    if (settings.enabled && settings.level > 0 && arrivals.some(item =>
      item.watched || (settings.critical && item.severity === 'critical') ||
      (settings.absence && item.absence != null && item.absence >= settings.minutes*60)
    )) void play()
  }
  function save() {
    if (!config.value.enabled) stop()
    writePref(storage,config.value)
  }
  return { config, blocked, notify, save, test:play,
    reset:()=>{config.value={...defaults};save();blocked.value=false} }
}
export type Player = ReturnType<typeof useSound>

import { onBeforeUnmount, ref } from 'vue'
import { API_BASE, sitePath } from '../api'
import type { Language } from '../preferences'

export type TurkishAudio = (signal: AbortSignal) => string | Promise<Blob>

export async function postSpeech(url: string, signal: AbortSignal, text?: string) {
  const response = await fetch(url, {
    method: 'POST', credentials: 'same-origin', signal,
    ...(text === undefined ? {} : {
      headers: { 'Content-Type': 'application/json', 'X-YONT-IO-Module': 'reports' },
      body: JSON.stringify({ text }),
    }),
  })
  if (!response.ok || response.headers.get('Content-Type')?.split(';')[0] !== 'audio/wav') throw new Error('EMA')
  return response.blob()
}

export function siteSpeech(site: string, text: string, signal: AbortSignal) {
  return postSpeech(sitePath(API_BASE + '/reports/speech', site), signal, text)
}

export function useReportSpeech() {
  const speaking = ref(false), failed = ref(false)
  let current: AbortController | undefined
  let player: HTMLAudioElement | undefined
  let utterance: SpeechSynthesisUtterance | undefined
  let objectUrl: string | undefined

  function stop() {
    current?.abort()
    current = undefined
    if (player) {
      player.onended = player.onerror = null
      player.pause()
      player = undefined
    }
    if (utterance) {
      utterance.onend = utterance.onerror = null
      window.speechSynthesis.cancel()
      utterance = undefined
    }
    if (objectUrl) URL.revokeObjectURL(objectUrl)
    objectUrl = undefined
    speaking.value = false
    failed.value = false
  }

  async function play(text: string, language: Language, turkishAudio: TurkishAudio) {
    stop()
    const controller = new AbortController()
    current = controller
    speaking.value = true
    function finish(error = false) {
      if (current !== controller) return
      stop()
      failed.value = error
    }
    try {
      if (language === 'en') {
        utterance = new SpeechSynthesisUtterance(text)
        utterance.lang = 'en-GB'
        utterance.onend = () => finish()
        utterance.onerror = () => finish(true)
        window.speechSynthesis.speak(utterance)
        return
      }
      const source = await turkishAudio(controller.signal)
      if (controller.signal.aborted) return
      const url = typeof source === 'string' ? source : URL.createObjectURL(source)
      if (typeof source !== 'string') objectUrl = url
      player = new Audio(url)
      player.onended = () => finish()
      player.onerror = () => finish(true)
      await player.play()
    } catch {
      finish(true)
    }
  }
  onBeforeUnmount(stop)
  return { speaking, failed, play, stop }
}

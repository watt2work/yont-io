import './overlay-scrollbar.css'

const FINE_POINTER = '(hover: hover) and (pointer: fine)'
const HIDE_MS = 1200
const EDGE = 28
const MIN_THUMB = 36

/** Kök kaydırma için süzülen tutamak. Yerel kaydırma korunur; yalnız görsel tutamak çizilir. Kaldırma işlevini döndürür. */
export function installOverlayScrollbar(): () => void {
  const mq = window.matchMedia(FINE_POINTER)
  const root = document.documentElement
  const track = document.createElement('div')
  track.className = 'overlay-scroll'
  track.setAttribute('aria-hidden', 'true')
  const thumb = document.createElement('div')
  thumb.className = 'overlay-scroll__thumb'
  track.appendChild(thumb)
  document.body.appendChild(track)

  let hideTimer = 0
  let raf = 0
  let dragging = false
  let dragOffset = 0
  let thumbH = 0
  let maxScroll = 0
  let maxTop = 0

  const scrollLocked = () =>
    getComputedStyle(root).overflowY === 'hidden' || getComputedStyle(document.body).overflowY === 'hidden'

  function measure() {
    const vh = window.innerHeight
    const total = root.scrollHeight
    maxScroll = Math.max(0, total - vh)
    if (!mq.matches || maxScroll < 1 || scrollLocked()) {
      track.classList.remove('is-active', 'is-visible')
      return false
    }
    track.classList.add('is-active')
    thumbH = Math.max(MIN_THUMB, Math.round((vh * vh) / total))
    maxTop = vh - thumbH
    thumb.style.height = `${thumbH}px`
    return true
  }

  function place() {
    raf = 0
    if (!measure()) return
    const y = window.scrollY || root.scrollTop || 0
    const top = Math.min(maxTop, Math.max(0, (y / maxScroll) * maxTop))
    thumb.style.transform = `translate3d(0,${top.toFixed(1)}px,0)`
  }
  const schedule = () => {
    if (!raf) raf = requestAnimationFrame(place)
  }

  function hide() {
    if (!dragging) track.classList.remove('is-visible')
  }
  function show() {
    if (!track.classList.contains('is-active')) return
    track.classList.add('is-visible')
    clearTimeout(hideTimer)
    if (!dragging) hideTimer = window.setTimeout(hide, HIDE_MS)
  }
  const onScroll = () => {
    schedule()
    show()
  }
  const onMouseMove = (e: MouseEvent) => {
    if (e.clientX >= window.innerWidth - EDGE) {
      schedule()
      show()
    }
  }

  function scrollToThumbTop(top: number) {
    const ratio = maxTop ? Math.min(1, Math.max(0, top / maxTop)) : 0
    root.style.scrollBehavior = 'auto'
    window.scrollTo(0, ratio * maxScroll)
    root.style.scrollBehavior = ''
  }
  function endDrag(e: PointerEvent) {
    if (!dragging) return
    dragging = false
    track.classList.remove('is-dragging')
    if (thumb.hasPointerCapture(e.pointerId)) thumb.releasePointerCapture(e.pointerId)
    show()
  }
  const onThumbDown = (e: PointerEvent) => {
    if (e.button !== 0) return
    dragging = true
    dragOffset = e.clientY - thumb.getBoundingClientRect().top
    thumb.setPointerCapture(e.pointerId)
    track.classList.add('is-dragging')
    clearTimeout(hideTimer)
    e.preventDefault()
    e.stopPropagation()
  }
  const onThumbMove = (e: PointerEvent) => {
    if (dragging) scrollToThumbTop(e.clientY - dragOffset)
  }
  const onTrackDown = (e: PointerEvent) => {
    if (e.target !== track || e.button !== 0) return
    scrollToThumbTop(e.clientY - thumbH / 2)
    e.preventDefault()
  }

  window.addEventListener('scroll', onScroll, { passive: true })
  window.addEventListener('resize', schedule, { passive: true })
  document.addEventListener('mousemove', onMouseMove, { passive: true })
  thumb.addEventListener('pointerdown', onThumbDown)
  thumb.addEventListener('pointermove', onThumbMove)
  thumb.addEventListener('pointerup', endDrag)
  thumb.addEventListener('pointercancel', endDrag)
  track.addEventListener('pointerdown', onTrackDown)
  mq.addEventListener('change', schedule)
  // Sayfa yüksekliği değişince (yönlendirme, veri yüklenmesi) tutamağı yeniden ölç.
  const ro = new ResizeObserver(schedule)
  ro.observe(root)
  ro.observe(document.body)
  schedule()

  return () => {
    window.removeEventListener('scroll', onScroll)
    window.removeEventListener('resize', schedule)
    document.removeEventListener('mousemove', onMouseMove)
    mq.removeEventListener('change', schedule)
    ro.disconnect()
    clearTimeout(hideTimer)
    cancelAnimationFrame(raf)
    track.remove()
  }
}

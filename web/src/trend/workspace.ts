import {
  computed,
  inject,
  onBeforeUnmount,
  onMounted,
  provide,
  reactive,
  ref,
  watch,
  type InjectionKey,
} from 'vue'
import { chartSeries, describeError, identity, request, type Alarm, type Scope } from '../api'
import { useLoad } from '../context'
import {
  applyFilters,
  buildTraces,
  fingerprint,
  filterPeriods,
  maskTraces,
  inPeriod,
  rawTraces,
  similar,
} from './analysis'
import {
  clone,
  colors,
  iso,
  itemsOf,
  newView,
  periodKey,
  span,
  type EventMark,
  type Item,
  type Match,
  type Overlay,
  type Payload,
  type Period,
  type Tool,
  type View,
} from './model'
import { timeLabel, tr } from './format'

type Options = {
  series?: { name: string; source: string }[]
  signal: string
  source?: string
  start?: string
  end?: string
  known?: string
  history: boolean
}
const latestLimit = 2000,
  rangeLimit = 10000
function makeWorkspace(scope: Scope, options: Options) {
  const initialSignals = options.series?.length
    ? [...new Set(options.series.map((t) => t.name))]
    : [options.signal]
  const view = ref(newView(initialSignals)),
    tool = ref<Tool | null>(window.matchMedia('(max-width:760px)').matches ? null : 'tags'),
    browse = ref(false)
  const opened = ref<Item<View>>(),
    baseline = ref(''),
    loadedSearch = ref<Item<Extract<Payload, { kind: 'search' }>>>()
  const notice = ref(''),
    failure = ref(''),
    busy = ref(false),
    selection = ref<Period | null>(null)
  const recent = ref<string[]>([]),
    undo = reactive<Period[]>([])
  const wanted = new Map<string, string | undefined>(initialSignals.map((name) => [name, options.source]))
  const linkedSources = ref(
    new Map(
      initialSignals.map((name) => [
        name,
        options.series?.filter((s) => s.name === name).map((s) => s.source) || [],
      ]),
    ),
  )
  const routeTime = ref(true)
  Object.assign(view.value, {
    source: options.source || null,
    known: options.known || null,
    history: options.history,
  })
  const queries = new URLSearchParams(scope).toString()
  const lifetime = new AbortController()
  onBeforeUnmount(() => lifetime.abort())
  if (options.start && options.end && Date.parse(options.start) < Date.parse(options.end))
    view.value.context = { start: Date.parse(options.start), end: Date.parse(options.end) }
  const library = useLoad((signal) =>
    request<{ items: Item[] }>('/trend/items?' + queries, 'GET', undefined, signal, scope.site_id),
  )
  const items = computed(() => library.data.value?.items || [])
  const definitions = computed(() => itemsOf(items.value, 'tag'))
  const alarmData = useLoad((signal) =>
    request<{ events: Alarm[] }>('/events?' + queries, 'GET', undefined, signal, scope.site_id),
  )
  const events = computed<EventMark[]>(() =>
    [
      ...itemsOf(items.value, 'context').map((i) => ({
        id: i.id,
        title: i.name,
        detail: i.payload.note,
        tag: i.payload.tag,
        category: i.payload.category,
        start: i.payload.start,
        end: i.payload.end,
      })),
      ...(alarmData.data.value?.events || []).flatMap((alarm) => {
        const start = Date.parse(alarm.opened_at)
        if (!Number.isFinite(start)) return []
        const end = typeof alarm.closed_at === 'string' ? Date.parse(alarm.closed_at) : Date.now()
        return [
          {
            id: alarm.alarm_id,
            title: alarm.signal,
            detail: alarm.state,
            tag: alarm.signal,
            category: 'alarm',
            start,
            end: Number.isFinite(end) ? Math.max(start, end) : start,
          },
        ]
      }),
    ].sort((a, b) => b.start - a.start),
  )
  async function fetchWindow(
    signals: string[],
    start: string | undefined,
    end: string | undefined,
    signal: AbortSignal,
  ) {
    const limit = start && end ? rangeLimit : latestLimit
    const queries = signals.flatMap((name) => {
      const sources = linkedSources.value.get(name)
      return sources?.length
        ? sources.map((source) => ({ name, source }))
        : [{ name, source: view.value.source || undefined }]
    })
    const loaded = await Promise.all(
      queries.map(async ({ name, source }) => {
        const r = await chartSeries(
          {
            ...scope,
            signal: name,
            source,
            start,
            end,
            known_at: view.value.known || undefined,
            history: !!view.value.history,
            order: 'desc',
            limit,
          },
          signal,
        )
        return { traces: rawTraces(name, r.samples), limited: !!r.truncated }
      }),
    )
    return { traces: loaded.flatMap((l) => l.traces), limited: loaded.some((l) => l.limited), limit }
  }
  const base = useLoad((signal) => {
    const p = view.value.context
    return fetchWindow(
      [...view.value.signals],
      p ? iso(p.start) : routeTime.value ? options.start : undefined,
      p ? iso(p.end + 1) : routeTime.value ? options.end : undefined,
      signal,
    )
  })
  function activate(id: string) {
    const visited = new Set<string>()
    function resolveInputs(key: string) {
      if (visited.has(key)) return
      visited.add(key)
      const def = definitions.value.find((d) => d.id === key)
      if (def) {
        def.payload.inputs.forEach(resolveInputs)
        return
      }
      if (!key.startsWith('[')) return
      try {
        const [name] = JSON.parse(key)
        if (typeof name === 'string' && !view.value.signals.includes(name) && view.value.signals.length < 100)
          view.value.signals.push(name)
      } catch {
        /* A removed definition has no historian input. */
      }
    }
    resolveInputs(id)
    const existing = view.value.tags.find((t) => t.id === id)
    if (existing) existing.visible = true
    else if (view.value.tags.length < 100)
      view.value.tags.push({
        id,
        color: colors[view.value.tags.length % colors.length],
        visible: true,
        min: null,
        max: null,
      })
    recent.value = [id, ...recent.value.filter((key) => key !== id)].slice(0, 8)
  }
  watch(
    () => base.data.value,
    (data) => {
      if (!data) return
      for (const trace of data.traces)
        if (wanted.has(trace.name) && (!wanted.get(trace.name) || wanted.get(trace.name) === trace.source))
          activate(trace.id)
      for (const trace of data.traces) wanted.delete(trace.name)
    },
    { flush: 'sync' },
  )
  function loadSignal(name: string, source?: string) {
    const linked = linkedSources.value.get(name)
    if (linked?.length && (!source || !linked.includes(source))) {
      linkedSources.value.delete(name)
      wanted.set(name, source)
    }
    if (view.value.source && (!source || source !== view.value.source)) {
      view.value.source = null
      wanted.set(name, source)
    }
    if (view.value.signals.includes(name)) {
      base.data.value?.traces
        .filter((t) => t.name === name && (!source || source === t.source))
        .forEach((t) => { activate(t.id) })
    } else if (view.value.signals.length < 100) {
      wanted.set(name, source)
      view.value.signals.push(name)
    }
  }
  const allTraces = computed(() =>
    buildTraces(base.data.value?.traces || [], definitions.value, view.value.context || undefined),
  )
  const context = computed<Period>(() => {
    if (view.value.context) return view.value.context
    const active = new Set(view.value.tags.map((t) => t.id))
    const traces = allTraces.value.filter((t) => active.has(t.id) && t.points.length)
    if (!traces.length) return { start: 0, end: 1 }
    const start = Math.min(...traces.map((t) => t.points[0].t)),
      end = Math.max(...traces.map((t) => t.points.at(-1)!.t))
    return { start, end: Math.max(start + 1, end) }
  })
  const hasTimeline = computed(
    () =>
      !!view.value.context ||
      allTraces.value.some((t) => view.value.tags.some((s) => s.id === t.id) && t.points.length),
  )
  const focus = computed<Period>(() => {
    const p = context.value
    if (view.value.focus) return view.value.focus
    const first = allTraces.value.find((t) => view.value.tags.some((s) => s.id === t.id) && t.points.length >= 16)
    return first && !options.start
      ? { start: Math.max(p.start, first.points[Math.floor(first.points.length * 0.7)].t), end: p.end }
      : p
  })
  function setFocus(p: Period, remember = true) {
    const bounds = context.value
    const next = {
      start: Math.max(bounds.start, Math.min(p.start, p.end)),
      end: Math.min(bounds.end, Math.max(p.start, p.end)),
    }
    if (next.end <= next.start) return
    if (remember) {
      undo.push({ ...focus.value })
      if (undo.length > 30) undo.shift()
    }
    view.value.focus = next
    selection.value = null
    view.value.live = false
  }
  function zoom(factor: number, shift = 0) {
    const p = focus.value,
      whole = context.value,
      width = Math.min(span(whole), Math.max(1, Math.round(span(p) * factor)))
    const start = Math.max(
      whole.start,
      Math.min(whole.end - width, Math.round((p.start + p.end - width) / 2 + shift * span(p))),
    )
    setFocus({ start, end: start + width })
  }
  function setContext(p: Period | null) {
    routeTime.value = false
    view.value.context = p
    view.value.focus = null
    view.value.live = false
    selection.value = null
    undo.length = 0
    if (!p) base.refresh()
  }
  function toggleLive() {
    if (view.value.live) {
      view.value.live = false
      return
    }
    routeTime.value = false
    view.value.context = null
    view.value.focus = null
    view.value.known = null
    view.value.history = false
    view.value.live = true
    selection.value = null
    base.refresh()
    alarmData.refresh()
  }
  const liveTick = () => {
    if (!view.value.live || document.hidden) return
    if (!base.loading.value) base.refresh()
    if (!alarmData.loading.value) alarmData.refresh()
  }
  let poll: number
  onMounted(() => {
    poll = window.setInterval(liveTick, 15000)
    document.addEventListener('visibilitychange', liveTick)
  })
  onBeforeUnmount(() => {
    window.clearInterval(poll)
    document.removeEventListener('visibilitychange', liveTick)
  })
  const filters = computed(() =>
    itemsOf(items.value, 'filter')
      .filter((i) => view.value.filters.includes(i.id))
      .map((i) => i.payload),
  )
  const allowed = computed(() =>
    filterPeriods(allTraces.value, filters.value, events.value, context.value, focus.value),
  )
  const filtered = computed(() =>
    filters.value.length ? maskTraces(allTraces.value, allowed.value) : allTraces.value,
  )
  const searchEvents = computed(() =>
    filters.value.length
      ? events.value.flatMap((e) =>
          allowed.value.flatMap((p) => {
            const start = Math.max(e.start, p.start),
              end = Math.min(e.end, p.end)
            return start <= end ? [{ ...e, start, end }] : []
          }),
        )
      : events.value,
  )
  const visible = computed(() =>
    view.value.tags.flatMap((tag) => {
      const trace = filtered.value.find((t) => t.id === tag.id)
      return trace && tag.visible ? [trace] : []
    }),
  )
  const prints = computed(() =>
    itemsOf(items.value, 'fingerprint').filter((i) => view.value.fingerprints.includes(i.id)),
  )
  const extraPeriods = computed(() => {
    const required = [...view.value.layers, ...prints.value.flatMap((i) => i.payload.periods)]
    return [
      ...new Map(
        required
          .filter((p) => p.start < context.value.start || p.end > context.value.end || base.data.value?.limited)
          .map((p) => [periodKey(p), p]),
      ).values(),
    ]
  })
  const extra = useLoad(async (signal) => {
    const signals = [...view.value.signals],
      periods = extraPeriods.value
    const windows = await Promise.all(
      periods.map(async (p) => ({
        key: periodKey(p),
        ...(await fetchWindow(signals, iso(p.start), iso(p.end + 1), signal)),
      })),
    )
    return Object.fromEntries(windows.map((w) => [w.key, w]))
  })
  function history(p: Period) {
    const key = periodKey(p),
      window = extra.data.value?.[key]
    if (!extraPeriods.value.some((range) => periodKey(range) === key)) return filtered.value
    if (!window) return []
    return applyFilters(
      buildTraces(window.traces, definitions.value, p),
      filters.value,
      events.value,
      p,
      focus.value,
    )
  }
  const bands = computed(() => prints.value.flatMap((i) => fingerprint(i, focus.value, history)))
  const matches = computed(() => {
    const cfg = view.value.prediction
    if (!cfg.enabled || !cfg.tags.length) return []
    const inputs = cfg.tags.flatMap((id) => filtered.value.filter((t) => t.id === id))
    return inputs.length === cfg.tags.length
      ? similar(
          inputs,
          focus.value,
          context.value,
          cfg.score,
          cfg.count,
          cfg.shape,
          Math.max(1, span(focus.value) / 4),
        )
      : []
  })
  const overlays = computed<Overlay[]>(() => {
    const focusStart = focus.value.start
    const windows = [
      ...view.value.layers
        .filter((l) => l.visible)
        .map((l) => ({ id: l.id, name: l.name, period: l, predictive: false })),
      ...matches.value.map((m, i) => ({
        id: 'predict-' + i,
        name: Math.round(m.score!) + '% · ' + timeLabel(m.start),
        period: m,
        predictive: true,
      })),
    ]
    return windows.flatMap((w) => {
      const range = {
          start: w.period.start,
          end: w.period.end + (w.predictive ? Math.ceil(span(focus.value) / 4) : 0),
        },
        offset = focusStart - range.start
      const data = w.predictive ? filtered.value : history(w.period)
      return visible.value.flatMap((t) => {
        const s = data.find((series) => series.id === t.id)
        return s
          ? [
              {
                id: w.id,
                tag: t.id,
                name: w.name,
                predictive: w.predictive,
                cadence: s.cadence,
                points: inPeriod(s, range).map((p) => ({ ...p, t: p.t + offset })),
              },
            ]
          : []
      })
    })
  })
  function addLayer(p: Period, name?: string) {
    if (view.value.layers.length >= 10 || !Number.isFinite(p.start + p.end)) return false
    const end = p.end > p.start ? p.end : p.start + Math.max(1, span(focus.value))
    view.value.layers.push({
      id: crypto.randomUUID(),
      name: name || timeLabel(p.start),
      start: p.start,
      end,
      visible: true,
    })
    return true
  }
  function reveal(p: Match) {
    const width = Math.max(span(p), Math.min(span(focus.value), Math.max(1, span(context.value) / 20)))
    const next =
      span(p) > 0 ? { start: p.start, end: p.end } : { start: p.start - width / 2, end: p.start + width / 2 }
    if (next.start < context.value.start || next.end > context.value.end) {
      setContext({ start: Math.floor(next.start), end: Math.ceil(next.end) })
      return
    }
    setFocus({ start: Math.floor(next.start), end: Math.ceil(next.end) })
  }
  async function save(name: string, payload: Payload, shared = false, prior?: Item) {
    if (busy.value || !name.trim()) return
    busy.value = true
    failure.value = ''
    notice.value = ''
    const id = prior ? '/' + prior.id : '',
      rev = prior ? '&revision=' + prior.revision : ''
    try {
      const item = await request<Item>(
        '/trend/items' + id + '?' + queries + rev,
        prior ? 'PUT' : 'POST',
        { name: name.trim(), shared, payload: clone(payload) },
        lifetime.signal,
        scope.site_id,
      )
      if (lifetime.signal.aborted) return
      if (library.data.value)
        library.data.value = { items: [item, ...items.value.filter((i) => i.id !== item.id)] }
      else library.refresh()
      notice.value = tr('Saved', 'Kaydedildi') + ' · ' + item.name
      return item
    } catch (e) {
      if (!lifetime.signal.aborted) {
        failure.value = describeError(e)
        library.refresh()
      }
    } finally {
      busy.value = false
    }
  }
  async function remove(item: Item) {
    if (busy.value) return
    busy.value = true
    failure.value = ''
    try {
      await request(
        '/trend/items/' + item.id + '?' + queries + '&revision=' + item.revision,
        'DELETE',
        undefined,
        lifetime.signal,
        scope.site_id,
      )
      if (lifetime.signal.aborted) return
      if (library.data.value) library.data.value = { items: items.value.filter((i) => i.id !== item.id) }
      view.value.tags = view.value.tags.filter((t) => t.id !== item.id)
      view.value.filters = view.value.filters.filter((i) => i !== item.id)
      view.value.fingerprints = view.value.fingerprints.filter((i) => i !== item.id)
      if (opened.value?.id === item.id) {
        opened.value = undefined
        baseline.value = ''
      }
      notice.value = tr('Deleted', 'Silindi') + ' · ' + item.name
    } catch (e) {
      if (!lifetime.signal.aborted) {
        failure.value = describeError(e)
        library.refresh()
      }
    } finally {
      busy.value = false
    }
  }
  function openView(item?: Item<View>) {
    wanted.clear()
    linkedSources.value.clear()
    routeTime.value = false
    undo.length = 0
    selection.value = null
    opened.value = item
    loadedSearch.value = undefined
    view.value = item ? clone(item.payload) : newView([])
    baseline.value = item ? JSON.stringify(view.value) : ''
  }
  async function saveView(name: string, shared: boolean, overwrite: boolean) {
    const state = clone(view.value)
    if (!state.live && hasTimeline.value) {
      state.focus = { ...focus.value }
      state.context = { ...context.value }
    }
    const result = await save(name, state, shared, overwrite ? opened.value : undefined)
    if (result) {
      opened.value = result as Item<View>
      baseline.value = JSON.stringify(view.value)
    }
    return result
  }
  function pin(t: number) {
    const marks = view.value.markers
    view.value.markers = marks.includes(t) ? marks.filter((x) => x !== t) : [...marks.slice(-7), Math.round(t)]
  }
  function selectTool(key: Tool) {
    tool.value = key
    browse.value = false
    notice.value = ''
  }
  const maskedEvents = computed(() =>
    searchEvents.value.filter((e) => e.end >= focus.value.start && e.start <= focus.value.end),
  )
  const truncated = computed(() =>
    [
      ...new Set(
        [base.data.value, ...Object.values(extra.data.value || {})].filter((w) => w?.limited).map((w) => w!.limit),
      ),
    ].sort((a, b) => a - b),
  )
  return reactive({
    scope,
    view,
    tool,
    browse,
    selection,
    recent,
    opened,
    loadedSearch,
    items,
    events,
    searchEvents,
    allowed,
    maskedEvents,
    definitions,
    allTraces,
    filtered,
    visible,
    libraryReady: computed(() => !!library.data.value),
    context,
    focus,
    hasTimeline,
    overlays,
    bands,
    matches,
    filters,
    notice,
    failure,
    busy,
    truncated,
    loading: base.loading,
    loadingLayers: extra.loading,
    error: base.error,
    layerError: extra.error,
    libraryError: library.error,
    eventsError: alarmData.error,
    dirty: computed(() => !!opened.value && JSON.stringify(view.value) !== baseline.value),
    owner: computed(() => identity.value?.subject),
    selectionPeriod: computed(() => selection.value || focus.value),
    focusEvents: maskedEvents,
    activate,
    loadSignal,
    selectTool,
    setFocus,
    setContext,
    toggleLive,
    zoom,
    previous: () => {
      const p = undo.pop()
      if (p) setFocus(p, false)
    },
    addLayer,
    reveal,
    save,
    remove,
    openView,
    saveView,
    pin,
    history,
    refresh: () => {
      base.refresh()
      extra.refresh()
      library.refresh()
      alarmData.refresh()
    },
    undoAvailable: computed(() => undo.length > 0),
  })
}
type Workspace = ReturnType<typeof makeWorkspace>
const key: InjectionKey<Workspace> = Symbol('trend-workspace')
export function provideWorkspace(scope: Scope, options: Options) {
  const ws = makeWorkspace(scope, options)
  provide(key, ws)
  return ws
}
export function useWorkspace() {
  return inject(key)!
}

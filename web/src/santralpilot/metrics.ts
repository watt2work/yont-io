import { locale } from '../preferences'
import type { Journey } from './journey'

export type Kind = 'trial' | 'benchmark' | 'detector' | 'train'
export type Reading = { id: string; signal: string; value: number; unit: string; time: number; quality?:string; revision?:number; calibration_revision?:number|null }
type Scores = { recall: number | null; false_alarms_per_equipment_day: number; median_delay_s: number | null }
export type Result = {
  queue?: string; model_queue?: string; measurement_checks?: {kind: string}[]; sources?: string[]
  tasks?: number; totals?: {v2_queue_pass: number; checks_pass: number}
  steps?: number; changed_tensors?: number; adapter_sha256?: string
  metrics?: {kmeans_regime_ARI: number; kmeans_seed_stability_ARI: number; rolling_median_MAD: Scores; yont_io_PCA: Scores}
}
export type Run = {
  id: string; kind: Kind; language: string; worker: string; state: string
  created_at: string; started_at?: string | null; updated_at: string
  timing?: Partial<Record<'host_ms'|'tool_ms'|'first_output_ms'|'model_ms'|'prompt_ms'|'decode_ms'|'output_tokens'|'design_ms'|'replay_ms'|'train_ms',number>> | null
  voice_report?: { en: string; tr: string } | null
  result: Result | null; error: string | null; readings?: Reading[]; reviewed_queue?: string | null; journey?: Journey|null
}
export function bearingFacts(readings:Reading[]) {
  const pads=readings.filter(r=>r.signal==='pad_c'&&r.unit==='°C').sort((a,b)=>a.time-b.time)
  const first=pads[0], last=pads.at(-1)
  if(!first||!last)return null
  const peer=readings.find(r=>r.signal==='peer_c'&&r.unit==='°C'&&r.time===last.time)
  return {first,last,peer,span:last.time-first.time}
}
const computerRoles:Readonly<Record<string,string>>={'training-gpu':'Local Training Computer','inference-mac':'Local Inference Computer'}
export function computerLabel(name:string) {
  return Object.hasOwn(computerRoles,name) ? computerRoles[name]+' ('+name+')' : name
}
export type Worker = {name: string; online: boolean; seen_at: string}
export const queues: Record<string,string> = {engineering:'Mühendislik incelemesi',instrumentation:'Ölçü ve kontrol',shift_lead:'Vardiya sorumlusu',routine:'Rutin inceleme'}
export function number(value: number | null | undefined, digits=2) {
  return value == null || !Number.isFinite(value) ? '—' : value.toLocaleString(locale.value,{maximumFractionDigits:digits})
}
export function duration(ms: number | null | undefined) {
  if (ms == null || !Number.isFinite(ms) || ms < 0) return '—'
  return ms < 1000 ? number(ms,0)+' ms' : number(ms/1000,2)+' s'
}
export function times(run: Run, now: string) {
  const active = run.state === 'queued' || run.state === 'running'
  const end = Date.parse(active ? now : run.updated_at), created = Date.parse(run.created_at)
  const started = run.started_at ? Date.parse(run.started_at) : null
  return {total:end-created, wait:started==null ? (run.state==='queued' ? end-created : null) : started-created,
    execution:started==null ? null : end-started}
}
export type Sample = {worker:string; at:string; ram_used:number; ram_total:number; gpu_used?:number;
  gpu_total?:number; cpu_pct?:number; gpu_pct?:number; swap_used?:number; load_1m?:number}
export type SeriesKey = 'ram'|'graphics'|'util'
export function percent(s:Sample, key:SeriesKey) {
  if(key==='ram') return 100*s.ram_used/s.ram_total
  if(key==='util') return s.gpu_pct
  const total=s.worker==='inference-mac' ? s.ram_total : s.gpu_total
  return s.gpu_used==null || !total ? undefined : 100*s.gpu_used/total
}
export function gib(bytes:number|undefined) { return bytes==null ? '—' : number(bytes/2**30,2)+' GiB' }

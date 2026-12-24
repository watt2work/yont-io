import { locale } from '../preferences'
const computerRoles:Readonly<Record<string,string>>={'training-gpu':'Local Training Computer','inference-mac':'Local Inference Computer'}
export function computerLabel(name:string) {
  return Object.hasOwn(computerRoles,name) ? computerRoles[name]+' ('+name+')' : name
}
export type Worker = {name: string; online: boolean; seen_at: string}
export function number(value: number | null | undefined, digits=2) {
  return value == null || !Number.isFinite(value) ? '—' : value.toLocaleString(locale.value,{maximumFractionDigits:digits})
}
export function duration(ms: number | null | undefined) {
  if (ms == null || !Number.isFinite(ms) || ms < 0) return '—'
  return ms < 1000 ? number(ms,0)+' ms' : number(ms/1000,2)+' s'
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

<script setup lang="ts">
import { t } from '../i18n'
import { computed } from 'vue'
import { accountName, roleLabel, usageModuleLabel } from '../navigation'
import { number, utc } from '../api'
import { Badge, EmptyState } from '../ui'
const props = defineProps<{ rows?: Record<string, unknown>[]; label: string; fields?: string[] }>()
const fields = computed(() => props.fields ?? [...new Set(props.rows?.flatMap(row => Object.keys(row)) || [])].filter(key => !['site_id','id','key','url'].includes(key)))
const labels: Record<string,string> = {
  effective_roles: 'Etkin yetkiler',
  id: 'Kimlik', revision: 'Revizyon', version: 'Sürüm', configured: 'Yapılandırılmış', license: 'Lisans', runner: 'Çalıştırıcı',
  equipment_id: 'Ekipman', feature_id: 'Özellik kimliği', window_start: 'Pencere başlangıcı (UTC)', input_digest: 'Girdi özeti',
  outputs: 'Çıktılar', wave_id: 'Dalga kimliği', model_id: 'Model kimliği', method: 'Yöntem', feature_version: 'Özellik sürümü',
  metrics: 'Ölçütler', state: 'Durum', trained_by: 'Eğiten', created_at: 'Oluşturma (UTC)', approvals: 'Onaylar',
  policy: 'Politika', last_window: 'Son pencere (UTC)', alarm_id: 'Alarm kimliği', score_id: 'Skor kimliği', value: 'Değer',
  evidence: 'Kanıt', mode: 'Kip', sha256: 'SHA-256',
  check_id: 'Denetim kimliği', range_start: 'Aralık başlangıcı (UTC)', range_end: 'Aralık bitişi (UTC)',
  expected_digest: 'Beklenen özet', actual_digest: 'Alınan özet', verified: 'Doğrulandı',
  target: 'İzlenen hedef', reading: 'Değer', observed_at: 'Ölçüm zamanı (UTC)',
  generation: 'Nesil', operation: 'İşlem', actor: 'Yapan', reason: 'Gerekçe', changed_at: 'Zaman (UTC)',
  prior_digest: 'Önceki özet', active_digest: 'Etkin özet', execution: 'Yürütme', startup_seconds: 'Başlangıç (s)', elapsed_seconds: 'Süre (s)',
  subject: 'Kimlik', display_name: 'Görünen ad', roles: 'Roller', active: 'Etkin', equipment: 'Ekipman kapsamı', equipment_ids: 'Ekipman kapsamı', cn: 'Sertifika kimliği',
  source: 'Kaynak', source_id: 'Kaynak', module: 'Modül', actions: 'İşlem sayısı', users: 'Kullanıcı', tool: 'Araç', task: 'Görev',
  branch: 'Dal', change_ref: 'Değişiklik', status: 'Durum', owner: 'Sahibi', currency: 'Para birimi', cost: 'Maliyet', cost_source: 'Maliyet kaynağı',
  expires_on: 'Bitiş', provider: 'Sağlayıcı', started_at: 'Başlangıç (UTC)', finished_at: 'Bitiş (UTC)',
  epoch: 'Kaynak dönemi', records: 'Kayıt sayısı', last_received: 'Son alım (UTC)', count: 'Sayı', checked_at: 'Son denetim (UTC)',
  start: 'Başlangıç', end: 'Bitiş', status_reason: 'Açıklama', expected_count: 'Beklenen', actual_count: 'Alınan',
}
const states: Record<string, string> = {
  active: 'Etkin', shadow: 'Gölge', retired: 'Kullanımdan kaldırıldı', started: 'Başladı',
  completed: 'Tamamlandı', failed: 'Başarısız', apply: 'Uygula', rollback: 'Geri al',
}
const chipKeys = ['roles', 'effective_roles', 'equipment', 'equipment_ids']
const chips = (value: unknown) => Array.isArray(value) && value.length > 0
  && value.every(entry => typeof entry === 'string') && value.length <= 12
function chipText(key: string, entry: unknown) {
  return key === 'roles' || key === 'effective_roles' ? roleLabel(String(entry)) : String(entry)
}
function display(row: Record<string, unknown>, key: string): string {
  const value = row[key]
  if (value === null && key === 'equipment_ids') return t('Atanmamış')
  if (value == null) return key === 'cost' ? t('Bilinmiyor') : key === 'equipment' && value === null ? t('Tüm ekipman') : '—'
  if (typeof value === 'boolean') return t(value ? 'Evet' : 'Hayır')
  if (typeof value === 'number') return number(value, 12)
  if (Array.isArray(value)) {
    if (key === 'roles' || key === 'effective_roles') return value.map(role => roleLabel(String(role))).join(', ') || '—'
    if (key === 'approvals') return value.map(row => roleLabel(row.role) + ' · ' + row.subject).join(', ') || '—'
    return value.length ? value.join(', ') : '—'
  }
  if (typeof value === 'object') return JSON.stringify(value)
  if (typeof value === 'string') {
    if (/^\d{4}-\d{2}-\d{2}T/.test(value)) return utc(value)
    if (key === 'display_name' && typeof row.subject === 'string') return accountName(row.subject, value)
    if (key === 'module') return usageModuleLabel(value)
    if (key === 'target' && value.startsWith('Bekleyen ölçümler · ')) {
      return t('Bekleyen ölçümler · {source}', { source: value.slice('Bekleyen ölçümler · '.length) })
    }
    if (['target', 'status', 'state', 'mode', 'operation'].includes(key)) {
      return t(states[value] || value)
    }
  }
  return String(value)
}
</script>
<template>
  <div v-if="rows?.length" class="table-wrap" role="region" tabindex="0" :aria-label="label">
    <table>
      <thead><tr><th v-for="key in fields" :key="key" scope="col">{{ t(labels[key] || key.replaceAll('_',' ')) }}</th><th v-if="$slots.action" scope="col" class="adm-actions">{{ t('İşlem') }}</th></tr></thead>
      <tbody><tr v-for="(item,index) in rows" :key="String(item.id || item.subject || item.source_id || index) + '-' + index">
        <td v-for="key in fields" :key="key"><Badge v-if="typeof item[key] === 'boolean'" :variant="item[key] ? 'success' : 'default'">{{ display(item, key) }}</Badge><span v-else-if="chips(item[key])" class="adm-chips"><Badge v-for="(entry, n) in (item[key] as unknown[])" :key="n">{{ chipText(key, entry) }}</Badge></span><template v-else>{{ display(item, key) }}</template></td><td v-if="$slots.action" class="adm-actions"><slot name="action" :item="item" /></td>
      </tr></tbody>
    </table>
  </div>
  <EmptyState v-else>{{ t('Görüntülenecek kayıt yok.') }}</EmptyState>
</template>
<style scoped>td { overflow-wrap: anywhere; max-width: 240px; } td:last-child { min-width: 70px; }</style>

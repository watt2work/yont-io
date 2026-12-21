<script setup lang="ts">
import { t } from '../i18n'
import { computed, onBeforeUnmount, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { assetList, number, request, utc, type Alarm } from '../api'
import { useLoad } from '../context'
import { accountName, assetName, roleLabel, artifactStatus, feedbackStatus, signalLabel, usageModuleLabel } from '../navigation'
import type { AdminUsage } from '../adminOverview'
import type { PlatformSite } from '../platform'

const props = defineProps<{ site: PlatformSite; moduleId: string }>()
const route = useRoute()
type Row = { id: string; cells: string[]; query?: Record<string, string> }
type Listing = { columns: string[]; rows: Row[]; empty: string; caption?: string }
const listing = useLoad(async (signal): Promise<() => Listing> => {
  const { id: site } = props.site
  const get = <T,>(path: string, params: Record<string, string> = {}) =>
    request<T>(path + '?' + new URLSearchParams({ site_id: site, ...params }), 'GET', undefined, signal, site)
  switch (props.moduleId) {
    case 'atlas':
    case 'plants':
    case 'explorer': {
      const mode = props.moduleId
      const { assets } = await assetList(site, signal)
      const equipment = assets.filter(asset => asset.kind !== 'site')
      const types: Record<string, string> = { generator: 'Jeneratör', turbine: 'Türbin', panel: 'Pano' }
      return () => ({
        columns: ['Ekipman', mode === 'atlas' ? 'Koordinatlar' : mode === 'plants' ? 'Tür' : 'Sinyaller'],
        rows: equipment.map(asset => ({ id: asset.id, query: { equipment: asset.id }, cells: [assetName(asset),
          mode === 'atlas' ? (asset.latitude == null || asset.longitude == null ? t('Konum kaydı yok') : number(asset.latitude, 5) + '°, ' + number(asset.longitude, 5) + '°')
            : mode === 'plants' ? t(types[asset.kind] || asset.kind)
            : asset.signals?.filter((s): s is string => typeof s === 'string').map(signalLabel).join(', ') || '—'] })),
        empty: 'Erişilebilir ekipman yok.',
      })
    }
    case 'events': {
      const { events } = await get<{ events: Alarm[] }>('/events')
      return () => ({ columns: ['Alarm', 'Ekipman', 'Durum', 'Açılış (UTC)'], empty: 'Alarm kaydı yok.',
        rows: events.map(a => ({ id: a.alarm_id, query: { equipment: a.equipment_id, alarm: a.alarm_id },
          cells: [signalLabel(a.signal), a.equipment_id, a.state === 'open' ? t('Açık') : 'Normal', utc(a.opened_at)] })) })
    }
    case 'artifacts': {
      const { artifacts } = await get<{ artifacts: { id: string; title: string; version: string; status: string }[] }>('/artifacts')
      return () => ({ columns: ['Paket', 'Sürüm', 'Durum'], empty: 'Erişilebilir arayüz paketi yok.',
        rows: artifacts.map(a => ({ id: a.id, cells: [a.title, a.version, artifactStatus(a.status)] })) })
    }
    case 'feedback': {
      const { items } = await get<{ items: { id: string; title: string; status: string; created_at: string }[] }>('/feedback')
      return () => ({ columns: ['Kayıt', 'Durum', 'Oluşturma (UTC)'], empty: 'Geri bildirim kaydı yok.',
        rows: items.map(f => ({ id: f.id, cells: [f.title, feedbackStatus(f.status), utc(f.created_at)] })) })
    }
    case 'admin': {
      const tab = route.params.tab
      if (tab === 'access') {
        const { items } = await get<{ items: { subject: string; display_name: string; roles: string[]; active: boolean }[] }>('/admin/access')
        return () => ({ columns: ['Kullanıcı', 'Roller', 'Hesap'], empty: 'Kullanıcı kaydı yok.',
          rows: items.map(user => ({ id: user.subject, cells: [accountName(user.subject, user.display_name), user.roles.map(roleLabel).join(', '), user.active ? t('Etkin') : t('Devre dışı')] })) })
      }
      if (tab === 'portal') {
        const prefs = await get<{ display_name: string; language: string; timezone: string }>('/admin/portal')
        return () => ({ columns: ['Portal', 'Dil', 'Saat dilimi'], empty: '', rows: [{ id: site, cells: [prefs.display_name, prefs.language === 'tr' ? 'Türkçe' : 'English', prefs.timezone] }] })
      }
      if (tab === 'development') {
        const data = await get<{ items: unknown[]; seats: unknown[] }>('/admin/development')
        return () => ({ columns: ['Oturum kaydı', 'Koltuk tahsisi'], empty: '', rows: [{ id: site, cells: [number(data.items.length), number(data.seats.length)] }] })
      }
      if (tab === 'system') {
        const data = await get<{ storage: { postgres: string; database_bytes: number }; items: unknown[] }>('/admin/system')
        return () => ({ columns: ['PostgreSQL', 'Veritabanı boyutu', 'Kayıtlı kaynak'], empty: '',
          rows: [{ id: site, cells: [data.storage.postgres, number(data.storage.database_bytes / 1048576) + ' MiB', number(data.items.length)] }] })
      }
      const usage = await get<AdminUsage>('/admin/usage', { view: 'usage' })
      return () => ({ columns: ['Modül', 'İşlem sayısı', 'Kullanıcı'], empty: 'Son 7 günde kayıtlı işlem yok.',
        caption: t('Etkin kullanıcı · son 24 saat {daily} · son 7 gün {weekly}', { daily: number(usage.daily_active), weekly: number(usage.weekly_active) }),
        rows: usage.items.map(item => ({ id: item.module, cells: [usageModuleLabel(item.module), number(item.actions), number(item.users)] })) })
    }
    default: throw new Error('Unknown module')
  }
})
// Format the current snapshot on render so switching language preserves the loaded data.
const table = computed(() => listing.data.value?.())
let poll: number | undefined
onMounted(() => { if (props.moduleId === 'events') poll = window.setInterval(listing.refresh, 10000) })
onBeforeUnmount(() => window.clearInterval(poll))
</script>
<template>
  <p v-if="listing.error.value" class="notice error" role="alert">{{ t(listing.error.value) }} <button type="button" class="subtle" @click="listing.refresh">{{ t('Yeniden dene') }}</button></p>
  <p v-else-if="!table" role="status" class="empty">{{ t('Kayıtlar yükleniyor…') }}</p>
  <template v-else>
    <p v-if="table.caption" class="listing-caption">{{ table.caption }}</p>
    <div v-if="table.rows.length" class="table-wrap">
      <table :aria-label="t('{name} kayıtları', { name: site.name })">
        <thead><tr><th v-for="column in table.columns" :key="column" scope="col">{{ t(column) }}</th></tr></thead>
        <tbody><tr v-for="row in table.rows" :key="row.id">
          <td v-for="(cell, i) in row.cells" :key="i">
            <RouterLink v-if="i === 0 && row.query" :to="{ path: route.path, query: { site: site.id, ...row.query } }">{{ cell }}</RouterLink>
            <template v-else>{{ cell }}</template>
          </td>
        </tr></tbody>
      </table>
    </div>
    <p v-else class="empty">{{ t(table.empty) }}</p>
  </template>
</template>
<style scoped>
.listing-caption { padding: 12px 16px 0; color: var(--dim); font-size: var(--text-base); }
</style>

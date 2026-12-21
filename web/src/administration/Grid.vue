<script setup lang="ts">
import { Badge, EmptyState } from '../ui'
import { roleLabel } from '../navigation'
import { cell, heading, type Row } from './ui'
import { t } from '../i18n'
defineProps<{ rows: Row[]; fields: string[]; title: string; names?: Record<string, string> }>()
const statusKeys = ['status', 'state', 'scan']
const good = ['completed', 'delivered', 'clean', 'reachable']
const bad = ['failed', 'rejected', 'unreachable']
const pending = ['started', 'queued', 'sending', 'review', 'pending']
function tone(key: string, value: unknown) {
  if (typeof value === 'boolean') return value ? 'success' : 'default'
  if (!statusKeys.includes(key) || typeof value !== 'string') return undefined
  return good.includes(value) ? 'success' : bad.includes(value) ? 'danger' : pending.includes(value) ? 'warning' : undefined
}
</script>
<template>
  <div class="adm-table" tabindex="0" :aria-label="title">
    <table>
      <caption class="sr-only">
        {{
          title
        }}
      </caption>
      <thead>
        <tr>
          <th v-for="f in fields" :key="f" scope="col">{{ names?.[f] || heading(f) }}</th>
          <th v-if="$slots.action" scope="col" class="adm-actions">{{ t('İşlem') }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(row, i) in rows" :key="String(row.id ?? row.key ?? i)">
          <td v-for="f in fields" :key="f">
            <slot :name="f" :row="row" :value="row[f]"
              ><Badge v-if="tone(f, row[f])" :variant="tone(f, row[f])">{{ cell(f, row[f]) }}</Badge
              ><span v-else-if="Array.isArray(row[f]) && row[f].length" class="adm-chips"
                ><Badge v-for="(item, n) in row[f]" :key="n">{{ f === 'roles' || f === 'effective_roles' ? roleLabel(String(item)) : String(item) }}</Badge></span
              ><template v-else>{{ cell(f, row[f]) }}</template></slot
            >
          </td>
          <td v-if="$slots.action" class="adm-actions"><slot name="action" :row="row" /></td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="fields.length + ($slots.action ? 1 : 0)" class="adm-empty">
            <EmptyState class="py-4">{{ t('Bu seçim için kayıt yok.') }}</EmptyState>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

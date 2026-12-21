<script setup lang="ts">
import { BellRing, ChartNoAxesColumn, CheckCheck, ChevronLeft, ChevronRight, History, Inbox, MessageSquare, Star } from 'lucide-vue-next'
import { t } from '../i18n'
import { categoryLabel, format, label, rowKey, tr, type Category, type Column, type Row } from './model'

defineProps<{
  category: Category
  total: number
  group: Column | ''
  visible: Column[]
  grouped: Map<string, Row[]>
  rowCount: number
  latestKey: string
  highlightKey: string
  hasRuleFilter: boolean
  pending: Set<string>
  loading: boolean
  failureCount: number
  page: number
  pageTotal: number
  hasNext: boolean
  displayed: (row: Row, column: Column) => string
  actionable: (row: Row) => boolean | undefined
}>()
const limit = defineModel<number>('limit', { required: true })
const emit = defineEmits<{
  act: [row: Row, kind: 'favorite' | 'watch' | 'acknowledge']
  open: [row: Row, mode: 'analysis' | 'history' | 'comment']
  previous: []
  next: []
  log: [action: string, detail?: string]
}>()
function actionLabel(row: Row, kind: string) {
  return kind + ' · ' + format('event', row.event)
}
</script>
<template>
        <section class="ev-results panel" :aria-busy="loading" :aria-label="tr('Alarm list', 'Alarm listesi')">
          <div class="ev-results-head">
            <strong>{{ categoryLabel(category) }}</strong
            ><span>{{ total }}</span
            ><small v-if="group"
              >{{ tr('This page grouped by', 'Bu sayfada gruplama') }} · {{ label(group) }}</small
            ><span class="ev-order">{{ tr('Newest first', 'Yeniden eskiye') }}</span>
          </div>
          <div class="table-wrap" tabindex="0" :aria-label="tr('Event occurrences', 'Alarm açılışları')">
            <table class="ev-table" :aria-label="tr('Event occurrences', 'Alarm açılışları')">
              <thead>
                <tr>
                  <th>{{ tr('Actions', 'İşlemler') }}</th>
                  <th v-for="c in visible" :key="c">
                    {{ label(c) }}<small v-if="c === 'opened_at' || c === 'closed_at'"> UTC</small>
                  </th>
                </tr>
              </thead>
              <tbody>
                <template v-for="[name, items] in grouped" :key="name"
                  ><tr v-if="group" class="ev-group">
                    <th :colspan="visible.length + 1">
                      {{ name }} <small>({{ items.length }})</small>
                    </th>
                  </tr>
                  <tr
                    v-for="r in items"
                    :key="rowKey(r)"
                    :class="{ 'ev-latest': rowKey(r) === latestKey, 'ev-flash': rowKey(r) === highlightKey }"
                    :data-alarm="r.alarm_id"
                    :data-event-site="r.site_id"
                    :data-equipment="r.equipment_id"
                    :data-state="r.state"
                    :data-opened-at="r.opened_at"
                  >
                    <td>
                      <div class="ev-row-actions">
                        <button type="button"
                          class="ev-icon ev-star"
                          :aria-pressed="r.favorite"
                          :aria-label="actionLabel(r, tr('Favorite', 'Favori'))"
                          :title="tr('Favorite', 'Favori')"
                          @click="emit('act', r, 'favorite')"
                        >
                          <Star :size="15" />
                        </button>
                        <button type="button"
                          class="ev-icon"
                          :aria-pressed="r.watched"
                          :aria-label="actionLabel(r, tr('Sound on recurrence', 'Tekrarında ses üret'))"
                          :title="tr('Sound on recurrence', 'Tekrarında ses üret')"
                          @click="emit('act', r, 'watch')"
                        >
                          <BellRing :size="15" />
                        </button>
                        <button type="button"
                          class="ev-icon"
                          :aria-label="actionLabel(r, tr('Event analysis', 'Alarm analizi'))"
                          :title="tr('Event analysis', 'Alarm analizi')"
                          @click="emit('open', r, 'analysis')"
                        >
                          <ChartNoAxesColumn :size="16" />
                        </button>
                        <button type="button"
                          class="ev-icon"
                          :aria-label="actionLabel(r, tr('Alarm history', 'Alarm geçmişi'))"
                          :title="tr('Alarm history', 'Alarm geçmişi')"
                          @click="emit('open', r, 'history')"
                        >
                          <History :size="15" />
                        </button>
                        <button type="button"
                          v-if="actionable(r)"
                          class="ev-icon"
                          :disabled="r.acknowledged || pending.has(rowKey(r) + 'acknowledge')"
                          :aria-label="actionLabel(r, tr('Acknowledge', 'Onayla'))"
                          :title="
                            r.acknowledged ? tr('Acknowledged', 'Onaylandı') : tr('Acknowledge', 'Onayla')
                          "
                          @click="emit('act', r, 'acknowledge')"
                        >
                          <CheckCheck :size="15" />
                        </button>
                        <button type="button"
                          v-if="actionable(r)"
                          class="ev-icon"
                          :disabled="pending.has(rowKey(r) + 'acknowledge')"
                          :aria-label="actionLabel(r, tr('Comment', 'Yorum yaz'))"
                          :title="tr('Comment', 'Yorum yaz')"
                          @click="emit('open', r, 'comment')"
                        >
                          <MessageSquare :size="14" />
                        </button>
                      </div>
                    </td>
                    <td v-for="c in visible" :key="c">
                      <RouterLink
                        v-if="c === 'event'"
                        :to="{
                          name: 'events',
                          query: { site: r.site_id, equipment: r.equipment_id, alarm: r.alarm_id },
                        }"
                        class="ev-event-link"
                        :aria-label="hasRuleFilter ? t('Olayı aç') : undefined"
                        >{{ displayed(r, c) }}</RouterLink
                      ><span
                        v-else-if="c === 'severity' || c === 'state'"
                        class="ev-badge"
                        :data-kind="r[c]"
                        >{{ displayed(r, c) }}</span
                      ><template v-else>{{ displayed(r, c) }}</template>
                    </td>
                  </tr>
                </template>
              </tbody>
            </table>
          </div>
          <div v-if="!rowCount" class="ev-empty" role="status">
            <Inbox :size="28" /><strong>{{
              loading
                ? tr('Loading alarms…', 'Alarmlar yükleniyor…')
                : failureCount
                  ? tr('Alarm list unavailable', 'Alarm listesi alınamadı')
                  : tr('No matching events', 'Eşleşen olay yok')
            }}</strong
            ><span v-if="!loading && !failureCount">{{
              tr(
                'No recorded occurrences match this date range and category.',
                'Bu tarih aralığı ve kategoride kayıtlı alarm açılışı yok.',
              )
            }}</span>
          </div>
          <footer class="ev-pager">
            <label
              >{{ tr('Rows per page', 'Sayfa başına satır')
              }}<select v-model.number="limit" @change="emit('log', 'page', 'size ' + limit)">
                <option v-for="n in [10, 25, 50, 100]" :key="n" :value="n">{{ n }}</option>
              </select></label
            ><span>{{ tr('Page', 'Sayfa') }} {{ page }} / {{ pageTotal }}</span
            ><button type="button"
              class="ev-icon"
              :disabled="page === 1 || loading"
              :aria-label="tr('Previous page', 'Önceki sayfa')"
              @click="emit('previous')"
            >
              <ChevronLeft :size="16" /></button
            ><button type="button"
              class="ev-icon"
              :disabled="!hasNext || loading"
              :aria-label="tr('Next page', 'Sonraki sayfa')"
              @click="emit('next')"
            >
              <ChevronRight :size="16" />
            </button>
          </footer>
        </section>
</template>

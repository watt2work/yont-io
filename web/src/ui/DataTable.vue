<script setup lang="ts" generic="TData extends RowData">
// Sortable, paginated table over TanStack Vue Table. Columns use TanStack's own definitions.
import { FlexRender, type RowData, useTable } from '@tanstack/vue-table'
import { ArrowDown, ArrowUp, ChevronsUpDown } from 'lucide-vue-next'
import { computed } from 'vue'
import { t } from '@/i18n'
import Button from './Button.vue'
import { type DataTableColumn, dataTableFeatures } from './dataTableFeatures'

const props = withDefaults(
  defineProps<{ columns: DataTableColumn<TData>[]; data: readonly TData[]; pageSize?: number; caption?: string }>(),
  { pageSize: 25 },
)
const table = useTable({
  features: dataTableFeatures,
  columns: props.columns,
  data: computed(() => props.data),
  initialState: { pagination: { pageIndex: 0, pageSize: props.pageSize } },
})
const pagination = computed(() => table.atoms.pagination.get())
const ariaSort = (state: false | 'asc' | 'desc') => (state === 'asc' ? 'ascending' : state === 'desc' ? 'descending' : 'none')
</script>

<template>
  <div class="grid gap-3">
    <div class="max-w-full overflow-auto rounded-sm border border-line bg-card">
      <table class="w-full border-collapse text-left text-base tabular-nums">
        <caption v-if="caption" class="px-3.5 py-2.5 text-left text-muted-foreground">{{ caption }}</caption>
        <thead>
          <tr v-for="group in table.getHeaderGroups()" :key="group.id">
            <th
              v-for="header in group.headers"
              :key="header.id"
              scope="col"
              :aria-sort="header.column.getCanSort() ? ariaSort(header.column.getIsSorted()) : undefined"
              class="border-b border-line bg-sidebar px-3.5 py-2.5 text-xs font-semibold whitespace-nowrap text-muted-foreground"
            >
              <button
                v-if="header.column.getCanSort() && !header.isPlaceholder"
                type="button"
                class="inline-flex min-h-0 cursor-pointer items-center gap-1.5 border-0 bg-transparent p-0 text-xs font-semibold text-muted-foreground hover:text-foreground"
                @click="header.column.getToggleSortingHandler()?.($event)"
              >
                <FlexRender :header="header" />
                <ArrowUp v-if="header.column.getIsSorted() === 'asc'" :size="12" />
                <ArrowDown v-else-if="header.column.getIsSorted() === 'desc'" :size="12" />
                <ChevronsUpDown v-else :size="12" class="opacity-60" />
              </button>
              <FlexRender v-else-if="!header.isPlaceholder" :header="header" />
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in table.getRowModel().rows" :key="row.id" class="hover:bg-surface">
            <td v-for="cell in row.getAllCells()" :key="cell.id" class="border-b border-line px-3.5 py-2.5 align-top">
              <FlexRender :cell="cell" />
            </td>
          </tr>
          <tr v-if="!table.getRowModel().rows.length">
            <td :colspan="columns.length" class="px-4 py-6 text-base text-muted-foreground">{{ t('Görüntülenecek kayıt yok.') }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-if="table.getPageCount() > 1" class="flex flex-wrap items-center justify-end gap-2 text-sm text-muted-foreground">
      <span>{{ t('Sayfa {page} / {count}', { page: pagination.pageIndex + 1, count: table.getPageCount() }) }}</span>
      <Button size="sm" :disabled="!table.getCanPreviousPage()" @click="table.previousPage()">{{ t('Önceki') }}</Button>
      <Button size="sm" :disabled="!table.getCanNextPage()" @click="table.nextPage()">{{ t('Sonraki') }}</Button>
    </div>
  </div>
</template>

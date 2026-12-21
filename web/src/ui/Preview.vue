<script setup lang="ts">
// Development-only gallery of the shared primitives: `npm run dev`, then open /ui-preview.html
// (add ?theme=light for the light theme, ?open=dialog|alert for an open dialog).
import { ref } from 'vue'
import { AlertDialog, Badge, Button, DataTable, type DataTableColumn, Dialog, Field, Input, Tabs, Toaster, toast } from '.'

type Plant = { name: string; technology: string; capacity: number; state: string }
const query = new URLSearchParams(location.search)
const dialogOpen = ref(query.get('open') === 'dialog')
const alertOpen = ref(query.get('open') === 'alert')
const tab = ref('table')
const name = ref('')
const rows: Plant[] = Array.from({ length: 28 }, (_, index) => ({
  name: `Plant ${String(index + 1).padStart(2, '0')}`,
  technology: ['Solar', 'Wind', 'Hydro', 'Thermal'][index % 4] ?? 'Solar',
  capacity: Math.round(((index * 37) % 90) + 10),
  state: index % 7 === 0 ? 'Offline' : 'Online',
}))
const columns: DataTableColumn<Plant>[] = [
  { accessorKey: 'name', header: 'Plant', sortFn: 'alphanumeric' },
  { accessorKey: 'technology', header: 'Technology', sortFn: 'text' },
  { accessorKey: 'capacity', header: 'Capacity (MW)', sortFn: 'basic' },
  { accessorKey: 'state', header: 'State', enableSorting: false },
]
</script>

<template>
  <main class="mx-auto grid max-w-[980px] gap-8 p-6 text-foreground">
    <h1 class="font-heading text-2xl font-semibold">Shared UI primitives</h1>

    <section class="grid gap-3">
      <h2 class="font-heading text-lg font-semibold">Button and Badge</h2>
      <div class="flex flex-wrap items-center gap-2">
        <Button>Default</Button>
        <Button variant="primary">Primary</Button>
        <Button variant="subtle">Subtle</Button>
        <Button variant="ghost">Ghost</Button>
        <Button variant="destructive">Delete</Button>
        <Button variant="primary" disabled>Disabled</Button>
        <Button size="sm">Small</Button>
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <Badge>Default</Badge>
        <Badge variant="info">Info</Badge>
        <Badge variant="success">Online</Badge>
        <Badge variant="warning">Review due</Badge>
        <Badge variant="danger">Offline</Badge>
      </div>
    </section>

    <section class="grid gap-3">
      <h2 class="font-heading text-lg font-semibold">Field and Input</h2>
      <div class="grid gap-4 sm:grid-cols-2">
        <Field v-slot="{ id, describedby }" label="Facility name" hint="Shown on the fleet map.">
          <Input :id="id" v-model="name" :aria-describedby="describedby" placeholder="North Ridge Solar" />
        </Field>
        <Field v-slot="{ id, invalid, describedby }" label="Capacity (MW)" error="Enter a number greater than zero.">
          <Input :id="id" :invalid="invalid" :aria-describedby="describedby" model-value="-4" />
        </Field>
      </div>
    </section>

    <section class="grid gap-3">
      <h2 class="font-heading text-lg font-semibold">Tabs, Table, Dialogs and Toast</h2>
      <Tabs v-model="tab" :items="[{ value: 'table', label: 'Table' }, { value: 'actions', label: 'Dialogs and toasts' }]">
        <template #table>
          <DataTable :columns="columns" :data="rows" :page-size="6" />
        </template>
        <template #actions>
          <div class="flex flex-wrap gap-2">
            <Button @click="dialogOpen = true">Open dialog</Button>
            <Button variant="destructive" @click="alertOpen = true">Delete facility</Button>
            <Button variant="primary" @click="toast('Settings saved', { description: 'The change is live for all operators.', variant: 'success' })">
              Show toast
            </Button>
          </div>
        </template>
      </Tabs>
    </section>

    <Dialog v-model:open="dialogOpen" title="Facility settings" description="Update how this facility appears in the portal.">
      <Field v-slot="{ id }" label="Display name"><Input :id="id" model-value="North Ridge Solar" /></Field>
      <template #footer>
        <Button @click="dialogOpen = false">Cancel</Button>
        <Button variant="primary" @click="dialogOpen = false">Save</Button>
      </template>
    </Dialog>
    <AlertDialog
      v-model:open="alertOpen"
      destructive
      title="Delete this facility?"
      description="Its history is removed from the portal and cannot be restored."
      confirm-label="Delete"
      cancel-label="Cancel"
    />
    <Toaster />
  </main>
</template>

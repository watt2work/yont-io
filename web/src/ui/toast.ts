import { ref } from 'vue'

export type ToastVariant = 'default' | 'success' | 'danger'
export type ToastItem = {
  id: number
  title: string
  description?: string
  variant: ToastVariant
  open: boolean
}

export const toasts = ref<ToastItem[]>([])
let sequence = 0

// Show a notice. Mount <Toaster /> once at the application root.
export function toast(title: string, options: { description?: string; variant?: ToastVariant } = {}) {
  toasts.value.push({
    id: ++sequence,
    title,
    description: options.description,
    variant: options.variant ?? 'default',
    open: true,
  })
}

export function dismissToast(id: number) {
  toasts.value = toasts.value.filter((item) => item.id !== id)
}

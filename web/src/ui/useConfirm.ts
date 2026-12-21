import { reactive } from 'vue'

export type ConfirmOptions = {
  title: string
  description?: string
  confirmLabel?: string
  destructive?: boolean
}

// State for <ConfirmDialog :controller="confirm" />. ask() opens the dialog and runs the action on confirm.
export function useConfirm() {
  const state = reactive({ open: false, title: '', description: '', confirmLabel: '', destructive: false })
  let action: (() => void) | undefined
  function ask(options: ConfirmOptions, run: () => void) {
    Object.assign(state, { description: '', confirmLabel: '', destructive: false, ...options, open: true })
    action = run
  }
  function accept() {
    const run = action
    action = undefined
    run?.()
  }
  function cancel() {
    action = undefined
  }
  return { state, ask, accept, cancel }
}

export type ConfirmController = ReturnType<typeof useConfirm>

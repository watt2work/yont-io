export const states = ['open', 'accepted', 'in_progress', 'tested', 'released', 'rolled_back', 'closed']
export const transitions: Record<string, string[]> = {
  open: ['accepted', 'closed'],
  accepted: ['in_progress', 'closed'],
  in_progress: ['tested'],
  tested: ['released', 'in_progress'],
  released: ['rolled_back', 'closed'],
  rolled_back: ['in_progress', 'closed'],
  closed: ['in_progress'],
}

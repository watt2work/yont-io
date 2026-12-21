import { type ClassValue, clsx } from 'clsx'
import { extendTailwindMerge } from 'tailwind-merge'

// The project's font-size tokens (text-2xs, text-md ...) are not in tailwind-merge's default scale.
const merge = extendTailwindMerge({
  extend: { classGroups: { 'font-size': [{ text: ['2xs', 'xs', 'sm', 'base', 'md', 'lg', 'xl', '2xl'] }] } },
})

export function cn(...inputs: ClassValue[]) {
  return merge(clsx(inputs))
}

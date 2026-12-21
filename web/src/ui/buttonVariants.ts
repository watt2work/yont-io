import { cva, type VariantProps } from 'class-variance-authority'

export const buttonVariants = cva(
  'inline-flex min-h-[var(--control-md)] items-center justify-center gap-2 rounded-md border px-3 py-1.5 text-base font-semibold ' +
    'whitespace-normal transition-colors focus-visible:outline-3 focus-visible:outline-offset-3 focus-visible:outline-ring ' +
    'disabled:pointer-events-none disabled:opacity-50',
  {
    variants: {
      variant: {
        default: 'border-input bg-surface text-foreground hover:bg-hover',
        primary: 'border-primary bg-primary text-primary-foreground hover:bg-action-hover',
        subtle: 'border-input bg-transparent text-foreground hover:bg-hover',
        ghost: 'border-transparent bg-transparent text-muted-foreground hover:bg-hover hover:text-foreground',
        destructive: 'border-danger bg-error-bg text-danger hover:bg-hover',
      },
      size: {
        default: '',
        sm: 'min-h-[var(--control-sm)] px-2.5 py-1 text-sm',
        lg: 'min-h-[var(--control-lg)] px-4 py-2 text-md',
        icon: 'min-h-[var(--control-md)] min-w-[var(--control-md)] p-0',
        'icon-sm': 'min-h-[var(--control-sm)] min-w-[var(--control-sm)] p-0',
      },
    },
    defaultVariants: { variant: 'default', size: 'default' },
  },
)

export type ButtonVariants = VariantProps<typeof buttonVariants>

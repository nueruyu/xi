type VisualOverrides = 'className' | 'style' | 'primaryClassName'

// Preserve discriminated unions, native events and refs while excluding style overrides.
export type ControlProps<P> = P extends object
  ? Omit<P, VisualOverrides> & { [K in VisualOverrides]?: never }
  : P

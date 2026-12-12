import { z } from 'zod'

export const schema = z.object({
  inspectorOpen: z.boolean(),
  inspectorWidthFraction: z.number().gt(0).lt(1),
})

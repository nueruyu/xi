import { z } from 'zod'

export const draftV0 = z.object({
  name: z.string(),
  image: z.string(),
  repositories: z.string(),
  httpsHosts: z.string().optional(),
  repositoryPolicy: z.string().optional(),
})

export const schema = z.object({ drafts: z.record(z.string(), draftV0) })

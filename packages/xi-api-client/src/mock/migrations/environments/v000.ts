import { z } from 'zod'

export const environmentV0 = z.object({
  id: z.string(),
  name: z.string(),
  image: z.string(),
  repositories: z.array(z.string()),
  environmentPolicy: z.string().optional(),
  httpsHosts: z.array(z.string()).optional(),
  repositoryPolicy: z.string().optional(),
})

export const schema = z.array(environmentV0)

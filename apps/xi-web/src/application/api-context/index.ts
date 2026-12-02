import type { XiApi } from '@xi/api-client'
import { createContext, useContext } from 'react'

const apiContext = createContext<XiApi | null>(null)
export const ApiProvider = apiContext.Provider

export function useXiApi(): XiApi {
  const api = useContext(apiContext)
  if (!api) throw new Error('Missing API provider.')
  return api
}

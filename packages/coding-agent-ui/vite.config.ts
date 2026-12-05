import { defineConfig } from 'vitest/config'

export default defineConfig({
  test: { include: ['tests/{unit,component}/**/*.test.{ts,tsx}'] },
})

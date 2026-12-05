import { defineConfig } from 'vitest/config'

export default defineConfig({
  esbuild: { jsx: 'automatic' },
  test: { include: ['tests/{unit,component}/**/*.test.{ts,tsx}'] },
})

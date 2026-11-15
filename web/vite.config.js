import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue()],
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
  test: {
    environment: 'node',
    setupFiles: ['src/components/__tests__/setup.js'],
    // e2e/ 是 Playwright 用例(npm run e2e),不交给 vitest 收集
    exclude: ['**/node_modules/**', '**/dist/**', 'e2e/**'],
  },
})

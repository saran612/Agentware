import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  base: '/app/',
  server: {
    proxy: {
      '/status': 'http://127.0.0.1:8000',
      '/incidents': 'http://127.0.0.1:8000',
      '/reports': 'http://127.0.0.1:8000',
      '/events': 'http://127.0.0.1:8000',
      '/kill': 'http://127.0.0.1:8000',
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
  },
})

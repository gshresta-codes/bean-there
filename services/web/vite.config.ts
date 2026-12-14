import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// In dev, /api is proxied to the API container published on localhost:8000.
export default defineConfig({
  plugins: [react()],
  // maplibre-gl alone is ~1 MB; it is cached long-term by nginx, so the default warning is noise.
  build: { chunkSizeWarningLimit: 1500 },
  worker: { format: 'es' },
  server: { proxy: { '/api': process.env.API_URL ?? 'http://localhost:8000' } },
})

// Explicit developer fixtures for scripts/e2e and scripts/fleet-demo. Never write to web/dist.
import { defineConfig } from 'vite'
import base from './vite.config'

export default defineConfig({
  ...base,
  define: { ...base.define, 'import.meta.env.YONT_DEMO': 'true' },
  plugins: base.plugins?.filter(p => !(p && typeof p === 'object' && 'name' in p && p.name === 'site-public-assets')),
  build: { ...base.build, copyPublicDir: true, outDir: '../.local/demo-web' },
})

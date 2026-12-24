import { readdirSync, readFileSync } from 'node:fs'
import { join, relative } from 'node:path'
import { fileURLToPath, URL } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import vue from '@vitejs/plugin-vue'
import edition from './edition.json'
import { defineConfig, type ProxyOptions } from 'vite'

const api = { target: process.env.YONT_IO_API_URL || 'http://127.0.0.1:8000', changeOrigin: true }
const peers: Record<string,string> = JSON.parse(process.env.YONT_IO_DEMO_PEERS || '{}')
const proxy: Record<string,ProxyOptions> = { '/api':api }
for (const [site,target] of Object.entries(peers)) {
  const prefix = '/sites/' + site
  proxy[prefix + '/'] = { target,changeOrigin:true,rewrite:path => path.slice(prefix.length) }
}
proxy['/sites'] = api
export default defineConfig({
  define: { 'import.meta.env.YONT_DEMO': JSON.stringify(edition.demo) },
  build: { copyPublicDir: edition.demo },
  plugins:[vue(), tailwindcss(), {
    name: 'site-public-assets',
    apply: 'build',
    generateBundle() {
      if (edition.demo) return
      const dir = fileURLToPath(new URL('./public', import.meta.url))
      for (const entry of readdirSync(dir, { recursive: true, withFileTypes: true })) {
        if (!entry.isFile()) continue
        const path = join(entry.parentPath, entry.name)
        const fileName = relative(dir, path).replaceAll('\\', '/')
        if (!/^(event-audio\/|licenses\/|maps\/|favicon[-.]|apple-touch-icon\.png$|manifest\.webmanifest$)/.test(fileName)) continue
        this.emitFile({ type: 'asset', fileName, source: readFileSync(path) })
      }
    },
  }],
  resolve:{ alias:{ '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  server:{proxy},
})

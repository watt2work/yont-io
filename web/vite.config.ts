import { fileURLToPath, URL } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import vue from '@vitejs/plugin-vue'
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
  plugins:[vue(), tailwindcss()],
  resolve:{ alias:{ '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  server:{proxy},
})

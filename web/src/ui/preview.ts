import { createApp } from 'vue'
import '../style.css'
import './theme.css'
import Preview from './Preview.vue'

if (new URLSearchParams(location.search).get('theme') === 'light')
  document.documentElement.dataset.theme = 'light'
createApp(Preview).mount('#app')

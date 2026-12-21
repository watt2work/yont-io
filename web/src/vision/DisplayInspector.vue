<script setup lang="ts">
import { computed } from 'vue'
import { Copy, SlidersHorizontal, Trash2 } from 'lucide-vue-next'
import { t } from '../i18n'
import { assetName, signalLabel } from '../navigation'
import type { Asset } from '../api'
import { clamp, dataAssets, signalIds, type Colour, type Design, type Widget } from './model'
const props = defineProps<{
  design: Design
  selected?: Widget
  assets: Asset[]
  folders: string[]
  duplicateAllowed: boolean
}>()
const emit = defineEmits<{ selectDisplay: []; selectWidget: []; duplicate: []; remove: [] }>()
const colours: Record<Colour, string> = { blue: 'Mavi', teal: 'Turkuaz', amber: 'Kehribar', violet: 'Mor' }
const assets = computed(() => dataAssets(props.assets))
const selectedAsset = computed(() => assets.value.find((a) => a.id === props.selected?.equipment_id))
function changeAsset(id: string) {
  const c = props.selected
  if (c) {
    c.equipment_id = id
    const opts = signalIds(assets.value.find((a) => a.id === id))
    if (!opts.includes(c.signal)) c.signal = opts[0] || ''
  }
}
function geometry(k: 'x' | 'y' | 'w' | 'h', e: Event) {
  const c = props.selected,
    field = e.target as HTMLInputElement
  if (!c) return
  const val = field.valueAsNumber
  if (Number.isFinite(val))
    c[k] = clamp(val, k === 'w' || k === 'h' ? 1 : 0, { x: 12 - c.w, y: 250, w: 12 - c.x, h: 12 }[k])
  field.value = String(c[k])
}
</script>
<template>
  <aside class="vd-inspector">
    <h2><SlidersHorizontal :size="16" />{{ t('Özellikler') }}</h2>
    <div class="vd-segment vd-wide">
      <button type="button" :aria-pressed="!selected" @click="emit('selectDisplay')">{{ t('Ekran') }}</button
      ><button type="button" :aria-pressed="Boolean(selected)" :disabled="!design.cards.length" @click="emit('selectWidget')">
        {{ t('Bileşen') }}
      </button>
    </div>
    <div v-if="selected" class="vd-form" :key="selected.id">
      <label>{{ t('Bileşen başlığı') }}<input v-model="selected.title" required maxlength="120" /></label>
      <label v-if="selected.kind === 'note'"
        >{{ t('Not metni') }}<textarea v-model="selected.text" maxlength="2000" rows="4" />
      </label>
      <template v-else
        ><label
          >{{ t('Ekipman')
          }}<select
            :value="selected.equipment_id"
            @change="changeAsset(($event.target as HTMLSelectElement).value)"
          >
            <option v-for="a in assets" :key="a.id" :value="a.id">{{ assetName(a) }}</option>
          </select></label
        >
        <label
          >{{ t('Sinyal')
          }}<select v-model="selected.signal">
            <option v-for="s in signalIds(selectedAsset)" :key="s" :value="s">{{ signalLabel(s) }}</option>
          </select></label
        >
        <label
          >{{ t('Kaynak')
          }}<input
            v-model="selected.source"
            list="vision-sources"
            maxlength="100"
            :placeholder="t('Tüm yetkili kaynaklar')"
        /></label>
        <datalist id="vision-sources">
          <option value="pg-report" />
          <option value="opcua-report" />
          <option value="fleet-demo" />
        </datalist>
      </template>
      <div v-if="selected.kind === 'gauge'" class="vd-pair">
        <label>{{ t('Alt sınır') }}<input type="number" step="any" v-model.number="selected.minimum" /></label>
        <label>{{ t('Üst sınır') }}<input type="number" step="any" v-model.number="selected.maximum" /></label>
      </div>
      <fieldset>
        <legend>{{ t('Yerleşim') }}</legend>
        <div class="vd-pair">
          <label v-for="(label, key) in { x: 'X', y: 'Y', w: 'Genişlik', h: 'Yükseklik' }" :key="key"
            >{{ t(label) }}
            <input
              type="number"
              :min="key === 'w' || key === 'h' ? 1 : 0"
              :max="{ x: 12 - selected.w, y: 250, w: 12 - selected.x, h: 12 }[key]"
              :value="selected[key]"
              @change="geometry(key, $event)"
          /></label>
        </div>
      </fieldset>
      <fieldset>
        <legend>{{ t('Vurgu rengi') }}</legend>
        <div class="vd-swatches">
          <button type="button"
            v-for="(name, key) in colours"
            :key="key"
            :data-color="key"
            :aria-label="t(name)"
            :title="t(name)"
            :aria-pressed="selected.color === key"
            @click="selected.color = key"
          >
            <span />
          </button>
        </div>
      </fieldset>
      <div class="vd-actions">
        <button type="button" :disabled="!duplicateAllowed" @click="emit('duplicate')"><Copy />{{ t('Çoğalt') }}</button
        ><button type="button" @click="emit('remove')"><Trash2 />{{ t('Kaldır') }}</button>
      </div>
    </div>
    <div v-else class="vd-form">
      <label>{{ t('Ekran adı') }}<input v-model="design.title" maxlength="120" required /></label>
      <label
        >{{ t('Klasör yolu')
        }}<input v-model="design.folder" list="vision-folder-paths" maxlength="240" :placeholder="t('Ana klasör')"
      /></label>
      <datalist id="vision-folder-paths"><option v-for="f in folders" :key="f" :value="f" /></datalist>
      <label
        >{{ t('Etiketler (virgülle ayırın)')
        }}<input
          :value="design.labels.join(', ')"
          maxlength="650"
          @change="
            design.labels = [
              ...new Set(
                ($event.target as HTMLInputElement).value
                  .split(',')
                  .map((v) => v.trim())
                  .filter(Boolean),
              ),
            ]
          "
      /></label>
      <label
        >{{ t('Zaman aralığı (son örneğe göre)')
        }}<select v-model="design.time_range">
          <option value="15m">{{ t('15 dakika') }}</option>
          <option value="1h">{{ t('1 saat') }}</option>
          <option value="24h">{{ t('24 saat') }}</option>
        </select></label
      >
      <label
        >{{ t('Kiosk yenileme aralığı')
        }}<select v-model.number="design.refresh_seconds">
          <option v-for="n in [15, 30, 60]" :key="n" :value="n">{{ t('{n} saniye', { n }) }}</option>
        </select></label
      >
      <label
        >{{ t('Tuval paleti')
        }}<select v-model="design.palette">
          <option value="slate">{{ t('Grafit') }}</option>
          <option value="ocean">{{ t('Okyanus') }}</option>
          <option value="forest">{{ t('Orman') }}</option>
        </select></label
      >
    </div>
  </aside>
</template>

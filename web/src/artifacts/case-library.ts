import { computed } from 'vue'
import { ApiError, identity, request } from '../api'
import { useLoad } from '../context'
import { language, type Language } from '../preferences'

type Localized = Record<Language, string>

export const technologies = {
  gas: { en: 'Combined cycle', tr: 'Kombine çevrim' },
  cfb: { en: 'Solid-fuel thermal (CFB)', tr: 'Katı yakıtlı termik (CFB)' },
  wind: { en: 'Wind', tr: 'Rüzgâr' },
  solar: { en: 'Solar PV', tr: 'Güneş PV' },
} satisfies Record<string, Localized>

export const cfbFacilityReference = {
  en: 'Example cases for a unit with a circulating fluidized bed boiler. This collection is available at demo facility level for reference.',
  tr: 'Dolaşımlı akışkan yataklı kazan kullanan bir ünite için örnek vakalar. Bu koleksiyon demo tesis düzeyinde başvuru amaçlı sunulur.',
}

export const categories = {
  performance: { en: 'Performance', tr: 'Performans' },
  mechanical: { en: 'Mechanical', tr: 'Mekanik' },
  thermal: { en: 'Thermal', tr: 'Isıl' },
  electrical: { en: 'Electrical', tr: 'Elektrik' },
  control: { en: 'Control', tr: 'Kontrol' },
  fluid: { en: 'Fluid systems', tr: 'Akışkan sistemleri' },
  weather: { en: 'Weather', tr: 'Hava koşulları' },
  instrumentation: { en: 'Instrumentation', tr: 'Enstrümantasyon' },
  operations: { en: 'Operations', tr: 'İşletim' },
  quality: { en: 'Data quality', tr: 'Veri kalitesi' },
} satisfies Record<string, Localized>

const evidence = {
  field_reported: {
    title: { en: 'Field-reported', tr: 'Sahadan bildirilen' },
    description: {
      en: 'The source describes field observations for this case. A comparable site investigation needs its own evidence.',
      tr: 'Kaynak bu vaka için saha gözlemleri bildiriyor. Benzer bir tesis incelemesi kendi kanıtını gerektirir.',
    },
  },
  team_reported: {
    title: { en: 'Team-reported', tr: 'Ekipçe bildirilen' },
    description: {
      en: 'The source records a technical or operating team’s review. The corroborating field evidence is described under evidence needed.',
      tr: 'Kaynak, teknik ekibin veya işletme ekibinin incelemesini aktarıyor. Gerekli saha desteği eksik kanıt bölümünde belirtiliyor.',
    },
  },
  historian_pattern: {
    title: { en: 'Historian pattern', tr: 'Arşiv örüntüsü' },
    description: {
      en: 'The source identifies a pattern in time-series records. The proposed comparison tests possible explanations.',
      tr: 'Kaynak zaman serilerinde bir örüntü tanımlıyor. Önerilen karşılaştırma olası açıklamaları sınamaya yönelik.',
    },
  },
  signal_inventory: {
    title: { en: 'Signal inventory', tr: 'Sinyal envanteri' },
    description: {
      en: 'The source identifies measurements that may support this analysis. Their availability and fitness need to be checked for the selected equipment.',
      tr: 'Kaynak, analizi destekleyebilecek ölçümleri tanımlıyor. Seçili ekipmanda bu ölçümlerin erişilebilirliği ve uygunluğu incelenmeli.',
    },
  },
  partial_coverage: {
    title: { en: 'Partial coverage', tr: 'Kısmi kapsam' },
    description: {
      en: 'The available measurements cover part of the proposed analysis. See the evidence needed for the remaining inputs.',
      tr: 'Mevcut ölçümler önerilen analizin bir bölümünü kapsıyor. Kalan girdiler eksik kanıt bölümünde belirtiliyor.',
    },
  },
  missing_inputs: {
    title: { en: 'Missing inputs', tr: 'Eksik girdiler' },
    description: {
      en: 'Additional measurements or records are needed to evaluate this case.',
      tr: 'Bu vakayı değerlendirmek için ek ölçüm veya kayıt gerekiyor.',
    },
  },
  event_records: {
    title: { en: 'Event records', tr: 'Olay kayıtları' },
    description: {
      en: 'The source uses recorded events to frame the case. A causal assessment depends on sequence completeness and timing certainty.',
      tr: 'Kaynak vakayı olay kayıtlarına dayandırıyor. Nedensel değerlendirme olay dizisinin bütünlüğüne ve zaman bilgisinin kesinliğine bağlı.',
    },
  },
  quality_review: {
    title: { en: 'Quality review', tr: 'Veri kalitesi incelemesi' },
    description: {
      en: 'The source describes measurement or recording quality issues that can affect technical interpretation.',
      tr: 'Kaynak, teknik yorumu etkileyebilecek ölçüm veya kayıt kalitesi sorunlarını açıklıyor.',
    },
  },
  repair_required: {
    title: { en: 'Evidence needs repair', tr: 'Kanıt düzeltme bekliyor' },
    description: {
      en: 'The case depends on a measurement or record that needs correction before this analysis can be assessed.',
      tr: 'Bu analiz değerlendirilebilmeden önce bir ölçümün veya kaydın düzeltilmesi gerekiyor.',
    },
  },
} satisfies Record<string, { title: Localized; description: Localized }>

export const referenceBoundary = {
  en: 'This card summarizes source evidence and proposes a test for comparable equipment. Field conclusions require local validation.',
  tr: 'Bu kart kaynak kanıtını özetler ve benzer ekipman için bir sınama önerir. Saha sonucu için yerel doğrulama gerekir.',
}

export const detailLabels = {
  component: { en: 'Component', tr: 'Bileşen' },
  evidence: { en: 'Source evidence', tr: 'Kaynak kanıtı' },
  chart: { en: 'Anonymized chart observation', tr: 'Kaynak grafiğinin anonim özeti' },
  applicability: { en: 'Applicability', tr: 'Uygulanabilirlik' },
  symptom: { en: 'Symptom', tr: 'Belirti' },
  signals: { en: 'Signals to assess', tr: 'İncelenecek sinyaller' },
  method: { en: 'Proposed method', tr: 'Önerilen yöntem' },
  test: { en: 'Validation design', tr: 'Sınama tasarımı' },
  interpretation: { en: 'Interpretation criteria', tr: 'Yorum ölçütleri' },
  gap: { en: 'Evidence needed', tr: 'Eksik kanıt' },
  value: { en: 'Value to measure', tr: 'Ölçülebilecek değer' },
} satisfies Record<string, Localized>

export const readinessHeading = {
  en: 'Data readiness reported by the source', tr: 'Kaynakta bildirilen veri hazırlığı',
}
export const readinessLabels = {
  available: { en: 'Core signals listed', tr: 'Gerekli temel kanallar listelenmiş' },
  partial: { en: 'Partial coverage', tr: 'Kısmi kapsam' },
  repair: { en: 'Measurement or feed repair needed', tr: 'Ölçüm veya veri akışı onarımı gerekiyor' },
  signals_required: { en: 'Additional signals required', tr: 'Ek sinyal gerekli' },
  records_required: { en: 'Event records or reference documentation needed', tr: 'Olay kaydı veya referans belge gerekli' },
} satisfies Record<string, Localized>

export type Technology = keyof typeof technologies
export type CaseCategory = keyof typeof categories
export type CaseCopy = {
  title: string
  component: string
  applicability: string
  symptom: string
  signals: string[]
  chart?: string
  method: string
  test: string
  interpretation: string
  gap: string
  value: string
}
export type AnomalyCase = Record<Language, CaseCopy> & {
  id: string
  category: CaseCategory
  evidence: keyof typeof evidence
  readiness?: keyof typeof readinessLabels
}
export type CaseCollection = { technology: Technology; cases: AnomalyCase[]; reference_only?: boolean }
export type CaseLibrarySite = {
  id: string
  roles: string[]
  equipmentIds?: string[] | null
  error?: string
}
type CaseLibraryResponse = { site_id: string; collections: CaseCollection[] }

export const copy = (en: string, tr: string) => (language.value === 'tr' ? tr : en)
export const evidenceBadge = (item: AnomalyCase, lang = language.value) => evidence[item.evidence].title[lang]
export const evidenceDescription = (item: AnomalyCase, lang = language.value) => evidence[item.evidence].description[lang]

export function useCaseLibrary(sites: () => CaseLibrarySite[], equipment: () => string | undefined) {
  const scopeKey = computed(() => {
    const account = identity.value
    const equipmentId = equipment()
    const authorized = sites().filter(site => account?.sites.includes(site.id) && !site.error && site.roles.length
      && (!site.equipmentIds || (equipmentId ? site.equipmentIds.includes(equipmentId) : site.equipmentIds.length)))
    const targets = [...new Map(authorized.map(site => [site.id, site])).values()].sort((a, b) => a.id.localeCompare(b.id))
    return JSON.stringify({ subject: account?.subject, equipmentId, grants: targets.map(site => ({
      id: site.id, roles: [...site.roles].sort(), equipmentIds: site.equipmentIds && [...site.equipmentIds].sort(),
    })) })
  })
  const load = useLoad(async signal => {
    const key = scopeKey.value
    const { equipmentId, grants } = JSON.parse(key) as { equipmentId?: string; grants: CaseLibrarySite[] }
    const responses = await Promise.allSettled(grants.map(site => {
      const query = new URLSearchParams({ site_id: site.id })
      if (equipmentId) query.set('equipment_id', equipmentId)
      return request<CaseLibraryResponse>('/artifacts/case-library?' + query, 'GET', undefined, signal, site.id)
    }))
    const unique = new Map<Technology, { cases: Map<string, AnomalyCase>; referenceOnly: boolean }>()
    let partialFailure = false
    for (const [index, response] of responses.entries()) {
      if (response.status === 'rejected') {
        if (!(response.reason instanceof ApiError && [403, 404].includes(response.reason.status))) partialFailure = true
        continue
      }
      if (response.value?.site_id !== grants[index]?.id) continue
      for (const group of response.value.collections ?? []) {
        if (!Object.hasOwn(technologies, group.technology)) continue
        const collection = unique.get(group.technology) ?? { cases: new Map<string, AnomalyCase>(), referenceOnly: true }
        collection.referenceOnly = collection.referenceOnly && group.reference_only === true
        for (const item of group.cases) if (!collection.cases.has(item.id)) collection.cases.set(item.id, item)
        unique.set(group.technology, collection)
      }
    }
    const collections: CaseCollection[] = (Object.keys(technologies) as Technology[]).flatMap(technology => {
      const group = unique.get(technology)
      if (!group?.cases.size) return []
      const cases = [...group.cases.values()].sort((a, b) => a.id.localeCompare(b.id))
      return [{ technology, cases, reference_only: group.referenceOnly }]
    })
    return { key, collections, partialFailure }
  })
  const current = computed(() => load.data.value?.key === scopeKey.value ? load.data.value : undefined)
  return { scopeKey, current, retry: load.refresh }
}

export function matchesCase(item: AnomalyCase, query: string) {
  const normalize = (value: string) => value.toLocaleLowerCase(language.value).normalize('NFD')
    .replace(/\p{Diacritic}/gu, '').replaceAll('ı', 'i')
  const terms = normalize(query).trim().split(/\s+/).filter(Boolean)
  if (!terms.length) return true
  const words = normalize([item.id, ...(['tr', 'en'] as const).flatMap(lang => {
    const text = item[lang]
    return [text.title, text.component, text.symptom, ...text.signals]
  })].join(' '))
  return terms.every(term => words.includes(term))
}

export function caseMarkdown(item: AnomalyCase, technology: Technology, lang: Language) {
  const text = item[lang]
  const section = (key: keyof typeof detailLabels, body: string) => ['## ' + detailLabels[key][lang], '', body, '']
  return [
    '# ' + item.id + ' · ' + text.title, '', technologies[technology][lang] + ' · ' + categories[item.category][lang], '',
    referenceBoundary[lang], '',
    ...section('evidence', evidenceBadge(item, lang) + '. ' + evidenceDescription(item, lang)),
    ...(item.readiness ? ['## ' + readinessHeading[lang], '', readinessLabels[item.readiness][lang], ''] : []),
    ...(text.chart?.trim() ? section('chart', text.chart.trim()) : []),
    ...section('component', text.component),
    ...section('applicability', text.applicability),
    ...section('symptom', text.symptom),
    ...section('signals', text.signals.map(signal => '- ' + signal).join('\n')),
    ...section('method', text.method),
    ...section('test', text.test),
    ...section('interpretation', text.interpretation),
    ...section('gap', text.gap),
    ...section('value', text.value),
  ].join('\n')
}

import solarReference from './plants/solar/reference.json'
import { t } from './i18n'
import windReference from './plants/wind/reference.json'
import type { Asset } from './api'
import { Activity, AppWindow, Box, ChartNoAxesCombined, Database, Globe2, HardHat, Layers3, LayoutDashboard, MessageSquareText, Network } from 'lucide-vue-next'

export const modules = [
  { id: 'dashboard', label: 'Genel bakış', title: 'Operasyon özeti', icon: LayoutDashboard, group: '' },
  { id: 'map', label: 'Map', title: 'Tesis haritası', icon: Globe2, group: 'Saha' },
  { id: 'atlas', label: 'Atlas', title: 'Tesis atlası', icon: Layers3, group: 'Saha' },
  { id: 'plants', label: 'Plants', title: 'Makine salonu', icon: HardHat, group: 'Saha' },
  { id: 'explorer', label: 'Explorer', title: 'Explorer', icon: Network, group: 'İzleme' },
  { id: 'dataport', label: 'Dataport', title: 'Veri sorgulama', icon: Database, group: 'İzleme' },
  { id: 'reports', label: 'Raporlar', title: 'Dinamik ölçüm raporları', icon: ChartNoAxesCombined, group: 'İzleme' },
  { id: 'trend', label: 'Trend', title: 'Kaynak karşılaştırması', icon: ChartNoAxesCombined, group: 'İzleme' },
  { id: 'events', label: 'Events', title: 'Alarmlar ve vakalar', icon: Activity, group: 'İzleme' },
  { id: 'vision', label: 'Vision', title: 'İzleme panosu', icon: AppWindow, group: 'Çalışma alanı' },
  { id: 'artifacts', label: 'Artifacts', title: 'Artifacts', icon: Box, group: 'Çalışma alanı' },
  { id: 'feedback', label: 'Feedback', title: 'Geri bildirim', icon: MessageSquareText, group: 'Çalışma alanı' },
] as const

export const signals = [
  { id: 'active_power', label: 'Aktif güç' },
  { id: 'bearing_temperature', label: 'Yatak sıcaklığı' },
  { id: 'state_of_charge', label: 'Batarya doluluğu' },
  { id: 'vibration_waveform', label: 'Titreşim dalgası' },
]
const solarLabels = new Map(Object.values(solarReference.sensors).filter(point => point.signal).map(point => [point.signal, point.label]))
export const signalLabel = (id: string) => t(signals.find(signal => signal.id === id)?.label ?? solarLabels.get(id) ??
  (Object.hasOwn(windReference.sensors,id) ? windReference.sensors[id as keyof typeof windReference.sensors].tr : id))
export const sourceLabel = (source: string) => source === 'fleet-demo' ? t('Demo simülatörü') : ({ 'pg-report': 'PostgreSQL', 'opcua-report': 'OPC UA' }[source] ?? source)
export const qualityLabel = (quality: string) => t({ good: 'İyi', uncertain: 'Belirsiz', bad: 'Hatalı', missing: 'Eksik' }[quality?.toLowerCase()] ?? quality ?? '—')
export const artifactStatus = (state: string) => t({ draft: 'Taslak', published: 'Yayında', withdrawn: 'Geri çekildi' }[state] ?? state)
export const feedbackStatus = (state: string) => t({
  open: 'Açık', accepted: 'Kabul edildi', in_progress: 'İşleniyor', tested: 'Test edildi',
  released: 'Yayımlandı', rolled_back: 'Geri alındı', closed: 'Kapandı',
}[state] ?? state)

export const adminTabs = [
  { id: 'analytics', label: 'Uygulama analitiği', description: 'Çevrimiçi kullanıcılar ve modüllerde geçirilen süre' },
  { id: 'growth', label: 'Büyüme', description: 'Etkin kullanıcı ve oturum eğilimleri' },
  { id: 'subscriptions', label: 'YZ abonelikleri', description: 'Koltuk atamaları ve aylık maliyetler' },
  { id: 'costs', label: 'YZ maliyetleri', description: 'Tüketim, teslimat ve maliyet karşılaştırması' },
  { id: 'pricing', label: 'Fiyat tarifeleri', description: 'Model ve aboneliklerin tarihli fiyatları' },
  { id: 'storage', label: 'Blob depolama', description: 'Tesis dosyaları ve doğrulama özetleri' },
  { id: 'cron', label: 'Zamanlanmış işler', description: 'UTC çalışma planları ve günlükleri' },
  { id: 'connections', label: 'Veritabanı bağlantıları', description: 'Modüllerin veri erişimi' },
  { id: 'mail', label: 'Posta merkezi', description: 'Teslimat, şablonlar ve kurallar' },
  { id: 'usage', label: 'Kullanım', description: 'Başarılı kullanıcı eylemleri ve modül kullanımı' },
  { id: 'topology', label: 'Topoloji', description: 'Tesislerin, hizmetlerin ve veri yollarının bağlantıları' },
  { id: 'access', label: 'Erişim', description: 'Kullanıcı yetkileri ve bağlayıcı sertifikaları' },
  { id: 'landing', label: 'Ana sayfa düzeni', description: 'Orta alan, modül kataloğu ve hızlı bağlantılar' },
  { id: 'explorer', label: 'Explorer', description: 'Explorer kolonları ve alarm onay sorumluları' },
  { id: 'fleet', label: 'Filo kolonları', description: 'Plants tablosundaki alanlar' },
  { id: 'map', label: 'Harita renkleri', description: 'Üretim teknolojilerinin harita renkleri' },
  { id: 'portal', label: 'Portal', description: 'Modül sırası ve kurulum tercihleri' },
  { id: 'development', label: 'Geliştirme', description: 'AI oturumları, lisans tahsisleri ve maliyet' },
  { id: 'system', label: 'Sistem', description: 'Veritabanı, bağlayıcılar ve kaynak kalitesi' },
]

export const usageModuleLabel = (id: string) => t(modules.find(module => module.id === id)?.label
  ?? adminTabs.find(tab => tab.id === id)?.label ?? (id === 'ai' ? 'AI' : id))

// Only the names supplied with the built-in pilot assets have translations.
const pilotNames: Record<string, string> = { 'generator-1': 'Jeneratör 1', 'turbine-1': 'Türbin 1', 'control-1': 'Kumanda panosu' }
export function assetName(asset?: Pick<Asset, 'id' | 'name'>) {
  if (!asset) return ''
  return asset.name === pilotNames[asset.id] ? t(asset.name) : asset.name
}

const roles: Record<string, string> = { editor: 'Editör', operator: 'Operatör', maintenance: 'Bakım', admin: 'Yönetici', author: 'Yazar', analyst: 'Analist', fde: 'FDE' }
export const roleLabel = (role: string) => t(roles[role] ?? role)

export const boardName = (title: string) => title === 'İşletme panom' ? t(title) : title
export function cardName(card: { title: string; signal: string }) {
  const signal = signals.find(item => item.id === card.signal)
  return signal && card.title === signal.label ? t(signal.label) : card.title
}

export function accountName(subject: string, name: string) {
  if ((subject === 'operator' && name === 'Saha operatörü') || (subject === 'engineer' && name === 'Saha mühendisi')) return t(name)
  return name
}

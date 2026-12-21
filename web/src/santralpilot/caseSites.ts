export const sites = {
  well: {
    name: 'Jeotermal santral', point: 'Kuyu başı', code: 'J-01', lon: 28.85, lat: 38.25,
    detail: 'Üretim kuyusundan çıkan akış, ölçüm hattından separatöre gider. Aynı vardiyanın iki kaydını karşılaştırın.',
    focus: 'Debimetrenin yanındaki saha göstergesi 119 t/h. Saat 09.20’de SCADA 114 t/h gösteriyor. Notun gözlem saatini araştırın.',
    source: 'Kuyu J-01 · Debimetre ve saha göstergesi',
    signal: '09.20 · 114 / 119 t/h',
  },
  basin: {
    name: 'HES B', point: 'Bakım ünitesi', code: 'B-02', lon: 36.65, lat: 40.45,
    detail: 'HES B’nin temel planı 12 MW. İkinci ünitenin ek 8 MW katkısı için bakım dönüşü ve su koşulunu inceleyin.',
    focus: 'B-02 ünitesinin bakım dönüşü teyit bekliyor. Aynı havzadaki A tesisinin 24 MW katkısıyla birlikte değerlendirin.',
    source: 'B-02 · Türbin salonu ve su girişi',
    signal: '12 MW + 8 MW',
  },
  upstream: {
    name: 'HES A', point: 'Türbin salonu', code: 'A-01', lon: 36.05, lat: 40.18,
    detail: 'Yukarı havzada vardiya ekibi ünitelerin hazır olduğunu bildirdi. A için 24 MW öngörülüyor. Ek güç B tesisine bağlı.',
    focus: 'A tesisinin vardiya kaydı hazır. Havza planındaki belirsizliği incelemek için B tesisine geçin.',
    source: 'A-01 · Türbin salonu', signal: '24 MW',
  },
  route: {
    name: 'Proje sahası', point: 'İç viraj', code: 'Y-02', lon: 31.4, lat: 39.4,
    detail: '2 Aralık rotası, mevcut yolu proje sahasına bağlıyor. Saha ekibi ikinci kesimde haritada yer almayan bir engel bildirdi.',
    focus: '4 Aralık gözleminde virajın içindeki duvar kayda geçti. Net genişlik ölçülmedi. 5 Aralık değerlendirmesi için kesimi açın.',
    source: 'Y-02 · Erişim yolu ve duvar',
    signal: '4 Aralık · Saha notu',
  },
}
export type SiteId = keyof typeof sites
export type Scenario = Exclude<SiteId, 'upstream'>

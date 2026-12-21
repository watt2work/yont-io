# Tesis simülatörleri

`plants`, yont.io'ya gerçekçi ve tekrar üretilebilir sentetik ölçüm akıtan simülatörleri içerir. Ortak çekirdek (`plants/core`) zaman adımı, ilişkili gürültü, ortam sıcaklığı, arıza senaryoları ve yont.io telemetri mesajını sağlar. Tesis tipleri yalnızca kendi fiziğini tanımlar: `plants/hes` (hidroelektrik), `plants/res` (rüzgâr) ve `plants/jes` (jeotermal). Hangi tesis adının (`hes-a`, `hes-b`, `res-a`, `jes`) hangi modeli kullandığı `plants/sites.py` içindedir.

## HES

`hes-a`, derivasyonlu nehir tipi bir santraldir. Doğal akışlı bir derenin suyu tirol tipi bir regülatörden alınır, 4,1 km'lik basınçsız tünelle yükleme havuzuna taşınır ve cebri boruyla iki Francis üniteye iner.

Boyutlar gerçek bir referans santralden alınmıştır:
- kurulu güç 2 × 12,89 MW (25,78 MW),
- tasarım debisi 17,8 m³/s,
- yükleme havuzu ~570 m³.

Referans santral, Rize'de yenilenmiş bir nehir tipi santraldir; kaynaklar `plants/hes/calibration.py` içindedir. Net düşü (~160 m) ve türbin tipi kaynaklarda yazmadığı için güç ve debiden çıkarılmıştır.

Sinyal tanımları [HES modelinde](hes/model.py) yer alır.

| Ekipman | Sinyaller |
| --- | --- |
| `intake-1` (regülatör) | su kotu (m), can suyu debisi (m³/s), ızgara seviye farkı (cm), ızgara temizleme durumu (0 boşta, 1 temizlik); nehir debisi ve savaklanan debi (hesaplanan) |
| `forebay-1` (yükleme havuzu) | su kotu (m); yan savaktan dökülen debi (hesaplanan) |
| `turbine-N` | ayar kanadı açıklığı (%), net düşü (m); debi (hesaplanan) |
| `generator-N` | işletim durumu (0 duruş, 1 devreye girme, 2 çalışma), aktif güç (MW), yatak sıcaklığı (°C), yatak titreşimi (mm/s), stator sıcaklığı (°C) |
| `meter-1` (sayaç) | santral net aktif gücü (MW) |
| `ambient-1` | santral içi hava sıcaklığı (°C) |

Model üç katmandır:

1. **Nehir (`plants/hes/hydrology.py`).** Debi şu bileşenlerden oluşur:
   - aylık medyan ve aya göre değişen oynaklık,
   - haftalarca süren hava rejimleri,
   - birkaç saatte yükselip bir iki günde sönen fırtınalar,
   - kar erimesi döneminde gün içi döngü.
2. **Su yolu ve işletme (`plants/hes/model.py`).**
   - Regülatör önce can suyunu bırakır, ızgaranın izin verdiği kadarını alır, kalanı savaklar. Izgara taşkınlarla tıkanır; seviye farkı eşiği aşınca temizlenir.
   - Tünel suyu ~34 dakika geciktirir.
   - Debi tek ünitenin kapasitesini 30 dakika aşarsa ikinci ünite devreye girer. Üniteler çalışma saatine göre dönüşümlü seçilir.
   - Debi tek ünitenin en düşük sürekli yükünün (%45) altına düşerse santral aç-kapa çevrimine geçer: ünite, havuzda ve tünelde depolanan suyla çalışır, durur ve su dolunca yeniden başlar.
   - Arızalar, şebeke kesintileri ve düşük debi döneminde bakım vardır.
3. **Ünite.** Makine davranışı gerçek bir referans ünitenin (ABB, Zenodo 10.5281/zenodo.5525295, CC BY 4.0) 2015 verisine kalibre edilmiştir:
   - güç ≈ k · açıklık · düşü^1,5,
   - yatak sıcaklığı hava sıcaklığını ~16 saatlik gecikmeyle izler,
   - titreşim kısmi yükte en yüksektir.

Nehir ve işletme katmanları, referans santralin EPİAŞ Şeffaflık Platformu'ndaki 2019–2025 saatlik üretimine kalibre edilmiştir (59.952 saat, tamamı "akarsu" türünde). Aylık medyan ve oynaklık, üretimden geri hesaplanan nehir debisinden çıkarılır. Tam kapasitede geçen saatler sansürlü sayılır.

7 yıllık koşunun karşılaştırması (10 dakikalık adım, saatlik ortalama; 2026-12-02):

| Ölçüt | Simülatör | Referans santral |
| --- | --- | --- |
| Aylık ortalama (MW), Oca–Ara | 7,1 · 6,8 · 12,0 · 22,0 · 25,0 · 22,7 · 18,0 · 11,6 · 9,5 · 11,2 · 9,5 · 8,0 | 7,2 · 6,9 · 12,2 · 22,1 · 25,0 · 22,8 · 17,8 · 11,6 · 9,4 · 11,2 · 9,5 · 8,1 |
| Yıllık kapasite faktörü | %47–59 | %48–57 |
| Otokorelasyon 1 sa / 24 sa / 72 sa / 168 sa | 0,99 / 0,93 / 0,87 / 0,80 | 0,98 / 0,91 / 0,86 / 0,81 |
| Üretim dağılımı (kapasitenin %10'luk dilimleri, %) | 3,1 · 6,0 · 20,7 · 16,7 · 13,2 · 8,2 · 4,7 · 3,5 · 3,1 · 20,7 | 3,0 · 3,9 · 23,4 · 16,3 · 11,0 · 8,8 · 3,0 · 3,0 · 3,3 · 24,1 |
| Sıfır üretimli saatler | %0,75 | %1,24 |
| Saatlik değişim \|ΔP\| p50 / p95 / p99 (MW) | 0,26 / 2,65 / 4,28 | 0,10 / 2,9 / 5,3 |
| Nisan–Haziran gün içi döngü (MW, en yüksek saat) | 1,9 (18:00) | 4,2 (20:00) |

Bu karşılaştırmanın sapmaları ve sonuçları:
- **Saatlik küçük oynamalar fazladır.** Kaynağı, ABB'ye kalibre ayar kanadı dalgalanmasıdır.
- **Kar erimesinin gün içi döngüsü zayıftır.**
- **Sonuç adım boyuna bağlı değildir.** 60, 10 ve 2 dakikalık adımlarda kapasite faktörü 0,52 / 0,54 / 0,51 çıkar (dört tohum); fark tohumlar arasındaki yayılımın içindedir.
- **Kalibrasyon ancak saatlik ortalamayla karşılaştırılır.** Aç-kapa çevrimindeki bir ünite saatin bir kısmında çalışır, bu yüzden simülasyon EPİAŞ verisiyle ancak saatlik ortalama alınarak karşılaştırılabilir.

`hes-b` henüz kendi referans santraline sahip değildir. Şimdilik 2 × 11 MW'lık daha küçük bir santral olarak, aynı nehrin %85'iyle çalışır.

**Ünite fiziği.** Titreşim, açıklık bandına göre ortalama / standart sapma (mm/s). Referans, sensörün donmadığı 2015 satırlarıdır:

| Açıklık | Simülatör | Referans (satır) |
| --- | --- | --- |
| 0–0,3 | 1,38 / 0,15 | 1,30 / 0,12 (1.519) |
| 0,3–0,4 | 1,72 / 0,18 | 1,77 / 0,17 (170) |
| 0,4–0,5 | 2,21 / 0,29 | 2,26 / 0,34 (559) |
| 0,5–0,6 | 2,48 / 0,28 | 2,46 / 0,29 (118) |
| 0,6–0,8 | 2,54 / 0,26 | 2,64 / 0,64 (30) |
| 0,8–0,9 | 2,29 / 0,18 | 2,34 / 0,14 (38) |
| 0,9–1 | 1,88 / 0,18 | 1,78 / 0,15 (26) |

Titreşim eskiden açıklıkla doğrusal artıyordu (0,83 + 2,60 · açıklık). Bu, tam yükte 3,4 mm/s ortalama veriyordu; p99 değeri 3,39 mm/s'ydi, referansta 2,79. Bant eğrisi kalibrasyonda kullanılmayan 2016 verisinde hatayı 0,48'den 0,43 mm/s'ye indirir.

Bilinen sapmalar:
- **Genel yüzdelikler doğrudan karşılaştırılamaz.** Simülatörde titreşim p99 / p99,9 3,03 / 3,27 mm/s'dir, referansta 2,79 / 3,68. Ama referansın titreşim satırları çoğunlukla düşük açıklıktadır (p50 0,23), simülatör ise orta yükte daha uzun kalır (p50 0,43).
- **Referans orta bantta seyrek sıçramalar içerir** (0,5–0,8 bandında p99 3,6–4,0 mm/s). Simülatörün gürültüsü normal dağılımlıdır ve bunları üretmez.
- **0,6–0,8 bandının saçılması varsayımdır.** Referansta bu bantta yalnız 30 satır vardır. Saçılma bu yüzden komşu banttan alınmıştır (0,28); 2016 verisi bu bantta 0,34 gösterir.
- Bu tablonun simülatör sütunu, ayrı bir 120 günlük koşudan gelir: eski modelle (2026-12-01), 15 Nisan'dan başlayan, tohum 1. Bant eğrisi değişmediği için sayılar geçerlidir.

## RES

`res-a`, karada kurulu bir rüzgâr santralidir: on iki × 2,0 MW türbin (24 MW), tek şebeke bağlantısı.

Boyutlar gerçek bir referans santralden alınmıştır:
- 12 × 2 MW sınıfı türbin (90 m rotor, 4 m/s'de devreye girer),
- kurulu güç 24 MW.

Referans santral, Ege'de 2010'dan beri aynı filoyla çalışan bir rüzgâr santralidir; kaynaklar `plants/res/calibration.py` içindedir. Göbek yüksekliği (~80 m) kaynaklarda yazmadığı için varsayımdır.

Sinyal tanımları [RES modelinde](res/model.py) yer alır.

| Ekipman | Sinyaller |
| --- | --- |
| `wtg-N` (türbin) | işletim durumu (0 duruş, 1 hazır, 2 üretimde), aktif güç (MW), nasel rüzgâr hızı (m/s) ve yönü (°), nasel konumu (°), rotor devri (rpm), kanat hatve açısı (°), dişli kutusu yağ, jeneratör ön yatak ve stator sıcaklıkları (°C), güç aktarma ivmesi (mm/s², titreşim göstergesi) |
| `meter-1` (sayaç) | santral net aktif gücü (MW) |
| `ambient-1` | saha hava sıcaklığı (°C) |

"Hazır" durumu, türbinin sağlam olduğu ama rüzgârın üretime yetmediği ya da fırtına sınırını aştığı anlamına gelir. yont.io'da türbinler `generator` türünde kaydedilir; portföy görünümü kapasiteyi bu türden okur.

Model üç katmandır:

1. **Rüzgâr (`plants/res/wind.py`).** Bütün türbinler aynı santral rüzgârını görür. Bu rüzgârın bileşenleri:
   - aylık ortalama ve aya göre değişen Weibull şekli; temmuz meltemi en düzenli aydır,
   - iki hızda kalıcılık: hava sistemleri ~1,5 günde, kısa dönemler ~10 saatte söner,
   - mevsime göre gün içi döngü; yazın rüzgâr şafakta en güçlü, öğlen en zayıftır.
2. **İşletme ve santral (`plants/res/model.py`).**
   - Şebeke kaybı bütün santrali durdurur (yılda 17).
   - Kısa duruşlar tek türbini durdurur (türbin başına yılda ~66, ortanca 25 dk).
   - Uzun onarımlar tek türbini haftalarca durdurur (türbin başına yılda ~0,1, ortanca 10 gün).
   - Sayaç, türbinlerin toplamından %1,5 kablo ve trafo kaybını düşer.
3. **Türbin.** Makine davranışı gerçek bir referans santralin (Kelmarsh, 6 × Senvion MM92, Zenodo 10.5281/zenodo.16807551, CC BY 4.0) 2017 SCADA ve duruş kaydına kalibre edilmiştir:
   - güç, ölçülen eğriyi izler; saçılması "etkin rüzgâr hatası" olarak modellenir,
   - devir ve hatve açısı rüzgâra göre ölçülen eğrileri izler; türbin 20 m/s'nin üstünde fırtına duruşuna geçer,
   - sıcaklıklar hava sıcaklığını ve yükü gecikmeyle izler; yağ soğutucusu dişli kutusu yağını ~60 °C'nin altında tutar,
   - güç aktarma ivmesi yükle birlikte artar.

   MM92 ile referans santralin türbininin özgül gücü (rotor alanına düşen nominal güç) neredeyse aynıdır (308 / 314 W/m²). Bu yüzden birim başına eğriler taşınabilir.

Rüzgâr ve işletme katmanları, referans santralin EPİAŞ Şeffaflık Platformu'ndaki 2019–2024 saatlik üretimine kalibre edilmiştir (52.608 saat, on iki türbinin tamamı hizmette).
- Aylık rüzgâr dağılımı, güç eğrisi tersine çevrilerek üretimden geri hesaplanır.
- Kalıcılık sabitleri, otokorelasyona göre ızgarada aranır.
- Aylık ortalamalar benzetimle yeniden ölçeklenir.

 2025 kalibrasyona alınmaz: o yıl bir türbin bütün yıl devre dışıdır ve üretim 21,8 MW'ı geçmez.

6 yıllık koşunun karşılaştırması (10 dakikalık adım, saatlik ortalama, tohum 1; 2026-12-03):

| Ölçüt | Simülatör | Referans santral |
| --- | --- | --- |
| Yıllık kapasite faktörü | %28–34 | %28–35 |
| Mevsim ortalaması (MW), kış / ilkbahar / yaz / sonbahar | 9,6 / 6,9 / 6,6 / 6,0 | 9,3 / 7,3 / 7,2 / 6,1 |
| Otokorelasyon 1 / 3 / 6 / 12 / 24 / 72 sa | 0,95 / 0,81 / 0,67 / 0,49 / 0,32 / 0,12 | 0,95 / 0,83 / 0,69 / 0,52 / 0,34 / 0,09 |
| Üretim dağılımı (kapasitenin %10'luk dilimleri, %) | 39,0 · 12,8 · 8,9 · 6,9 · 5,5 · 5,2 · 4,8 · 4,7 · 5,6 · 6,5 | 39,5 · 11,9 · 8,5 · 6,6 · 5,3 · 4,9 · 4,5 · 4,8 · 6,3 · 7,7 |
| Sıfır üretimli saatler | %17,9 | %18,3 |
| Saatlik değişim \|ΔP\| p50 / p95 / p99 (MW) | 0,96 / 5,63 / 8,33 | 0,92 / 5,65 / 8,82 |
| Yaz gün içi döngüsü (MW): en yüksek / en düşük | 7,2 (04–06) / 5,4 (11–12) | 8,3 (06) / 5,7 (12) |
| Tepe üretim p99,9 (MW) | 23,6 | 23,9 |

Bu karşılaştırmanın sapmaları ve sonuçları:
- **Aylık ortalamalar tek tohumda oynaktır.** Örneğin eylülde simülatör 7,4 MW, referans 5,8 MW verir. Uyum iki tohumla yapıldı; bu tohumların ortalaması her ayda veriye 0,1 MW içinde oturur. Referansın kendi yıllık kapasite faktörü de %28 ile %35 arasında oynar.
- **Yaz döngüsünün genliği biraz düşüktür** (1,8 MW, referansta 2,6 MW).
- **72 saatlik bellek biraz fazladır** (0,12, referansta 0,09).
- **Kısıntı modellenmedi.** Referansın saatlerinin yalnız %0,45'inde, kısıntıyı andıran düz bölgeler var.

`res-b` henüz kurulmadı. Adayı, 25 MW'lık bağlantı sınırıyla çalışan ve kara iklimindeki bir santraldir (bkz. yapı taslağı).

**Türbin fiziği.** Kelmarsh'ın kendi iklimindeki bir yıllık koşuyla karşılaştırması (2026-12-01; rüzgâr katmanı değişti, makine modeli aynı kaldı):

| Ölçüt | Simülatör | Kelmarsh |
| --- | --- | --- |
| Türbinler arası rüzgâr korelasyonu | 0,915 | 0,915 |
| Yaw hatası p5 / p95 (°) | −15,1 / 15,5 | −13,5 / 15,1 |
| 7 m/s'de güç p10 / p50 / p90 (kW) | 551 / 675 / 821 | 568 / 677 / 807 |
| 10 m/s'de güç p10 / p50 / p90 (kW) | 1549 / 1761 / 1903 | 1609 / 1760 / 1910 |
| Duruşta geçen süre | %1,9 | ~%1,7 |
| Dişli kutusu yağı p50 / en yüksek (°C) | 53,8 / 59,9 | 54,0 / 59,9 |
| Güç aktarma ivmesi p50 / p99 (mm/s²) | 59,7 / 206,7 | 57,4 / 205,8 |
| Stator, tam yükte ortanca / p99,9 (°C) | 73,7 / 83,9 | 81,0 / 94,8 |

Bilinen sapmalar:
- Stator sıcaklığı tam yükte referanstan ~7 °C düşüktür.
- Hava sıcaklığı varsayımdır (iç Ege, ocak ~7, temmuz ~26 °C). Sıcaklık modelleri Kelmarsh'ın serin ikliminde kalibre edildi; yazın daha sıcak havada dışa taşıma yapılıyor.
- Haritadaki koordinat yalnız gösterim içindir.

## JES

`jes`, ikili çevrimli (ORC) bir jeotermal santraldir. 12,3 MW gücündedir ve tek jeneratörü vardır. Çevrimin yapısı:
- iki basınç kademesi ve n-pentan,
- hava soğutmalı kondenserler,
- kuyu başında ayırıcısı olan üç artezyen kuyu.

Çevrim fiziği, gerçek bir referans santralin açık durum tablosundan gelir (Processes 13(10):3063, CC BY). Santral katmanı aynı santralin EPİAŞ 2019–2023 saatlik üretimine kalibre edilmiştir. 2024–2025 saha düşüşü kalibrasyona alınmaz. Kaynaklar `plants/jes/calibration.py` içindedir. Sinyal tanımları [JES modelinde](jes/model.py) yer alır.

| Ekipman | Sinyaller |
| --- | --- |
| `well-1..3` (üretim kuyusu) | durum, debi (t/h), kuyu başı basıncı (bar), kuyu başı sıcaklığı (°C), kalsit inhibitörü dozlama debisi (L/h) |
| `brine-1` (akışkan hattı) | santral girişi debi, sıcaklık ve basınç; eşanjör basınç farkı (kPa); reenjeksiyon sıcaklığı |
| `turbine-1`, `turbine-2` (kademe I ve II) | giriş basıncı (kPa) ve sıcaklığı; n-pentan debisi (türetilmiş, kg/s) |
| `condenser-1`, `condenser-2` (hava soğutmalı) | yoğuşma basıncı (kPa), yoğuşma sıvısı sıcaklığı, çalışan fan sayısı, fan hızı (%) |
| `generator-1` | durum (0 duruş, 1 devreye alma, 2 üretimde), brüt aktif güç (MW), stator ve yatak sıcaklıkları |
| `meter-1` (sayaç) | net aktif güç (MW; EPİAŞ'ın yayımladığı sayı), iç ihtiyaç gücü (MW) |
| `ambient-1` | saha hava sıcaklığı (°C) |

Üretimi belirleyen şey hava sıcaklığıdır. Santral 0 °C'de ~11,4 MW, 40 °C'de ~6,4 MW üretir. Model üç katmandan oluşur:

1. **Kuyular ve saha.** Kuyuların ortak bir yavaş saha süreci vardır (τ 60 gün). Bu süreç üretim sapmasının haftalık belleğini verir. Her kuyunun ayrıca kendi kısa gezinmesi vardır. Kuyu kesintileri yılda ~25 kez olur: kuyunun debisi %20–70'ine iner, kuyu başı basıncı yükselir, sıcaklığı düşer. Her kuyuya sabit debiyle kalsit inhibitörü basılır (~1,2 L/h, varsayım). Pompa durursa kuyu içinde kabuk birikir ve kuyu her gün verimliliğinin bir kısmını yitirir (`Well.scaling`, varsayılan %4/gün). Kabuk dozlama yeniden başlayınca da kalır. `JesPlant.interference` bütün kuyuların debisini birlikte düşürür (saha çapında bir değişiklik, örneğin yeni bir kuyunun girişimi). Santral duruşları yılda ~4 kez olur; ardından 45 dakikalık devreye alma gelir.
2. **ORC kademeleri (`plants/jes/cycle.py`).** n-pentan doyma eğrisi NIST'ten alınmıştır. Türbin işini giriş ve yoğuşma basınçlarının oranı belirler. Kondenser ε-NTU ile hesaplanır. Fanlar hız kontrollüdür: soğukta yavaşlar ve yoğuşma basıncını en düşük değerde (78,9 kPa) tutar. Fan gücü hızın küpüyle değişir.
3. **Santral (`plants/jes/model.py`).** Brüt güç kurulu güçle sınırlıdır. Net güç, brüt güçten besleme pompaları, fanlar ve diğer iç tüketim düşülerek bulunur. Kondenser havası 2 saat gecikmeli hava sıcaklığıdır; öğleden sonra güneş buna 2 K ekler.

Gerçek hava kaydı (Open-Meteo, 2019–2023) tekrar oynatılarak yapılan karşılaştırma (10 dakikalık adım, tohum 1 ve 2; 2026-12-08):

| Ölçüt | Simülatör | Referans santral |
| --- | --- | --- |
| Tepe üretim p99,9 (MW) | 11,46 | 11,59 |
| Hava sıcaklığına göre ortanca üretim, 0–40 °C | 0,25 MW içinde | 11,38 (0 °C) … 6,41 (40 °C) |
| Aylık ortalama | 0,4 MW içinde | 7,8 (temmuz) … 10,8 (ocak) |
| Saatlik R², normal çalışma | 0,64 / 0,51 | — |
| Zarftan sapma: std. sapma, otokorelasyon 1 / 24 / 168 sa | 0,066; 0,86 / 0,64 / 0,56 | 0,069; 0,85 / 0,63 / 0,52 |
| Duruşlar / düşüşler, yılda | 3 / 33 | 4,2 / 45 |
| Saatlik \|ΔP\| p50 / p99 (MW) | 0,13 / 1,15 | 0,16 / 0,92 |

 Bilinen sapmalar:
- Kuyu kesintileri az ve derin kalır.
- −3 ile 1 °C arasında üretim 0,1–0,2 MW düşüktür.
- Fan sayısı ve hız kontrolü varsayımdır; bu, EPİAŞ'ın kış bandını açıklayan tek seçenektir.

Gerçek hava kaydı `plants.jes.model.recorded_weather(path)` ile oynatılır (`time,air_t,precip` sütunlu CSV).

**Vaka: üretim kuyusunda debi düşüşü (`plants/jes/cases.py`).** Bir kuyunun debisi düşüp düşük debi alarmı açıldığında ilk hangi saha kaydına bakılır? Modül dört nedenden birini enjekte eder: kısma ya da ayırıcı (`choke`), inhibitör durunca kuyu içi kalsit kabuğu (`bore_scaling`), saha çapında düşüş (`field`), düşük okuyan debimetre (`flowmeter`). Alarm, son saatin ortalaması kuyunun referans haftası ortancasının %85'inin altına inince açılır (varsayım). Neden, referans haftasından 0–72 saat sonra başlar; böylece paket başlangıç zamanını ele vermez. Alarm anındaki okumalar, yont.io'nun C01 deneme paketine benzer bir pakette toplanır. Neden yalnız cevap anahtarındadır. `first_look` kayıtları sırayla okur. Önce kuyunun kuyu başı basıncını, ölçülen debinin sabit kısmada gerektirdiği basınçla karşılaştırır. Basınç debiyi izlemediyse santral giriş debisine ve kuyu sayaçlarının toplamına bakar: aradaki fark açıldıysa debimetre arızasıdır, açılmadıysa kısmadır. Basınç debiyi izlediyse önce kuyunun inhibitör kaydına, sonra diğer kuyulara bakar. 120 epizotta (tohum 1) hiçbir yanlış neden çıkmadı. Saha düşüşünün 2 epizodunda diğer kuyular alarm anında henüz yeterince düşmemişti; bunlar `unresolved` kaldı. `tests/plants/test_jes_cases.py` bu ayrımı denetler.

```sh
uv run --locked python -m plants.jes.cases --episodes 40 --out .local/cases/jes-well-flow-drop
```

Çıktılar: `features.csv` (epizot başına alarm anındaki özellikler ve neden), `packets.jsonl` (okumalar, neden yok) ve `labels.jsonl` (cevap anahtarı).

**3B sahne.** `uv run --locked --group assets python -m plants.build --plant jes --site jes` ile üretilir (bkz. `plants/viewer/README.md`). Arazi Copernicus DEM, yollar, dereler ve 154 kV hattı OSM'den alınır. Bunlar Alaşehir ovasında, bağ parselleri arasında yer alır. Konum bir varsayımdır: sahanın yolu ile hattı arasındaki düz alan seçildi (`plants/jes/site.py`). Yerleşim `plants/jes/layout.py` içindedir: iki hava soğutmalı kondenser (14 + 10 fan, 9,1 m), türbin-jeneratör, eşanjör dizileri, üç üretim kuyusu ve bir reenjeksiyon kuyusu. Kondenser fanları `fan_speed` sinyaliyle döner.

Borulama süreç akışını izler (`plants/jes/piping.py`). Brine üç kuyudan seperatörlere, oradan kollektöre gider. Sonra sırayla buharlaştırıcı I'den ve buharlaştırıcı II'den geçer. Ardından iki ön ısıtıcıya ayrılır, reenjeksiyon pompalarında birleşir ve reenjeksiyon kuyusuna iner. Buharlaştırıcı II'de ayrılan gaz tahliye bacasına gider. Her kademenin n-pentanı kapalı bir çevrimdir: besleme pompaları, ön ısıtıcı, buharlaştırıcı, türbin, kondenser ve kondensat tankı. Kademe I'de besleme hattı ve türbin egzozu reküperatörden de geçer. Her hat adlı bir nozuldan başlar ve adlı bir nozulda biter. Yüksek hatlar dikmelere ya da boru rafına oturur. `tests/plants/test_jes_piping.py` şunları denetler: açık nozul ya da portundan kayık hat ucu yoktur, hiçbir boru başka bir borudan ya da ekipmandan geçmez, brine yolu ve iki ORC çevrimi kapanır. Köşeler dairesel dirsek olarak çizilir: yer varsa uzun yarıçaplı (1,5D), yoksa daha dar. Her köşede en az kısa yarıçaplı (1D) bir dirseğe yer olmalıdır; test bunu da denetler. 154 kV hattının kuleleri OSM noktalarına dikilir. Bir açıklıkta alt faz yere 8 m'den fazla yaklaşırsa, en alçak noktanın yakınına bir kule eklenir (`line_towers`, `LINE_CLEARANCE`; 8 m bir varsayımdır).

## Senaryolar ve cevap anahtarı

`SensorDrift`, `StuckSensor`, `DataGap` ve `Degradation` ölçümü kendi zaman pencerelerinde değiştirir. Her senaryo, neyin ne zaman eklendiğini söyleyen bir etiket üretir. Etiketler kuralları, modelleri ve ajanları puanlamak için kullanılan cevap anahtarıdır. Telemetriyle birlikte gönderilmez.

`--demo-scenarios` her tesis için üç senaryo ekler:

| Tesis | Gelişen arıza | Donan kanal | Veri boşluğu |
| --- | --- | --- | --- |
| HES | `generator-1` yatak sıcaklığı ve titreşimi artar | `generator-2` titreşimi, 4 sa | Bütün santral, 2 sa |
| RES | `wtg-2` dişli kutusu yağı +6 °C, güç aktarma ivmesi +40 mm/s² | `wtg-4` rüzgâr hızı (buzlanmış anemometre), 6 sa | Bütün santral, 2 sa |
| JES | `condenser-1` yoğuşma basıncı +8 kPa (kirlenme) | `brine-1` reenjeksiyon sıcaklığı, 6 sa | Bütün santral, 2 sa |

RES'teki donan anemometre, ajan için iyi bir denetim sorusudur: rüzgâr hızı sabit kalırken güç değişmeye devam eder.

## Ajan sözleşmesi

SantralPilot AI gibi ajanlar simülatörü değil, yont.io'yu sürer. Simülatör, ajanın içinde çalıştığı ve sınandığı sahadır. Bu yüzden üç kural vardır:

1. **Ajan veriyi yalnız yont.io'dan okur.** Telemetri yont.io'nun normal alım hattından girer. Her mesaj yont.io'nun `Measurement` modelinden geçer; bu, testlerde gerçek modelle doğrulanır. Model bilinmeyen alanları reddettiği için mesaja ek alan konmaz.
2. **Sinyalin anlamı katalogdadır.** `--catalog` dosyası her sinyali bir kez tanımlar:
   - Türkçe ve İngilizce açıklama,
   - birim,
   - tür: `measured` (ölçülen), `derived` (hesaplanan; debi gibi) veya `state` (durum kodu),
   - normal çalışma aralığı.

   Bu katalog yont.io sözlüğüne **sinyal tanımı** olarak yüklenir (aşağıda "Sözlüğe yükleme"). Ajan "bu sinyal nedir, ölçülmüş mü, normali ne" sorusunu `GET /api/v1/dictionary` yanıtındaki `signals` listesinden cevaplar. Normal aralık alarm eşiği değildir; eşikler yont.io kurallarına aittir.
3. **Cevap anahtarı ajandan saklanır.** `--labels` dosyası yalnız değerlendirici içindir (`"audience": "evaluator-only"`). Yalnız sahibinin okuyabileceği izinlerle yazılır. Telemetri ve katalogla aynı klasöre yazılması reddedilir. Hiçbir ajan aracına bu klasörü okuma yetkisi verilmez.

## Çalıştırma

```sh
uv run --locked python -m plants.cli hes --site hes-a --days 7 --demo-scenarios \
    --out .local/plants/telemetry/hes-a.jsonl \
    --catalog .local/plants/telemetry/hes-a.catalog.json \
    --labels .local/plants/answer-keys/hes-a.labels.json
uv run --locked python -m plants.cli res --site res-a --days 7 --demo-scenarios \
    --out .local/plants/telemetry/res-a.jsonl \
    --catalog .local/plants/telemetry/res-a.catalog.json \
    --labels .local/plants/answer-keys/res-a.labels.json
uv run --locked python -m plants.cli jes --site jes --days 7 --demo-scenarios \
    --out .local/plants/telemetry/jes.jsonl \
    --catalog .local/plants/telemetry/jes.catalog.json \
    --labels .local/plants/answer-keys/jes.labels.json
uv run --locked pytest tests/plants
```

Her telemetri satırı `yont-io/v1/{tesis}/in/{kaynak}/telemetry` için bir mesajdır. Alanları [Sample](core/samples.py) tanımlar. `record_id`, aynı tohum yeniden oynatıldığında tekilleşecek biçimde kararlıdır.

## yont.io filo demosunda (demo-hes)

Filo demosu (`ops/demo/serve.py`) `demo-hes` ünitesini varsayılan olarak referans üreticiyle (`ops/demo/hydro.py`) besler. `YONT_IO_YESILIRMAK_PLANT=1` ile ünite bu santral modelinden beslenir (`ops/demo/yesilirmak.py`):

- Dokuz referans kanal santral fiziğinden üretilir; adları ve birimleri değişmez.
- `generator-1` üzerine 16 ek kanal yazılır: stator sıcaklığı, yatak titreşimi, rezervuar girişi, dolusavak kapakları, soğutma suyu, hava durumu vb.

Bu ayar kapalı başlar, çünkü HES model izlemesinin C01 ve C02 paketleri referans üreticiyle eğitildi. Santral modelinde arızalar yine yakalanıyor, ama C01'in sağlıklı pencerelerinde yanlış alarm oranı %5,8'den %8,7'ye çıkıyor.

## yont.io'ya canlı yayın (MQTT)

Simülatör, yont.io'ya mevcut raporlama bağlayıcıları gibi bağlanır. `sim` kaynağı olarak, `{tesis}.sim` sertifikasıyla, `yont-io/v1/{tesis}/in/sim/telemetry` konusuna QoS 1 ile yayın yapar. Alım hattının uygulama alındılarını `yont-io/v1/{tesis}/receipt/sim` konusundan sayar.

**yont.io tarafındaki değişiklikler:**
- `ops/broker/acl`: `hes-a.sim` kullanıcısı eklendi.
- `ops/bin/prepare`: `hes-a.sim` sertifikasını üretir.
- `ops/relay.py`: `sim` kaynağını kabul eder.

Kaynağın hangi ekipmanı bildirebileceğine yine broker ACL'si ve `sw_source` kaydı karar verir.

**Tam sentetik profilde çalıştırma:**

```sh
ops/bin/prepare
ops/bin/compose up -d --wait
uv run --script plants/publish.py package --out ops/.local/plants/hes-a.package.json
. ops/bin/edge-env
export YONT_IO_PACKAGE_FILE="$PWD/ops/.local/plants/hes-a.package.json"
edge/target/debug/yont-io-edge status pg-report   # boş kuyruğu önceden oluşturur
ops/bin/services                                 # ayrı terminalde açık kalır
```

Ayrı bir terminalde, `. ops/bin/edge-env` yükledikten sonra:

```sh
# Bir günlük geçmişi hızlıca doldurur
uv run --script plants/publish.py run --start 2026-11-30T17:00:00+00:00 --days 1 --step-seconds 60 --speed 0

# Gerçek zamanlı yayın, 10 saniyede bir
uv run --script plants/publish.py run --step-seconds 10 --speed 1
```

Notlar:
- **Kurulum paketi:** Simülatörün ekipmanını (`generator-1..2`, `turbine-1..2`, `intake-1`, `forebay-1`, `meter-1`, `ambient-1`) yont.io'ya kaydeder ve `sim` kaynağına bu ekipmanlar için izin verir. Paket, API ilk açıldığında okunur. `intake`, `forebay` ve `meter` türleri yont.io'da henüz denenmedi.
- **Paket boyutu:** Broker en fazla 128 KB'lık paket kabul eder (`max_packet_size`). Yayıncı bu yüzden paketleri ~100 KB ile sınırlar.
- **Boş kuyruk sorunu:** İki bağlayıcı boş kuyruğu aynı anda oluşturmaya çalışınca SQLite "database is locked" hatası verir. `yont-io-edge status` komutu kuyruğu önceden oluşturarak bunu önler.

## Sözlüğe yükleme

yont.io sözlüğünde artık üç tür kayıt var:
- **Sensör eşlemeleri:** Hangi sensör, hangi birim ve dönüşüm.
- **KPI tanımları.**
- **Sinyal tanımları:** Sinyalin anlamı, türü, normal aralığı, hesaplama yöntemi ve durum kodları.

Sinyal tanımları `signal_versions` tablosunda revizyonlu tutulur. Sensör eşlemeleri gibi geçerlilik aralığı ve `known_at` sorgusu vardır: bir ajanın geçmişte verdiği cevap, o anda bilinen tanımla yeniden üretilebilir. Yazma yetkisi yalnız `fde` ve `admin` rollerindedir (`POST /api/v1/dictionary/signals`). Okuma, ekipmanı görebilen herkese açıktır. Explorer bu tanımları "Sinyal tanımları" tablosunda gösterir.

Simülatörün kataloğunu yüklemek için, API açıkken:

```sh
set -a; . ops/.local/app.env; set +a
uv run --script plants/dictionary.py --site hes-a --dry-run   # neyin değişeceğini gösterir
uv run --script plants/dictionary.py --site hes-a
```

Yükleyici `engineer` hesabıyla girer. Aynı tanım zaten varsa atlar; değişen tanıma bir sonraki revizyonu yazar. Bu yüzden tekrar çalıştırmak güvenlidir.

**RES'i canlı yayınlamak:** Bir yont.io kurulumu tek tesise bağlıdır (`sw_install`, `YONT_IO_SITE_ID`). Bu yüzden `res-a` ayrı bir yont.io kurulumunda çalışır. Bunun için şunlar gerekir:
- `YONT_IO_SITE_ID=res-a`,
- `YONT_IO_CERT_SITE=res-a` ile üretilmiş sertifikalar,
- `ops/broker/acl` içinde `res-a.*` kullanıcıları,
- `--site res-a` ile yazılmış kurulum paketi.

Yayıncı `--site res-a` seçeneğini kabul eder. Tam profilin `res-a` için hazırlanması henüz yapılmadı.

Henüz yapılmayanlar:

- yeni HES modelinin tam profilde yayını; yeni ekipman türleri, paket ve sözlük henüz yont.io'ya yüklenmedi,
- `hes-b` için kendi referans santrali,
- fiziksel arıza senaryoları; örneğin ızgara tıkanması, bugün yalnız fizikte var, senaryo olarak tetiklenemez,
- `res-a` için tam profil (ayrı kurulum, ACL ve sertifikalar),
- Varsayılan telemetri üreticisini değiştirme.

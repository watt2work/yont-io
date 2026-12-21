# 3B sahne üretim hattı

Her tesis tipi (HES, RES, sonradan GES…) ve her saha aynı tek komutla, aynı adımlardan geçerek
üretilir. Sahne kamuya açık verilerden yeniden kurulmuş bir modeldir: işletmeci adı ve logosu
kullanılmaz, Google Haritalar içeriği hiçbir adımda kullanılmaz.

```bash
uv run --locked --group assets python -m plants.build --plant hes --site hes-a           # final
uv run --locked --group assets python -m plants.build --plant res --site res-a --draft   # hızlı deneme
uv run --locked --group assets python -m plants.build --plant hes --site hes-a --only scene,meshopt,check
uv run --locked python -m plants.viewer.serve --data .local/plants/viewer                # izlemek için
```

| Adım | Ne yapar | Kod |
|---|---|---|
| library | Poly Haven CC0 zemin dokularını tesisin paletine göre renklendirip KTX2 dizilerine paketler; yapı malzemelerini (beton, sıva, sac, çelik) ortak kütüphaneye paketler; lisans kaydını yazar | `plants/assets/terrain.py`, `plants/assets/structures.py` |
| scene | Copernicus DEM + OSM'den gerçek arazi, yapıların yerleşimi, su, bakış noktaları; ardından zemin haritaları (splat/macro/normal) ve bağlam + ufuk halkaları | `plants/<tip>/scene.py` |
| manifest | viewer'ın açtığı `/data/manifest.json` | `plants/build.py` |
| meshopt | geometriyi sıkıştırır (EXT_meshopt_compression + quantisation, ~4 kat küçük); node extras korunur | gltf-transform (`plants/viewer/node_modules`) |
| check | KTX2 doğrulama, viewer'ın ihtiyaç duyduğu extras, dosya boyutları | `plants/build.py` |

`--draft` dokuları hızlı ve düşük kaliteli kodlar (görünüm denemeleri için). Teslim edilen
sahne her zaman `--draft` olmadan üretilir. `--` sonrasındaki argümanlar tesisin sahne
kurucusuna gider (örn. `-- --osm ~/data/osm/baska.json`).

Gerekenler: `toktx` ve `ktx2check` (KTX-Software; `$TOKTX` ya da PATH), Node.js
(`plants/viewer` içinde `npm ci`), `~/data/dem` altında Copernicus GLO-30/GLO-90 karoları,
`~/data/osm` altında saha için Overpass JSON çıktısı, `~/data/polyhaven` altında doku kaynakları.

## Yeni saha eklemek (aynı tip)

1. **Konum (anchor):** sahayı açık veriden bul (DEM + OSM; ÇED dosyası varsa koordinatları).
   Tahmin olan her konumu `ASSUMPTION` diye işaretle. HES için `plants/hes/site.py` →
   `ANCHORS[site] = {"weir": (lat, lon), "tail": (lat, lon)}`.
2. **Tesis parametreleri:** `plants/<tip>/model.py` → `PRESETS[site]` (güç, debi, düşü, ünite sayısı).
3. **Veriler:** DEM karolarını ve OSM çıktısını indir (sahanın ±80 km'si ufuk halkası için GLO-90 ile).
4. **Derle:** önce `--draft`, görünüm tamamsa finalle. `check` adımı geçmeden teslim yok.
5. **Gözle kontrol:** tüm bakış noktalarında ekran görüntüsü (1920×1080), GPU süresi `?stats` ile
   (düşük profil, p50 hedefi < 20 ms, Iris Xe sınıfı dizüstü).

## Yeni tesis tipi eklemek

Bir tipin paketi (`plants/<tip>/`) şunları sağlamalı; HES ve RES örnek olarak alınır:

- `scene.py` → `main(["--site", s, "--out", dir, ...])`; `dir/<site>-site.glb` yazar, zemin
  haritalarını ve halkaları `dir/<site>-terrain/` altına koyar, `0` döndürür.
- `terrain.py` → `GROUND` (zemin katmanları, splat kanal sırası) ve `GROUND_COLOUR`; katman
  ağırlıkları eğim/yükseklik/yapı yakınlığından. Izgara `plants.hes.terrain.axis` ile kademeli
  (yapı çevresinde ince, dışa doğru her hücrede ≤ 1,2 kat büyür) — ani çözünürlük sınırı görünür.
- `rings.py` → bağlam (~±12,5 km) ve ufuk (~±80 km) halkaları; renk haritasına 40 m ölçekli
  benek gömülür (shader'da gürültü maliyeti yok).
- `terrain.py` içinde ayrıca `SOURCES` (zemin → Poly Haven dokusu, tekrar boyu m), `SKY`,
  `ROUGHNESS`; tip `plants/assets/terrain.py` → `plant_library` içine kaydedilir.

Sahnenin viewer'a verdiği alanlar (glTF extras):

| Yer | Anahtar | Anlamı |
|---|---|---|
| sahne | `terrain` | `extent`, `maps`, `library`: zemin malzemesi |
| sahne | `rings` | halka dosyaları (`heights`, `colour`, `normal`) |
| sahne | `viewpoints`, `viewpointNames` | açık görüş hattı denetlenmiş kamera noktaları |
| sahne | `geo`, `datum`, `labels`, `names` | coğrafi çerçeve, yükseklik sıfırı, etiketler |
| sahne | `structures`, `camera` | yapı malzeme kütüphanesi; kamera sınırları (`minDistance`, `floor`; iç mekânda `maxDistance`, `near`, `maxPolar`, `box`, `targetBox`) |
| sahne | `lighting` | iç mekân ışığı: `environment: "room"`, `environmentIntensity`, `hemisphere` [gök, zemin, şiddet], `shadowBox` [x0, y0, z0, x1, y1, z1] (kademesiz tek gölge haritası) |
| düğüm | `part`, `assembly`, `id`, `path`, `info`, `explode`, `shell` | seçilebilir parça; `id` kalıcı kimlik (yoksa viewer `<assembly>/<parça adı slug>` üretir), `path` parça ağacı [montaj, alt montaj, …, parça] (yoksa montaj → ekipman → parça), `explode` ayrıştırma yönü (m), `shell` saydamlaşan gövde, `enclosed` gövde içinde / döşeme altında: yalnız incelemede çizilir |
| düğüm | `equipmentId`, `role`, `bind`, `overlay` | yont.io sinyallerine bağlanan ekipman; `opacity` bağı ilk örneğe kadar `initial` (varsayılan 0) gösterir |
| düğüm | `water` | `{width, flowing, foam, speed}`: akan su şeridi (UV: u karşıdan karşıya, v akış boyunca metre) |
| malzeme | `surface` | yapı kütüphanesi yüzeyi (kit malzemeleri) |

## Yapılar: parça kiti ve malzeme kütüphanesi

Yapılar kutu değil, tesisin ölçülerinden (`plants/<tip>/layout.py`) Python'da kurulan gerçek
geometridir; Blender gerekmez, her saha aynı kodla çıkar.

- `plants/core/kit.py` → `Kit(g, ad, (x, z), yön, ground=, water=, extras=)`: pahlı blok, kiriş,
  silindir, profil uzatma (`prism`). Parçalar (grup, malzeme) başına birleşir: yapı başına
  malzeme sayısı kadar çizim çağrısı. `emit()` sahneye düğüm ekler; `meshes()` yalnız mesh
  yazar (paylaşılan mesh'li kendi düğüm ağacını kuranlar için, örn. RES türbinleri).
- `plants/core/parts.py` → açıklıklı duvar, pencere, kapı, korkuluk, merdiven, izolatör, kafes
  kolon/kiriş/direk, iletken, trafo, çit. RES trafo merkezi de bunları kullanır.
- `plants/assets/structures.py` → 8 CC0 yüzey (`formed_concrete`, `board_concrete`, `slab`,
  `plaster`, `sheet`, `tread`, `paint`, `rust`) tek KTX2 dizisinde. Boyalı yüzeyler nötr gri;
  rengi sahnedeki malzeme verir (`parts.paint(rgb)`), bu yüzden bir çelik katmanı boru, kapı ve
  trafoda farklı renkte kullanılır.
- Her yüzün UV'si metre cinsindendir (duvarda u yatay, v yukarı); `_WEATHER` niteliği (zemin,
  üst kenar, su çizgisi) ile viewer duvar dibine kir, üst kenardan yağmur izi, su altına yosun
  bandı çizer (`static/structures.js`). Gürültü pikselde hesaplanmaz, küçük bir dokudan okunur.
- Sahne `"structures": "library/structures.json"` extras'ını koyar; viewer `surface` taşıyan
  malzemeleri yapı malzemesine çevirir. Ekipman/bağ (`equipmentId`, `bind`) `Kit.group` ile
  ayrı düğüme konur; `level` bağı düğüm konumunu taşıdığı için su yüzeyleri ayrı kutu kalır.
- Beton havuz duvarlarının dibinde arazi ızgarası (2 m yamalar: `axis` aralığına üçüncü değer)
  ve pad seviyesinde beton kenar şeridi birlikte kullanılır; yalnız biri yetmez.

HES'te `plants/hes/structures.py`: Tirol tipi regülatör (dip ızgara, yıkama kapağı, balık
geçidi), çift gözlü çökeltim havuzu, kontrol binası, tünel giriş/çıkış ağızları, yükleme havuzu
(yan savak, eğik ızgara + temizleme makinesi, kapak, havalandırma), savak kanalı, cebri boru
(bilezik, mesnet, ankraj, genleşme), santral binası, kuyruk suyu, şalt sahası, hat.

Viewer kamera sınırları sahneden okunur: `camera.minDistance` (varsayılan 25 m) ve
`camera.floor` (zeminden en az yükseklik, varsayılan 12 m).

## Birden çok sahne: makine salonu

`<site>-*.glb` dosyalarının her biri bir sahnedir; manifest hepsini `scenes` altında listeler,
meshopt hepsine uygulanır. Viewer `?scene=<ad>` ile seçer (varsayılan `site`) ve üst çubukta
diğer sahnelere geçiş düğmesi gösterir.

HES'te `<site>-powerhouse.glb` santral binasının içidir (`plants/hes/hall.py`, sahne
`powerhouse_scene`): kabuk sahadaki binanın aynısı (`structures.powerhouse(interior=True)`),
içinde jeneratör döşemesi ve bodrum, ünite başına jeneratör (soğutucular, üst yatak kolları,
uyarma muhafazası, merdiven, korkuluk), giriş vanası çukurunda küresel vana (by-pass, servomotor,
karşı ağırlık), regülatör yağ ünitesi, altı dolaplık pano sırası, çatı makasları, köprülü vinç,
montaj alanında yedek çark. Ölçüler `layout.py`'den (jeneratör çapı, ünite aralığı, giriş çapı,
bina boyu, kotlar), yerleşim ve renkler genel küçük Francis santrali (ASSUMPTION).

Canlı bağlar: `generator-n` mil başı `unit_state` 2 iken döner (`spin`), stator gövdesi stator
sıcaklığıyla uyarı rengine kayar (`heat`, 75–100 °C), ünite ve pano üstündeki yeşil lambalar
ünite durumunu gösterir (`opacity`). `turbine-n`: giriş vanası ve yağ ünitesi (seçim).

## Bilinçli kararlar (v1)

- **Ağaç yok.** Orman, uzak haritayla renklendirilmiş doku olarak okunur. Denenen tek tek ağaçlar
  (157 bin örnek) düşük profilde +50–65 ms GPU getirdi ve çizgi film gibi göründü; tür dağılımı da
  sahadan sahaya değiştiği için seri üretime uymuyor. Kod rafa kaldırıldı, v1'de yok.
- **Su TSL ile çizilir** (`static/water.js`): akış, köpük, yumuşak kenar; şeritler yataktan geniş,
  kıyılar onları keser.
- **Arazi ile bağlam halkası arası** sınırdan 120–900 m içeride yumuşak geçişle birleşir.

## İnceleme, yürüme ve ajan sürüşü

**İnceleme** (`static/inspect.js`): bir parça ya da etiket seçilir, *İncele* montajı yalnız
bırakır. Panelde parça ağacı (`path` extras'ından; dal aç/kapa, göster/gizle, dalı seçince altındaki
her şey seçilir), *Ayrıştır* (parçalar `explode` yönünde açılır), *Kesit* (görüşe dik düzlem:
*Düşey* bakışın yatay yönüne dik dik düzlem, *Bakış* tam bakış doğrultusuna dik; *Konum* ile
montaj yarıçapı kadar ileri/geri; kesik yarı kameraya bakan yarıdır, kesitte iç yüzler de çizilir)
ve *Gövdeler saydam*. Kesit three 0.187 WebGPU `ClippingGroup` ile: incelenen parçalar inceleme
süresince bu gruba taşınır, çıkınca yerlerine döner. Ünite iç aksamında distribütör tek tek
parçadır: 20 profilli ayar kanadı, 20 kanat kolu, 20 bağlantı kolu, ayar halkası (servo kulaklarıyla),
alt halka, iki servomotor. Her servomotor kendi dalıdır: silindir (kapaklar, gergi saplamaları,
yağ ağızları), piston kolu, salyangoz üstündeki konsol, konum vericisi, yağ hatları.

**Yürüme** (`static/walk.js`): *Yürü* ya da `V`. Göz zeminden 1,7 m; `W A S D` yürü (1,4 m/s),
`Shift` hızlı (3,2 m/s), `C` çömel (göz 1,15 m), fare ile bak (pointer lock; kilit yoksa
sürükleyerek), `Esc` çıkış. İnsan gibi yürür: birkaç adımda hızlanır, bir adımda durur; göz her
adımda hafifçe iner kalkar, baş her iki adımda bir yana salınır (durunca yok), basamakta göz
yumuşak yükselir, küçük bir inişin sonunda dizler kısa bir çöküş alır. Zemin aşağı ışınla bulunur
(0,45 m'ye kadar basamak çıkılır, 1 m'den derin iniş kenar sayılır: çukura, açıklığa düşülmez).
Duvarlar diz, göğüs ve baş hizasındaki ışınlarla bulunur. Duvara yumuşak yaklaşılır, adım boşlukla
birlikte küçülür; çarpıp tek karede durma ya da dur-kalk titremesi yoktur. Duvarın boyunca kalan
hız korunur, yürüyüş kayarak sürer. Kameradan girilince kamera altında ve çevresinde en çok görülen
zemine inilir, bir makinenin ya da vinç kirişinin tepesine değil. Sahada arazi `groundAt`'tan,
yapılar ışınla; su yüzeyine basılmaz. Işınlar girişte bir kez dünya koordinatına alınıp 1 m'lik
plan ızgarasına dizilen üçgenlere atılır, yalnız geçtikleri hücreler denenir: kare başına 1 ms'nin
altında kalır (birleşik ağların her üçgenini denemek 10-25 ms sürüyordu).

**Yörünge sınırları** (`viewer.js`, `limitCamera`): kullanıcının çevirdiği kol (uzaklık ve açılar)
çizilen kameradan ayrı tutulur. Salonda kamera, kolun ucunun salon kamera kutusundaki en yakın
noktasıdır: duvara gelince boyunca kayar ve hiçbir zaman yörüngenin kendisinden hızlı yer
değiştirmez. Eskiden kol görüş çizgisi boyunca kısaltılıyordu; kol duvara sıyırarak geçerken bu,
karede metrelerce sıçrama yapıyordu. Sahada araziyle hedef arasına giren sırt kolu kısaltır, ama
yörünge hızında: hızlı girer, yavaş açılır. Sürükleme, tekerlek ve tuşların kareler arasında
çizilen kameraya yaptığı değişiklik kola aktarılır. Kontrollerin en yakın mesafesi çizilen kameraya
indirilir; böylece duvarın yakına tuttuğu kamerayı kare arasında geri itmezler. Eskiden bu itme
istenen mesafeyi her fare olayında şişiriyordu.

**Dar oda kamerası** (sahne extras `camera.look: "around"`, elektrik odası): kamera uzaktaki bir
noktanın çevresinde dönmez, kendi yerinde döner (sürükle: bak). Tekerlek imlecin altındakine doğru
yürütür, birkaç karede yumuşakça (tek seferde atlamaz) ve önündekine 0,35 m kala durur. Çift tık
tıklanan şeyin bir metre önüne götürür. Yörünge kolu dar odada sürekli duvara çarpıp kamerayı öne
itiyordu.

**Kafes çelik uzaktan** (şalt portali, nakil hattı direkleri): düğümde iki ayrıntı düzeyi
(extras `lod: near | far`, `lodSize` ana çubuk kalınlığı m). Ana çubuk ekranda 1,5 pikselden
inceyse viewer çubukları gizler, yerine kafesin dört yüzünü yarı saydam siluet olarak çizer
(`lattice-far` malzemesi); ince çubuklar uzakta kırık, titreşen çizgilere dönüşüyordu.

**Komut API'si** (`static/api.js`, katalog `static/commands.json`): `state`, `scenes`,
`open_scene`, `viewpoints`, `go_to`, `set_camera`, `equipment`, `parts`, `tree`, `select`,
`inspect`, `explode`, `section`, `show`, `walk`, `labels`, `values`, `screenshot`. Üç yoldan çalışır:

```bash
# sayfada (geliştirici konsolu, test)
await viewer.api.run('inspect', { id: 'unit-1/guide-vane-07' })
# HTTP: serve.py komutu açık viewer'a SSE ile iletir, sonucu döndürür
curl -s localhost:8765/agent/command -H 'Content-Type: application/json'   -d '{"command": "section", "args": {"cut": true, "mode": "vertical"}}'
# MCP (stdio, bağımlılıksız): araçlar viewer_<komut>
uv run --locked python -m plants.viewer.mcp --viewer http://127.0.0.1:8765
```

SantralPilot gibi yerel bir ajan HTTP'yi ya da MCP'yi kullanır. Komutları en son açılan viewer
sayfası alır; açık sayfa yoksa 503, yanıt gelmezse 504. Yalnız `application/json` kabul edilir
(başka bir sitenin sayfası CORS ön kontrolü olmadan gönderemez); sunucu yalnız 127.0.0.1'i dinler.

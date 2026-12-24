# yont.io

**Kendi yapay zekânı şekillendir.**

**Your Own Neural Toolkit for Industrial Operations**

Endüstriyel işletmeler için açık kaynak yapay zekâ araç seti.

[English](README.md) · [Başlayın](#başlayın) · [Dijital ikizler](#dijital-ikizler) · [Apache 2.0](LICENSE) · [Kaynaklar](NOTICE)

Kendi donanımınız üzerinde çalışan endüstriyel yapay zekâ sistemleri kurun. Bir tesisi üç boyutlu inceleyin ve sentetik ölçümlerle üretim seçeneklerini karşılaştırın.

`Açık Kaynak`  `Apache 2.0`  `Yerel Kurulum`  `Endüstriyel Yapay Zekâ`

![yont.io Türkçe giriş ekranı ve hidroelektrik santrali kesiti](docs/images/yont-io-tr.png)

## Başlayın

Git, Python 3 ve Compose v2 içeren Docker gerekir. İlk kurulumda bağımlılıklar indirilir, veritabanı eklentileri, portal ve Rust analiz servisi derlenir. Terminalde şu komutları çalıştırın.

```sh
git clone https://github.com/watt2work/yont-io.git
cd yont-io
./scripts/fleet-stack up -d --build --wait --wait-timeout 330
```

[Yerel portalı açın](http://127.0.0.1:8080/?lang=tr). **Başlayın** düğmesi [havza çalışmasını](http://127.0.0.1:8080/santralpilot/basin?lang=tr) açar. [Batarya dijital ikizini](http://127.0.0.1:8080/twins/battery?lang=tr) de inceleyebilirsiniz. Bu iki örnek hesap, GPU veya dil modeli indirmesi gerektirmez.

Filo için `operator` veya `engineer` hesabını kullanın. İlk çalıştırmada oluşturulan `.local/fleet.env` dosyasında bu hesapların parolaları sırasıyla `OPERATOR_PASSWORD` ve `ENGINEER_PASSWORD` alanlarında bulunur. Dosya Git kapsamının dışındadır. Dosyayı gizli tutun ve veritabanı birimleriyle birlikte saklayın.

```sh
./scripts/fleet-stack ps
bash scripts/yont-io-smoke.sh http://127.0.0.1:8080
./scripts/fleet-stack down
```

İkinci komut ölçümlerin yenilendiğini ve eski katalog adreslerinin kapandığını kontrol eder. Son komut, veritabanı birimlerini koruyarak kurulumu durdurur. Yeniden başlatmak için `./scripts/fleet-stack up -d` kullanın.

## Artifacts

[Teknoloji vakaları](web/src/artifacts/scenarios/) hidroelektrik, güneş, rüzgâr, kombine çevrim ve dolaşımlı akışkan yataklı kazanlar için 79 sentetik örnek içerir. Her vakada iki ölçümü karşılaştırın ve farkı incelemek için önerilen yöntemi okuyun. Vaka adı, kod veya ölçümle arama yapabilirsiniz. **Karıştır** filtreye uyan vakaların sırasını değiştirir. Örneğin `PV-STRING` koduyla dizi akımı karşılaştırmasına dönebilirsiniz.

Dört [HES hesabında](web/src/artifacts/hydro-exercises.ts) girdileri değiştirip sonucu görebilirsiniz. Vakalar ve hesaplar tarayıcıda çalışır, tesis verisi kullanmaz. Önceki katalog ve ona dayanan modeller kaynak ve paylaşım izinleri incelenmek üzere yayından çekildi. [Kurulum notları](docs/installation.md#artifacts) geçişi açıklar.

## Dijital ikizler

[Örnek filoda](ops/demo/fleet.json) altı tesis ve 28 ekipman bulunur. **Map → Atlas → Plants** yolunu izleyerek tesisten ekipmana geçin. **Trend** ile ölçüm geçmişini, **Events** ile alarm kayıtlarını inceleyin.

| Tesis | Sentetik model |
| --- | --- |
| Yeşilırmak HES | 60 MW hidroelektrik ünitesi ve rezervuar |
| Ege RES | 12 adet 2 MW rüzgâr türbini |
| Konya GES | 40 MW güneş, 10 MW / 20 MWh batarya ve üç trafo |
| Trakya Termik | 100 MW termik ünite |
| İç Anadolu BESS | 4 adet 2,5 MW / 5 MWh batarya bloğu ve dört trafo |
| Gediz JES | 12,3 MW ikili çevrimli jeotermal ünite |

[Tesis modelleri](plants/README.md) kalibrasyon verilerini ve varsayımları açıklar. Tesislerin ölçümleri sentetiktir. Model sonuçları sahada ayrıca doğrulanmalıdır. SantralPilot AI mühendislik incelemesine yardımcı olur. Tesise kumanda yetkisi vermez.

## İşletmenize uyarlayın

[Kurulum kılavuzu](docs/installation.md) ağ ayarlarını, testleri, tesis yapılandırmasını ve isteğe bağlı model servislerini anlatır. Varsayılan kurulum yalnızca yerel makinede dinler. Gerçek verileri bağlamadan önce kimlik doğrulama, veri erişimi, ağ yalıtımı ve yedekleme düzenini gözden geçirin.

Özgün kod ve belgeler [Apache 2.0](LICENSE) ile yayımlanır. Diğer materyallerin koşulları [NOTICE](NOTICE), [lisans dizini](web/public/licenses/) ve [model kataloğunda](models/catalog.json) yer alır. Model ağırlıkları ve müşteri kayıtları pakete dahil edilmez.

*Bir Watt2Work açık kaynak projesi.*

# yont-io

`watt2work/yont-io`, kendi altyapınızda çalıştırabileceğiniz yont.io uygulamasının herkese açık deposudur. Watt2Work, [ortak çekirdeği](CONTRIBUTING.md#shared-core-releases) burada ve demo deposunda birlikte günceller. SantralPilot AI geliştirmeleri, sentetik filo verileri ve demoya özgü dijital ikizler ekibin özel çalışma alanında kalır.

**Kendi yapay zekânı şekillendir.** · Your Own Neural Toolkit for Industrial Operations

[English](README.md) · [Başlayın](#başlayın) · [SantralPilot AI’ı deneyin](https://yont.io/santralpilot/basin?lang=tr) · [Apache 2.0](LICENSE) · [Kaynaklar](NOTICE)

yont.io ile tesisinizin ekipmanlarını, ölçümlerini ve alarmlarını kendi donanımınızda izleyin. Bir ölçümün zaman içindeki değişimini inceleyin ve bakım kararlarını ekibinizle değerlendirin. Arayüz Türkçe ve İngilizce çalışır.

**Yeni kurulum boş başlar.** Hangi ekipmanı ve veri kaynağını tanımlayacağınıza siz karar verirsiniz. Kurulum için Watt2Work hesabı açmanız veya yapay zekâ modeli indirmeniz gerekmez.

## Başlayın

Git, Python 3 ve Compose v2 içeren Docker gerekir. İlk kurulumda portal, veritabanı eklentileri ve Rust analiz aracı derlenir. Terminalde şu komutları çalıştırın.

```sh
git clone https://github.com/watt2work/yont-io.git
cd yont-io
./scripts/site-stack up -d --build --wait --wait-timeout 330
```

[Yerel portalı açın](http://127.0.0.1:8080/?lang=tr). `operator` veya `engineer` hesabıyla giriş yapmak için `.local/site.env` dosyasındaki ilgili `OPERATOR_PASSWORD` veya `ENGINEER_PASSWORD` değerini kullanın. Bu dosya ilk açılışta üretilir. Gizli tutun ve veritabanı yedekleriyle birlikte koruyun.

Girişte henüz bir tesis tanımlanmadığını göreceksiniz. Hazır olduğunuzda [yerel tesis paketinizi ekleyin](docs/installation.md#register-your-equipment). Aşağıdaki komutlarla servisleri kontrol edebilir ve veritabanı birimlerini koruyarak kurulumu durdurabilirsiniz.

```sh
./scripts/site-stack ps
bash scripts/yont-io-smoke.sh http://127.0.0.1:8080
./scripts/site-stack down
```

Yeniden başlatmak için `./scripts/site-stack up -d` çalıştırın. Mevcut bir kurulumu güncellemeden önce yedek alın ve [geçmiş ölçüm verilerinin taşınması](docs/historian-upgrade.md) bölümünü okuyun.

## Dijital ikizler ve SantralPilot AI

[Watt2Work demosunda](https://yont.io/?lang=tr) sentetik verilerle [bir havzadaki üretim seçeneklerini karşılaştırın](https://yont.io/santralpilot/basin?lang=tr) veya [batarya dijital ikizini inceleyin](https://yont.io/twins/battery?lang=tr). Demo, kurulumunuzdan ayrı çalışır. Sonuçların kendi tesisiniz için geçerliliği ayrıca değerlendirilmelidir.

SantralPilot AI’ı kendi kurulumunuzda kullanmak isterseniz ana sayfadaki **SantralPilot AI için başvur** düğmesini seçin veya [Watt2Work’e yazın](mailto:hello@watt2work.com?subject=SantralPilot%20AI). Açılan e-posta taslağını siz inceler ve gönderirsiniz. Taslağa tesis verisi veya erişim bilgisi eklenmez. Başvuru uzaktan erişim izni vermez. Sonraki veri paylaşımı ve erişim için ayrıca onayınız gerekir.

## Yerel bileşenler

- [Vue arayüzü](web/) ve [FastAPI servisleri](server/yont_io/) çalışma alanını, yetkileri ve denetim kayıtlarını yönetir.
- [Yerel kurulum](compose.yaml) geçmiş ölçümler ile işlem günlüğünü ayrı PostgreSQL servislerinde saklar. Yalnızca portal yerel makineden erişime açılır. Filo simülatörü, örnek sahneler ve SantralPilot deneme servisleri tesis imajına girmez.
- [Ortak çekirdek sürümü](core-release.json) açık kaynak uygulama ve demoda kullanılan kodu eşleştirir. Demo kayıtları bu dağıtıma dahil edilmez. Testler geçici girdilerini kendileri üretir. [Kurulum kılavuzu](docs/installation.md) · [Katkı süreci](CONTRIBUTING.md)

## Lisans

Watt2Work özgün kod ve belgeleri [Apache Lisansı 2.0](LICENSE) ile yayımlar. Diğer bileşenlerin koşulları için [NOTICE](NOTICE), [üçüncü taraf bildirimleri](web/public/licenses/) ve [model kataloğunu](models/catalog.json) inceleyin.

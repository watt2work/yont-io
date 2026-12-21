# yont.io Python kartları

Kart, operatörün seçtiği ekipman ve sinyal için sınırlandırılmış JSON verisi alır. FDE, kaynak ve sürüm özetini onaylar. Uygulama mTLS ile tanınan ayrı işçiye kısa süreli bir iş verir. İşçi Python işlevini gVisor içinde çalıştırır. API kapsamı ve kartın onaylı sürümünü iş alınırken, sonuç yazılırken ve kullanıcı sonucu açarken yeniden denetler.

## Yerel deneme

Apple Silicon geliştirme Mac’inde `sandbox/provision-lima` ayrı bir Linux misafiri hazırlar. Onaylı Linux dağıtımı, gVisor arşiv özeti ve Python kök dosya sistemi bu betikte sabitlenmiştir. Kod `runsc` ile salt okunur dosya sisteminde çalışır. Konuk işinin ağı kapalıdır. İş başına sınırlar 1 CPU, 256 MiB, 10 saniye ve 1 MiB çıktıdır. İşçi için sertifikalar `ops/bin/prepare` ile ayrı üretilir.

```sh
sandbox/provision-lima
./scripts/full-workers
```

Tam portal ayrıca `scripts/full-pilot` ile çalışır. Tarayıcıda Artifacts bölümünden kartı açın, Python işlevini girin. FDE onayı sonrası ekipman, sinyal ve satır sayısını seçip çalıştırın. Kaynak fonksiyonun aldığı nesnedeki `samples` listesi yalnız istenen kapsamdaki ölçümleri içerir. [Örnek işlev](../examples/bearing-card/function.py)

## Kilitli üçüncü taraf paketleri

FDE, `pyproject.toml` ve `uv.lock` ile tanımlanan Linux arm64 bağımlılıklarını onaylı wheel aynasından kurar. Derleyici ve ağ kapalıdır. CLI, pakete ait dosya özetlerini ve her iki kilit girdisini imzalar. Kurulan paket kimliği, imzalı manifestin SHA-256 özetidir. Portalda Python kartını oluştururken bu değeri çalışma ortamı alanına girin. [Kilitli kart](../examples/locked-card/pyproject.toml)

```sh
.venv/bin/python sandbox/runtime.py build --project examples/locked-card \
  --wheels /private/mirror/wheels --key /private/release.pem \
  --output /private/export/locked-card.tar.gz
```

Üretim işçisi ayrı işletme için hazırlanır. Alıcı, paketi kurmadan önce işletmeye ait güvenilir açık anahtarı bağımsız kanaldan alır. Aşağıdaki komut paket imzasını, mimariyi, dosya yollarını ve bütün dosya özetlerini denetler.

```sh
sudo python3 /opt/yont-io-worker/runtime.py install \
  --public-key /etc/yont_io/trusted-release.pub --archive /private/import/locked-card.tar.gz
```

Pilot için işçi portu `58449` ve portal portu `15880` kullanılır. İşçi dışarıdan gelen iş çağrısını dinlemez. Onaylı işleri kuruma ait HTTPS ağ geçidinden alır.

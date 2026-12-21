# Linux systemd Quadlet kurulumu

Her kurulum bir portal, Caddy, historian ve bağımsız olay günlüğü oluşturur. Uygulamanın üç Podman ağı iç ağdır. Uygulama ile veritabanları host portu yayımlamaz. Caddy, portal iç ağı ve kendisine ait yayın ağı üzerinden yalnız belirtilen loopback portuna bağlanır. A ve B ayrı adlara, ağlara, kalıcı veri birimlerine, oturum çerezlerine ve Podman sırlarına sahiptir.

Bu komutlar systemd ve Podman 5.7 olan Linux üzerinde sentetik kurulumu başlatır. İmajları önceden yükleyin. Uygulama başlangıçta arşivlenen platformun imaj kimliğini doğrular. Docker çok-mimarili manifest listesinin özeti yerine aynı platformun config kimliği kullanılır.

```sh
sudo python3 deploy/quadlet/render.py --instance yont-io-quadlet-a --site hes-a \
  --port 18480 --app-image "$APP_REF" --app-image-id "$APP_PLATFORM_ID" \
  --historian-image "$HISTORIAN_REF" --journal-image "$JOURNAL_REF" \
  --gateway-image "$GATEWAY_REF" --output /opt/yont-io-quadlet/a

sudo python3 deploy/quadlet/render.py --instance yont-io-quadlet-b --site hes-b \
  --port 18481 --app-image "$APP_REF" --app-image-id "$APP_PLATFORM_ID" \
  --historian-image "$HISTORIAN_REF" --journal-image "$JOURNAL_REF" \
  --gateway-image "$GATEWAY_REF" --output /opt/yont-io-quadlet/b

sudo python3 deploy/quadlet/secrets.py /opt/yont-io-quadlet/a/installation.json
sudo python3 deploy/quadlet/secrets.py /opt/yont-io-quadlet/b/installation.json
sudo install -d -m 0755 /etc/containers/systemd
sudo install -m 0644 /opt/yont-io-quadlet/a/units/* /etc/containers/systemd/
sudo install -m 0644 /opt/yont-io-quadlet/b/units/* /etc/containers/systemd/
sudo systemctl daemon-reload
sudo systemd-analyze verify --generators=true \
  /run/systemd/generator/yont-io-quadlet-a-gateway.service \
  /run/systemd/generator/yont-io-quadlet-b-gateway.service
sudo systemctl start yont-io-quadlet-a-gateway.service yont-io-quadlet-b-gateway.service
sudo python3 deploy/quadlet/verify-pair.py \
  /opt/yont-io-quadlet/a/installation.json /opt/yont-io-quadlet/b/installation.json
```

Arşivlerdeki yerel etiketler `$HISTORIAN_REF`, `$JOURNAL_REF` ve `$GATEWAY_REF` olarak verilebilir. Örnek arşiv aktarımı, Docker tarafında `docker save --platform linux/arm64` ve Linux tarafında `sudo podman load` kullanır. Quadlet çalışırken imaj çekmez. Pilot kimlik bilgileri her kurulumun `private/credentials.json` dosyasında ve kendi Podman sırlarında saklanır. Yeniden çalıştırma mevcut sırları döndürmez.

Ağın ve config özetlerinin canlı denetimi `verify-pair.py` ile yapılır. İki Caddy girişinde oturum açılır, çapraz tesis ve oturum erişimi denenir, uygulama konteynerlerinin iç ağları ve varsayılan IPv4 yolunun bulunmadığı doğrulanır. Portal ve uzak HTTPS kimlik sağlayıcısı bağlantısı için işletmenin ayrı TLS ve servis ucu düzeni uygulanır. Bu dosyaların varsayılanı yerel sentetik kullanıcı ve localhost artifact kökenidir.

Podman generator sözdizimi ve sorun giderme kılavuzu. [Podman Quadlet](https://docs.podman.io/en/v5.7.0/markdown/podman-systemd.unit.5.html)

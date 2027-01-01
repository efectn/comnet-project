# Akıllı Kampüs Ağı — Grup 10

Her aşamanın sonunda bu dosyadaki ağ şemasını, tamamlanan işleri ve
kanıt bağlantılarını güncelleyin. Sonraki aşamaları etkileyen sorunları ve
çözümlerini geliştirme notlarına ekleyin. Kapsamı belirlerken proje PDF'sini esas alın.

## Mevcut durum

Görev 1–8 tamamlandı. Görev 9–10 kapsamında ortak rapor (`rapor.pdf`), video ve
teslim paketi kaldı. Dokuz servis tanımlı ve tüm üç ağ kullanımda. Şemadaki ağ
geçitleri varsayılan kuruluma aittir.

```mermaid
flowchart LR
    client1 --- u["users · 10.77.10.0/24 · Ağ geçidi 10.77.10.1"]
    client2 --- u
    u --- proxy
    proxy --- b["backend · 10.77.30.0/24 · Ağ geçidi 10.77.30.1"]
    b --- app1
    b --- app2
    b --- collector
    b --- broker
    broker --- d["devices · 10.77.20.0/24 · Ağ geçidi 10.77.20.1"]
    d --- sensor1
    d --- sensor2
```

- `client1` ve `client2`, `portal.g10.test` üzerinden Caddy'ye TCP 443 ile
  bağlanır. Caddy TLS bağlantısını sonlandırır. `backend` içindeki HTTP
  trafiği şifrelenmez. Ana makineye port açılmaz.
- `app1` ve `app2` aynı Python kodunu çalıştırır. Ana sayfa `APP_ID` değerini
  döndürür. Caddy iki saniyede bir `/health` yolunu sorgular ve bir saniye
  içinde HTTP 200 bekler. İstekleri sağlıklı sunuculara sırayla dağıtır.
- `broker` (`eclipse-mosquitto:2.0.22-openssl`) `devices` ve `backend` ağlarına
  bağlıdır; `net.ipv4.ip_forward=0` ayarlıdır ve yalnızca TCP 8883 üzerinde
  MQTT 5.0 + TLS dinler. Anonim erişim kapalıdır; kimlik doğrulama
  `password_file`, yetkilendirme `acl_file` (`config/mosquitto/acl.template`)
  ile yapılır.
- `sensor1` (sera iç ortamı: `24.0 °C`, `σ=0.6`) ve `sensor2` (dış ortam:
  `14.5 °C`, `σ=2.2`) ortak `src/sensor/sensor.py` kodunu çalıştırır. Her
  sensör yalnızca kendi `campus/<GROUP_ID>/<sensor_id>/temperature` konusuna
  yazabilir.
- `collector` (`src/collector/collector.py`) yalnızca `backend` ağındadır,
  iki sensör konusunu okuyabilir, hiçbir konuya yazamaz ve mesajları
  `results/raw/` altında `snake_case` kolonlu CSV dosyalarına kaydeder.
- `backend` dış erişime kapalıdır. Proxy ve broker IP paketlerini yönlendirmez.
  Servisler birbirini Docker DNS üzerinden bulur. IP adresleri değişebilir.
- İlk kurulumda Compose, henüz üyesi bulunmayan `devices` ağını atladı.
  Başlatma ve durdurma betiklerinde `--all-resources` seçeneği bu yüzden var.

## Geliştirme notları

- **Kesinti deneyi öncesinde** uygulama, istemci, broker, sensör ve collector
  servislerinde `init: true` ayarını koruyun. İlk denemede `docker compose stop app1 client1`
  10,255 saniye sürdü ve iki süreç de zorla sonlandırıldı (çıkış kodu 137).
  `init: true` ile aynı komut 0,166 saniye sürdü (çıkış kodu 143). Bu süreler
  tek bir yerel ölçüme ait. Deneyde durdurma komutunun verildiği ve servisin
  durduğu anları ayrı kaydedin.
- **İstemci ve sensör imajları:** İstemci imajını `client1` derler, `client2`
  aynı yerel imajı kullanır. Benzer şekilde sensör imajını `sensor1` derler,
  `sensor2` `pull_policy: never` ile aynı yerel imajı paylaşır. Temiz kurulumda
  `./scripts/up.sh` kullanın.
- **İstemcileri yeniden oluşturduğunuzda** (örneğin `NET_ADMIN` ekledikten
  sonra) `./scripts/up.sh` çalıştırın. Betik Caddy'nin kök sertifikasını
  iki istemcinin de güven deposuna yükler. Özel anahtar proxy'de kalır.
- **Sensör imajında `iproute2` ve `iputils`** önceden kuruludur; Aşama 3'te
  `tc netem` ve `ping` için ek paket gerekmez, yalnızca ilgili servislere
  `NET_ADMIN` yetkisi eklemek yeterlidir.
- **Mosquitto dosya izinleri:** `./scripts/mqtt-setup.sh` yerel sertifikaları
  ve parolaları `umask 077` ile `config/mosquitto/generated/` altında üretir.
  Ana makinede `sudo chown 1883:1883` gerekmemesi için `broker` başlangıç
  komutu bu salt okunur bağlanan dosyaları `/tmp/mosquitto/` içine kopyalayıp
  `mosquitto:mosquitto` (`1883:1883`) sahipliği ve `0600`/`0644` izinleriyle
  hazırlar. `acl.template` içindeki `@GROUP_ID@` de bu aşamada işlenir.
- **Mosquitto ACL günlükleri:** Mosquitto 2.0.22 reddedilen `PUBLISH`
  mesajlarını yalnızca `debug` düzeyinde yazar; bu yüzden `mosquitto.conf`
  içinde `log_type all` etkindir.
- **Aşama 4 deney uyumluluğu:** `sensor.py` her çalıştırmada benzersiz
  `client_id` üretir ve `--experiment-id`, `--qos`, `--count`, `--interval`
  parametrelerini destekler (çıkış kodları: `0` başarılı, `1` ağ/TLS/zaman
  aşımı, `2` `CONNACK` reddi, `3` `PUBACK` reddi). `collector.py` ise
  `--experiment-id`, `--filter-experiment`, `--profile`, `--repeat`, `--qos`,
  `--duration`, `--output` ve `--ready-file` seçeneklerini destekler;
  varsayılan arka plan servisi `EXPERIMENT_ID=live` ile çalıştığından
  deney koşularının verileriyle karışmaz.
- **Docker olaylarını deney sırasında kaydedin.** Docker yalnızca son 256 olayı
  saklar ve sağlık kontrolleri bu listeyi kısa sürede doldurur. İlk kesinti
  denemesinde sonradan sorgulanan `app1` olayları bu yüzden boş geldi.
  `run-failover.sh` olayları canlı kaydeder.
- **Compose `concurrent map writes` hatası:** Docker Compose v2.35.0, imajları
  ilk kez indirirken bir kez bu hatayla çöktü. `./scripts/up.sh` komutunu
  yeniden çalıştırmak yeterli oldu.
- **Yük dağıtımını sınarken** `./scripts/check.sh` ile aynı anda portala başka
  istek göndermeyin. Ek istekler beklenen sırayı değiştirir. Betik ayrıca
  [Caddy erişim kayıtlarında](evidence/20261226T231002Z-9SIwn7/proxy.log)
  her iki istemci için HTTP 200 yanıtı arar.
- **Paket yakalamak için** ana makinede TShark kurulu olmalı.
  `./scripts/capture.sh` paketleri `client1` içinde tcpdump ile yakalar,
  ardından ana makinede TShark ile inceler.

## Görev 1–4 için kanıtlar

[Test kaydı](evidence/20261226T230019Z-bcrk44/check.log) sürümleri, ağ
üyeliklerini, IP adreslerini, yönlendirme tablolarını ve HTTPS sonuçlarını
içerir. Her iki istemci de sertifikayı doğruladı. Proxy iki sunucuya da
erişirken istemcilerden TCP 8080'e yapılan dört bağlantı denemesi zaman aşımına uğradı.

| Kayıt | Paketler | Gözlem |
|---|---|---|
| [DNS](evidence/20261226T225958Z-UT2nwz/dns.pcap) | 1–2 | İstemci 127.0.0.11'e `portal.g10.test` adresini sordu. Yanıttaki 10.77.10.4, proxy'nin `users` ağındaki adresiyle eşleşti. |
| [HTTPS](evidence/20261226T225958Z-UT2nwz/https.pcap) | 1–2 | İstemci ARP ile 10.77.10.4'ün MAC adresini sordu, proxy yanıt verdi. |
| HTTPS | 3–5 | TCP bağlantısı 37816 ve 443 numaralı portlar arasında SYN, SYN-ACK ve ACK ile kuruldu. |
| HTTPS | 6 ve 8 | ClientHello ile `portal.g10.test` adı iletildi. Sunucu ServerHello ile TLS 1.3'ü seçti. |

Docker'ın yerleşik DNS hizmeti aynı ağdaki takma adları çözer. Bu işlem
sırasında DHCP ile IP adresi dağıtılmaz. Ayrı bir yetkili DNS sunucusu kurulmadı.

## Görev 5 (Aşama 2) için kanıtlar

WSL2 Ubuntu 22.04.5 LTS üzerinde Docker Engine 29.10.2 ve Docker Compose
v5.8.1 ile tüm 9 servis ayaktayken hem Aşama 1 regresyon testi
([check.log](evidence/20261230T162713Z-rGYOhQ/check.log)) hem Aşama 2
MQTT/yalıtım/veri toplama testi
([check-mqtt.log](evidence/20261230T162841Z-WqWlvj/check-mqtt.log))
başarıyla geçti. Ayrıca `./scripts/down.sh --clean` ve `./scripts/up.sh` ile
temiz kurulum döngüsü doğrulandı.

- **TLS ve sunucu adı doğrulaması:** `sensor1` ve `collector`, `broker:8883`
  üzerinde `TLSv1.3` (`TLS_AES_256_GCM_SHA384`) ile `SAN=DNS:broker`
  sertifikasını doğruladı; IP adresiyle bağlantı `IP address mismatch`,
  yerel CA olmadan bağlantı ise `self-signed certificate in certificate chain`
  hatasıyla reddedildi. Şifresiz TCP 1883 kapalı (`Connection refused`).
- **Kimlik doğrulama ve ACL ([broker-acl.log](evidence/20261230T162841Z-WqWlvj/broker-acl.log)):**
  Anonim erişim ve yanlış parola `CONNACK (0, 135)` (`Not authorized`) ile
  reddedildi. `sensor1 -> sensor2` konusu, `sensor2 -> sensor1` konusu ve
  `collector -> sensor1` konusu yetkisiz yayınları MQTT 5.0 `PUBACK Not authorized`
  ile reddedildi; alıcıya `0` yetkisiz mesaj ulaştı ve broker günlüğünde 3
  adet `Denied PUBLISH` kaydı doğrulandı.
- **Ağ yalıtımı (ACL'den ayrı):** `app1` ve `app2` ayaktayken `sensor1` ve
  `sensor2`'den arka uç IP:8080 adreslerine yapılan 4 bağlantı denemesi ve
  `client1`'den `broker` IP:8883 adreslerine yapılan 2 bağlantı denemesi
  zaman aşımına uğradı.
- **60 saniyelik veri toplama ([stage2_baseline_20261230T163008Z.csv](results/raw/stage2_baseline_20261230T163008Z.csv)):**
  `60,04` saniyede toplam `122` benzersiz mesaj (`61` `sensor1`, `61` `sensor2`,
  `0` yinelenen) kaydedildi (`sensor1` ortalama `24,52 °C`, `sensor2` ortalama
  `15,89 °C`, medyan gecikme `~2,7 ms`). İlgili broker kayıtları
  [broker-collection.log](evidence/20261230T162841Z-WqWlvj/broker-collection.log)
  dosyasındadır.

## Aşama 3 (Görev 6 HTTP ve Görev 7) için kanıtlar

VirtualBox üzerinde Ubuntu 26.04.1 LTS ve Docker Engine 29.1.3 ile yapıldı.
Değişikliklerden sonra `check.sh` ve `check-mqtt.sh` testleri geçti. Profil
betiği `scripts/netem.sh`, deney `scripts/run-http.sh`, analiz
`scripts/analyze_http.py` ile çalışır. Bağlantı her tekrarda yeniden
kullanıldı; yalnızca hata veya kapanma sonrasında yenilendi.

- Ham veri (3 profil × 3 tekrar × 100 ölçüm): [results/raw/http_20261231T105054Z](results/raw/http_20261231T105054Z/)
- Özet tablolar ve grafikler: [results/figures/http_20261231T105054Z](results/figures/http_20261231T105054Z/)
- Ping ve `tc qdisc` kayıtları: [evidence/http_20261231T105054Z](evidence/http_20261231T105054Z/)

| Profil | p95 ortalaması (ms) | p95 en küçük–en büyük (ms) | Başarılı istek |
|---|---|---|---|
| P0 | 20,50 | 7,95–43,91 | 300/300 |
| P1 | 62,09 | 60,77–63,31 | 299/300 |
| P2 | 66,95 | 62,92–74,83 | 300/300 |

P1'de p95'in P0'a göre artacağı hipotezi desteklendi. P1'in ikinci tekrarında
bir istek zaman aşımına uğradı. Proxy kayıtlarında karşılık gelen yavaş veya
hatalı istek görülmedi; neden belirlenemedi ve ölçüm veride tutuldu. P0'ın
üçüncü tekrarındaki yüksek p95 değerinin nedeni de belirlenmedi.

## Aşama 4 (Görev 6 MQTT, Görev 8 ve son testler) için kanıtlar

Docker Desktop'ın Linux sanal makinesinde (çekirdek 6.10.14-linuxkit, arm64)
Docker Engine 28.0.4 ile yapıldı; betikler Ubuntu 24.04 konteynerinden
çalıştırıldı. Ayrıntılı tablolar ve yorumlar
[rapor bölümündedir](docs/rapor-asama4.md).

- MQTT: [ham veri](results/raw/mqtt_20270101T091151Z/),
  [özet ve grafikler](results/figures/mqtt_20270101T091151Z/),
  [`qdisc`, ping ve koşu günlükleri](evidence/mqtt_20270101T091151Z/)
- Kesinti: [ham veri ve olaylar](results/raw/failover_20270101T090706Z/),
  [özet ve grafik](results/figures/failover_20270101T090706Z/),
  [Caddy günlükleri](evidence/failover_20270101T090706Z/)
- [Temiz kurulum](evidence/20270101T090649Z-clean-install/clean-install.log)
  deneylerden önce, [check.log](evidence/20270101T095430Z-i468Xs/check.log) ve
  [check-mqtt.log](evidence/20270101T095430Z-IXYP5A/check-mqtt.log) deneylerden
  sonra alındı. Son durumda `client1`, `sensor1` ve `sensor2` üzerinde `netem`
  kuralı kalmadı.

18 MQTT koşusunda 4320 mesajın tamamı ulaştı, yinelenen mesaj görülmedi. P2'de
QoS 1 teslim oranı QoS 0 ile eşit (%100) çıktı; hipotezle çelişmiyor, ancak
QoS 1'in üstünlüğünü göstermiyor. Kesinti deneyinde iki tekrarda birer istek
502 aldı ve toparlanma 1517 ve 1712 ms sürdü. Bir tekrarda ölçüm
çözünürlüğünde kesinti gözlenmedi.

## Deney planı

Aşağıdaki sayılar deney planına aittir; ölçümler yukarıdadır.

### Aşama 3 — Ağ profilleri ve HTTP (Görev 6–7)

| Profil | Ek çıkış gecikmesi | Paket kaybı |
|---|---|---|
| P0 | Kural yok | Kural yok |
| P1 | 50 ms | %0 |
| P2 | 50 ms | %1 |

- İstemci ve sensörlerde aynı profil betiğini kullanın. Hedefe giden arayüzü
  `ip route get` ile bulun. `NET_ADMIN` yetkisini sadece deney trafiğini
  üreten konteynerlere verin. Ek çıkış gecikmesini toplam RTT olarak yorumlamayın.
- Her profil öncesinde önceki deneyin `tc netem` kuralını kaldırın. Uygulama
  öncesi ve sonrası kısa birer ping testi yapın, `tc qdisc show` çıktısını
  saklayın. Betik hata alsa veya kesilse de eklediği kuralı temizlesin.
- Her profilde üç bağımsız tekrar yapın. Her tekrarda aynı istemciden aynı
  yola 10 ısınma isteği, ardından 100 ölçüm isteği gönderin. Toplam 900 ölçüme
  ısınma isteklerini katmayın. İstekler arasında 200 ms bekleyin.
- HTTP/1.1 kullanın ve zaman aşımını 5 saniye olarak ayarlayın. Bağlantıyı
  yeniden kullanma kararını tüm profillerde koruyun ve belgeleyin. Her denemede
  HTTP sürümünü, durum kodunu, yanıt süresini, başarıyı, zaman aşımını ve
  yanıt veren uygulamayı kaydedin.

### Aşama 4 — MQTT deneyleri, kesinti ve teslim (Görev 6–8 ve 10)

- Üç profil, iki QoS düzeyi (0 ve 1) ve üç tekrarla 18 deney yapın. Her
  deneyde iki sensör de saniyede bir mesaj üreterek 120'şer mesaj göndersin.
  Toplam hedef 4320 mesajdır. Son yayından sonra 15 saniye daha veri toplayın.
- Yayından önce alıcının aboneliğini doğrulayın. Abonelik QoS düzeyi yayın
  QoS düzeyinden düşük olmasın. `retain` kapalı, oturum ayarları sabit kalsın.
- Kesinti deneyini P0'da üç kez tekrarlayın. Her tekrarda 90 saniye boyunca
  saniyede bir istek gönderin. Zaman aşımı 1 saniye olsun. 30. saniyede
  `app1` servisini durdurun, 60. saniyede başlatın. İstek akışını durdurmadan
  olay zamanlarını, uygulama kimliklerini, hataları ve Caddy kayıtlarını saklayın.
- Toparlanma süresini `app1` durduktan sonraki ilk beş ardışık başarılı
  isteğin **ilkine** kadar ölçün. Hiç istek başarısız olmadıysa PDF'deki
  “ölçüm çözünürlüğünde kesinti gözlenmedi” ifadesini kullanın.

## Ortak ölçüm ve analiz kuralları

Deney öncesi hipotezlerimiz P1'de HTTP p95 süresinin P0'a göre artacağı ve
P2'de MQTT QoS 1 ile benzersiz mesaj teslim oranının en az QoS 0 düzeyinde
olacağı yönünde. Sonuçlar beklentiyi karşılamazsa nedenlerini tartışın.

- Her tekrara benzersiz bir `experiment_id` verin. Profil, tekrar numarası,
  zaman damgası, başarı durumu ve süreyi kaydedin. Alan adlarında `snake_case`,
  zaman damgalarında UTC, sürelerde milisaniye kullanın.
- Ham kayıtları `results/raw/`, grafikleri `results/figures/`, seçilmiş
  kanıtları `evidence/` altında saklayın. Önceki kayıtların üzerine yazmayın.
- HTTP başarı yüzdesini hesaplarken tüm ölçüm denemelerini paydaya katın.
  Gecikmeleri başarılı isteklerden hesaplayın. Hata ve zaman aşımı sayılarını
  ayrıca gösterin.
- MQTT teslim yüzdesi için benzersiz `(experiment_id, sensor_id, seq)`
  sayısını üretilen mesaj sayısına bölüp 100 ile çarpın. Yinelenenleri ayrı
  sayın. Aynı makinedeki alım ve gönderim zamanlarının farkını kullanın.
- Her tekrarda gecikmenin ortalamasını, medyanını, p95 değerini ve uç
  değerlerini verin. p95 yöntemini belirtin. Ardından üç tekrarın sonuçlarını
  ortalama ve en küçük–en büyük değerlerle özetleyin.
- HTTP p95 ve başarı oranı, MQTT QoS karşılaştırması ve kesinti sırasındaki
  saniyelik HTTP başarı grafiklerini ham kayıtlardan yeniden üretin.

## Aşama devri ve teslim

- Yalnızca üstlendiğiniz aşamayı geliştirin. Önceki aşamaların testlerini
  yeniden çalıştırın. Çalıştıramadığınız testleri ve nedenlerini belirtin.
- Kurulum ve kullanım değişikliklerini `README.md` dosyasına, kişi bazında
  katkıları `contributions.md` dosyasına işleyin. Kendi rapor bölümünüz için
  ölçümleri, karşılaştığınız sorunları ve çözümleri saklayın.
- Son teslimden önce temiz kurulumu, ağ üyeliklerini, erişim kurallarını,
  profil temizliğini ve grafiklerin yeniden üretilebildiğini doğrulayın.
  `BA_2026_2027_10.zip` paketine 10–15 sayfalık `rapor.pdf` dosyasını ve
  8–10 dakikalık video bağlantısını ekleyin. İmajları ve sanal makine
  disklerini pakete koymayın.

## Çalışma kuralları

- Önce mevcut kodu inceleyin. Python standart kütüphanesini tercih edin.
  Gereksiz bağımlılık ve kapsam dışı değişikliklerden kaçının.
- Betikleri tekrar çalıştırılabilir tutun. Yeni ayarları `.env.example`
  dosyasına ekleyin. TLS doğrulamasını açık tutun. `privileged` kullanmayın.
- Kodu, değişken adlarını ve yorumları İngilizce, belgeleri Türkçe yazın.
- Compose dosyasında her servisi ayrı tanımlayın. Sabit sürüm etiketleri kullanın.
  Özel anahtarları, parolaları ve `.env` dosyasını Git'e eklemeyin.
- Değişikliklerden sonra ilgili betikleri çalıştırın. Yeni paket kayıtlarını
  kullanırken paket numaralarını yeniden kontrol edin.
- Raporun 10. bölümünde yapay zekâ desteğini açıklayın. İlk aşamada
  yapılandırma, Python uygulaması, betikler, testler ve belgeler için
  yapay zekâdan yararlanıldı. İkinci aşamada da Mosquitto yapılandırması,
  sensör/collector uygulamaları, güvenlik/veri toplama test betiği ve
  belgeler için yapay zekâdan yararlanıldı. Üçüncü aşamada `netem` ve HTTP
  deney betikleri, analiz betiği ve belgeler için yapay zekâdan yararlanıldı.
  Dördüncü aşamada MQTT ve kesinti deneyi betikleri, analiz betikleri, deney
  koşuları ve belgeler için yapay zekâdan yararlanıldı.

## Commit düzeni

Başlığı `<type>: <summary>` biçiminde İngilizce yazın. Türü ve açıklamanın
ilk fiilini küçük harfle yazın. Emir kipi kullanın ve sona nokta koymayın.
HTTPS ve MQTT gibi kısaltmaların yazımını koruyun.

| Değişiklik | Örnek başlık |
|---|---|
| Yeni özellik veya servis | `feat: configure HTTPS and load balancing for portal.g10.test` |
| Hata düzeltmesi | `fix: forward stop signals to web servers` |
| Test veya deney kanıtı | `test: verify portal access and capture DNS and TLS traffic` |
| Belge güncellemesi | `docs: explain how to run the isolation tests` |
| Davranışı değiştirmeyen kod düzenlemesi | `refactor: simplify network checks` |
| Depo bakımı | `chore: update ignored files` |

- Her commit tek bir amaca hizmet etsin. Büyük değişiklikleri anlamlı
  parçalara ayırın. Commit sayısını işin kapsamına göre belirleyin.
- İlgili testleri çalıştırın. Yalnızca ilgili dosyaları seçin ve
  `git diff --cached` ile commit içeriğini kontrol edin.
- Git'te tanımlı yazar bilgilerini kullanın. Yapay zekâ araçlarını
  `Co-authored-by` satırına eklemeyin.

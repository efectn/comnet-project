# Akıllı Kampüs Ağı - Grup 10

Her aşamanın sonunda bu dosyadaki ağ şemasını, tamamlanan işleri ve
kanıt bağlantılarını güncelleyin. Sonraki aşamaları etkileyen sorunları ve
çözümlerini geliştirme notlarına ekleyin. Kapsamı belirlerken proje PDF'sini esas alın.

## Mevcut durum

Görev 1-9 tamamlandı. Görev 10 kapsamında [ortak rapor](rapor.pdf) ve katkı dökümü
hazır. Video bağlantısı, son ZIP ve canlı savunma bekliyor. Dokuz servis ve üç ağ
etkin. Şemadaki ağ geçitleri varsayılan kuruluma aittir. Düzenlenebilir çizim
[Draw.io dosyasındadır](docs/rapor/topoloji.drawio).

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
  [Caddy erişim kayıtlarında](evidence/20270102T131249Z-yQ3SVL/check.log)
  her iki istemci için HTTP 200 yanıtı arar.
- **Paket yakalamak için** ana makinede TShark kurulu olmalı.
  `./scripts/capture.sh` paketleri `client1` içinde tcpdump ile yakalar,
  ardından ana makinede TShark ile inceler.

## 2 Ocak 2027 deneyleri ve kabul kanıtları

Temiz kurulum, HTTP, MQTT ve kesinti deneyleri aynı Arch Linux makinesinde
(çekirdek 7.3.8-arch1-1, Docker Engine 29.10.1, Compose 5.8.1) yürütüldü.
Mevcut Docker ağlarıyla çakışmayı önlemek için geçici projede
`10.78.10.0/24`, `10.78.20.0/24` ve `10.78.30.0/24` kullanıldı.
Teslimde bu koşunun dosyaları esas alınır.

- [Sürümler ve Compose denetimi](evidence/20270102T122058Z-final-acceptance/versions.log),
  [temiz kurulum](evidence/20270102T122058Z-final-acceptance/install.log),
  [koşu zamanları](evidence/20270102T122058Z-final-acceptance/timeline.log) ve
  [kapatma](evidence/20270102T122058Z-final-acceptance/teardown.log).
- [Web kabulünde](evidence/20270102T131249Z-yQ3SVL/check.log) iki istemcide sertifika
  doğrulandı ve iki uygulama HTTP 200 döndürdü. Yasak IP:8080 denemelerinde
  hedefler çalışıyordu. [DNS kaydında](evidence/20270102T122108Z-pTXeSh/dns.pcap) 1-2.
  paketler yerleşik çözümleyicinin `10.78.10.4` yanıtını içerir.
  [HTTPS kaydında](evidence/20270102T122108Z-pTXeSh/https.pcap) 1-2. paketler ARP,
  3-5. paketler TCP el sıkışması, 6 ve 8. paketler ClientHello ve ServerHello'dur.
- [MQTT kabulünde](evidence/20270102T131304Z-ZlwP93/check-mqtt.log) TLS zinciri ve sunucu adı
  testi geçti. Yanlış parola, anonim bağlantı ve üç yetkisiz yayın reddedildi.
  [Kabul ölçümü](results/raw/stage2_baseline_20270102T131323Z.csv) 60,00 s içinde
  122 benzersiz mesaj ve 0 yinelenen kayıt içeriyor.
- HTTP [ham veri](results/raw/http_20270102T122112Z/), [özet ve grafikler](results/figures/http_20270102T122112Z/)
  ve [ağ profili kanıtları](evidence/http_20270102T122112Z/). 900/900 istek başarılı.
  P0, P1 ve P2 için p95 ortalamaları sırasıyla 1,655, 52,019 ve 52,400 ms.
- MQTT [ham veri](results/raw/mqtt_20270102T122559Z/), [özet ve grafikler](results/figures/mqtt_20270102T122559Z/)
  ve [ağ profili kanıtları](evidence/mqtt_20270102T122559Z/). 4320 mesaj üretildi,
  4320 benzersiz mesaj alındı ve 0 yinelenen kayıt görüldü.
- Kesinti [ham veri ve olaylar](results/raw/failover_20270102T130809Z/),
  [özet ve grafik](results/figures/failover_20270102T130809Z/) ve [Caddy günlükleri](evidence/failover_20270102T130809Z/).
  `app1` kapalıyken 88 başarılı yanıtı `app2` verdi. Üç tekrarın
  tamamında `app1` döndü.
- [Son profil kontrolünde](evidence/20270102T122058Z-final-acceptance/qdisc-final.log) üç deney
  arayüzünde de `noqueue` kaydı var. [Proje denetimi](docs/proje-denetimi.md)
  her görevin kanıtını listeler.

## Deney planı

Aşağıdaki sayılar deney planına aittir; ölçümler yukarıdadır.

### Aşama 3 - Ağ profilleri ve HTTP (Görev 6-7)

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

### Aşama 4 - MQTT deneyleri, kesinti ve teslim (Görev 6-8 ve 10)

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
  ortalama ve en küçük-en büyük değerlerle özetleyin.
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
  `BA_2026_2027_10.zip` paketine 10-15 sayfalık `rapor.pdf` dosyasını ve
  8-10 dakikalık video bağlantısını ekleyin. İmajları ve sanal makine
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
  koşuları ve belgeler için yapay zekâdan yararlanıldı. Son temiz kabul, tekrar
  deneyleri, grafik düzenlemesi ve ortak rapor için de yapay zekâ desteği kullanıldı.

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

# Akıllı Kampüs Ağı - Grup 10

Kampüs portalına iki istemciden de `https://portal.g10.test` adresiyle
erişilir. Caddy, gelen istekleri iki web sunucusuna sırayla iletir.
Sera sıcaklık sensörleri (`sensor1` iç ortam, `sensor2` dış ortam) ölçümleri
MQTT 5.0 ve TLS üzerinden Eclipse Mosquitto broker'a gönderir; `collector`
mesajları `results/raw/` altında CSV olarak kaydeder. İstemciler ve sensörler
arka uç web sunucularına doğrudan bağlanamaz.

## Ağ düzeni

| Ağ | Alt ağ | Ağ geçidi | Bağlı servisler |
|---|---|---|---|
| users | 10.77.10.0/24 | 10.77.10.1 | client1, client2, proxy |
| devices | 10.77.20.0/24 | 10.77.20.1 | sensor1, sensor2, broker |
| backend | 10.77.30.0/24 | 10.77.30.1 | proxy, app1, app2, broker, collector |

İstemciler Caddy'ye 443 numaralı porttan HTTPS ile bağlanır. Caddy, TLS
bağlantısını sonlandırır ve istekleri 8080 numaralı porttan web sunucularına
iletir. `backend` ağındaki bu HTTP trafiği şifrelenmez.

Sensörler (`devices`) ve `collector` (`backend`) broker'a yalnızca TCP 8883
üzerinden MQTT 5.0 ve TLS ile bağlanır; şifresiz 1883 portu kapalıdır.
Hem `proxy` hem `broker` üzerinde IP yönlendirmesi (`net.ipv4.ip_forward=0`)
kapalıdır. Ana makinede herhangi bir port açılmaz.

## Kurulum

Linux üzerinde Bash, OpenSSL, Docker Engine ve `--all-resources` seçeneğini
destekleyen Docker Compose gerekir. Paket kayıtlarını incelemek için
bilgisayarınıza TShark da kurun. İlk kurulumda Docker imajlarını ve gerekli
paketleri indirmek için internet bağlantısı gerekir.

Proje dizininde şu komutu çalıştırın.

```bash
./scripts/up.sh
```

`./scripts/up.sh` önce `./scripts/mqtt-setup.sh` betiğini çalıştırarak yerel
MQTT kök sertifikasını, broker sunucu sertifikasını (`SAN=DNS:broker`) ve
`sensor1`, `sensor2`, `collector` test hesaplarını `config/mosquitto/generated/`
altında oluşturur (bu dizin Git'e eklenmez). CA özel anahtarı (`ca.key`)
hiçbir konteynere bağlanmaz; her servis yalnızca kendi parolasını ve CA
sertifikasını görür.

Varsayılan ayarlarla `.env` dosyası oluşturmanız gerekmez. Alt ağlardan biri
mevcut ağlarınızla çakışıyorsa veya grup/sensör parametrelerini değiştirmek
istiyorsanız `.env.example` dosyasını `.env` adıyla kopyalayıp ilgili değerleri
düzenleyin. Sistem çalışıyorsa önce `./scripts/down.sh` ile durdurun, ardından
yeniden başlatın.

## Portalı deneme

Portalın adresini Docker'ın yerleşik DNS hizmeti çözer. İsteği istemci
konteynerinden gönderin.

```bash
docker compose exec client1 curl -v https://portal.g10.test/
```

Yanıtta isteği karşılayan sunucunun adını (`app1` veya `app2`) görürsünüz.
Komutu tekrarladığınızda sıra diğer sunucuya geçer. Kurulum sırasında her
iki istemciye de Caddy'nin yalnızca kök sertifikası yüklenir. Özel anahtar
Caddy'de kalır. İstemci konteynerlerini yeniden oluşturduğunuzda sertifikayı
yüklemek için `./scripts/up.sh` komutunu tekrar çalıştırın.

## IoT sensörleri, MQTT güvenliği ve veri toplama

### Broker ve ACL yöntemi

Broker olarak `eclipse-mosquitto:2.0.22-openssl` imajı kullanılır. Anonim
erişim kapalıdır (`allow_anonymous false`). Kimlik doğrulama `password_file`
(PBKDF2-SHA512 karma biçiminde `mosquitto_passwd -U` ile üretilir), konu
tabanlı yetkilendirme ise Mosquitto 2.0.22'nin yerleşik **`acl_file`** yöntemi
ile yapılır. Başlangıçta `config/mosquitto/acl.template` şablonundaki
`@GROUP_ID@` değeri `GROUP_ID` ortam değişkeniyle doldurulur. Açıkça izin
verilmeyen tüm işlemler varsayılan olarak reddedilir:

| Kullanıcı | İzinli konular | Yetki |
|---|---|---|
| `sensor1` | `campus/<GROUP_ID>/sensor1/temperature` | Yalnızca yazma (`write`) |
| `sensor2` | `campus/<GROUP_ID>/sensor2/temperature` | Yalnızca yazma (`write`) |
| `collector` | `campus/<GROUP_ID>/sensor1/temperature`, `campus/<GROUP_ID>/sensor2/temperature` | Yalnızca okuma (`read`) |

Mosquitto reddedilen `PUBLISH` olaylarını yalnızca `debug` düzeyinde günlüğe
yazdığı için yapılandırmada `log_type all` etkindir.

### Sensörler ve veri toplayıcı

`sensor1` ve `sensor2` aynı Python uygulamasını (`src/sensor/sensor.py`)
çalıştırır. Varsayılan olarak saniyede bir JSON mesajı
(`experiment_id`, `sensor_id`, `seq`, `sent_at`, `value`) gönderirler:

- `sensor1` (sera iç ortamı): ortalama `24.0 °C`, standart sapma `0.6 °C`,
  `0.8 °C` genlikli periyodik salınım (`[18.0, 32.0] °C` aralığında).
- `sensor2` (sera dış ortamı): ortalama `14.5 °C`, standart sapma `2.2 °C`,
  `1.5 °C` genlikli periyodik salınım (`[-5.0, 35.0] °C` aralığında).

Sınırlı mesaj sayısıyla bir deney koşusu başlatmak için `--count`, `--qos`,
`--interval` ve `--experiment-id` parametreleri kullanılabilir. Örneğin:

```bash
docker compose exec -T sensor1 python -u /app/sensor.py \
    --experiment-id ornek_deney --qos 1 --count 10 --interval 1.0
```

`collector` (`src/collector/collector.py`) her iki konuya abone olur, mesajın
alınma anını UTC olarak kaydeder ve `results/raw/` altında benzersiz adlı bir
CSV dosyasına yazar (önceki dosyaların üzerine yazmaz). CSV kolonları
`snake_case` biçimindedir:
`experiment_id,profile,repeat,qos,topic,sensor_id,seq,value,sent_at,received_at,latency_ms,success`.
`--filter-experiment` seçeneğiyle yalnızca belirli bir `experiment_id`
değerine ait mesajlar kaydedilir; yinelenen mesajlar analiz öncesinde
silinmez.

## Testler ve paket kayıtları

```bash
./scripts/check.sh
./scripts/capture.sh
./scripts/check-mqtt.sh
```

İlk betik (`check.sh`) web katmanı ağ ayarlarını, ad çözümlemeyi, HTTPS
sertifikasını, yük dağıtımını ve istemcilerden arka uç sunucularına doğrudan
erişim yasağını denetler. [Caddy kayıtlarından](evidence/20270102T131249Z-yQ3SVL/check.log)
her iki istemcinin de HTTP 200 yanıtı aldığını doğrular. Yük dağıtımı
testinde istek sırasını bozmamak için portala başka istek göndermeyin.

İkinci betik (`capture.sh`) `client1` üzerinden DNS, ARP, TCP ve TLS
paketlerini kaydeder. Her çalıştırmada [evidence](evidence/) altında yeni bir
dizin açılır. Aşağıdaki paket numaraları depodaki örnek kayıtlara aittir.

- [DNS kaydında](evidence/20270102T122108Z-pTXeSh/dns.pcap) 1. paket
  `portal.g10.test` sorgusunu, 2. paket ise `10.78.10.4` yanıtını içerir.
  Bu adres, [test çıktısındaki](evidence/20270102T131249Z-yQ3SVL/check.log)
  proxy adresiyle eşleşir. Docker, konteynerlere IP adreslerini DHCP
  kullanmadan atar. Adları kendi DNS hizmetiyle (`127.0.0.11`) çözer.
  Bunun için ayrı bir yetkili DNS sunucusu kurulmaz.
- [HTTPS kaydında](evidence/20270102T122108Z-pTXeSh/https.pcap) ilk iki
  pakette istemci ARP ile proxy'nin MAC adresini öğrenir. 3-5. paketlerde
  TCP bağlantısı kurulur. 6. pakette istemci `ClientHello` ile sunucu adını
  iletir. 8. pakette sunucu `ServerHello` ile TLS 1.3'ü seçer.

Üçüncü betik (`check-mqtt.sh`) MQTT güvenliği, ağ yalıtımı ve veri toplama
testlerini ayrı bölümler halinde çalıştırır ve çıktıları `evidence/` altında
saklar:

- Broker, sensörler ve `collector` için ağ üyelikleri, `ip_forward=0`,
  ana makineye port açılmaması ve TCP 1883'ün kapalı olması.
- CA sertifika zinciri ve sunucu adı (`broker`) doğrulaması (IP adresi ve
  güvenilmeyen CA ile negatif testler dahil).
- Uygulama katmanı kimlik doğrulama ve ACL testleri: anonim erişim reddi,
  yanlış parola reddi, `sensor1 -> sensor2` konusu, `sensor2 -> sensor1` konusu
  ve `collector` üzerinden yetkisiz yayın denemeleri (alıcıya 0 mesaj ulaştığı
  ve broker günlüğündeki `Denied PUBLISH` kayıtları doğrulanır).
- Ağ yalıtımı testleri (ACL'den ayrı): `app1` ve `app2` ayaktayken `sensor1`
  ve `sensor2`'den arka uç IP:8080 adreslerine, ayrıca `client1`'den broker
  IP:8883 adreslerine doğrudan bağlantının engellenmesi.
- En az 60 saniyelik uçtan uca veri toplama koşusu (`results/raw/` altında
  CSV oluşturur ve her iki sensörün tüm mesajlarını doğrular).

## Ağ profilleri ve HTTP deneyi

| Profil | `client1` çıkış arayüzüne eklenen kural |
|---|---|
| P0 | Kural yok |
| P1 | 50 ms gecikme |
| P2 | 50 ms gecikme, %1 paket kaybı |

`client1`, `sensor1` ve `sensor2` servislerine `NET_ADMIN` yetkisi verilmiştir.
Arayüz, hedefe (portal veya broker) giden rotadan bulunur.

```bash
./scripts/netem.sh apply sensor1 P2
./scripts/netem.sh show sensor1
./scripts/netem.sh clear sensor1
```

HTTP deneyi, sistem çalışırken aşağıdaki komutlarla yapılır (grafikler için
`sudo apt install python3-matplotlib`):

```bash
./scripts/run-http.sh
python3 scripts/analyze_http.py results/raw/http_<zaman>
```

Her profilde 3 tekrar, her tekrarda 10 ısınma ve 100 ölçüm isteği gönderilir
(toplam 900 ölçüm). İstekler arasında 200 ms beklenir, zaman aşımı 5 saniyedir
ve HTTP/1.1 kullanılır. Her tekrar tek bir keep-alive bağlantısı kullanır;
bağlantı yalnızca hata veya sunucunun kapatması sonrasında yeniden açılır ve
bu durum `new_connection` kolonuna yazılır. Gecikme metrikleri başarılı
isteklerden, başarı oranı tüm denemelerden hesaplanır. p95 için sıralı
ölçümlerde `ceil(0,95 × n)` sırasındaki değer alınır.

Ham veriler `results/raw/http_<zaman>/`, özet tablolar ve grafikler
`results/figures/http_<zaman>/`, qdisc ve ping çıktıları
`evidence/http_<zaman>/` altında saklanır.

## MQTT deneyleri

Deney, sistem çalışırken aşağıdaki komutlarla yapılır:

```bash
./scripts/run-mqtt.sh
python3 scripts/analyze_mqtt.py results/raw/mqtt_<zaman>
```

Üç profil, iki QoS düzeyi (0 ve 1) ve üç tekrarla 18 koşu yapılır ve yaklaşık
45 dakika sürer. Her koşuda iki sensör saniyede bir mesajla 120'şer mesaj
gönderir (toplam 4320). Profil iki sensörün de çıkış arayüzüne uygulanır.
Yayın, `collector` aboneliği broker tarafından onaylandıktan sonra başlar.
Son yayından sonra 15 saniye daha beklenir.

- Abonelik QoS düzeyi her koşuda 1'dir, yani yayın QoS düzeyinden düşük olmaz.
  `retain` kapalıdır. Her istemci `clean_start` ile yeni bir oturum açar.
- QoS 0 ve 1 koşuları her tekrarda art arda yapılır. Böylece ana makinedeki
  yavaş değişimler iki düzeyi de benzer biçimde etkiler.
- Arka plandaki `live` sensör yayını deney sırasında da sürer. Her koşuda aynı
  olan bu yük, `experiment_id` farklı olduğu için deney CSV'lerine karışmaz.
- Üretilen mesaj sayısı sensör çıktısından `produced.csv` dosyasına yazılır.
  Teslim oranı, benzersiz `(experiment_id, sensor_id, seq)` sayısının bu sayıya
  bölümüdür. Gecikme, her mesajın ilk alımından hesaplanır. Yinelenenler ayrı
  sayılır. p95 yöntemi HTTP analiziyle aynıdır.

Kısa bir gösterim için ortam değişkenleri kullanılabilir. Bu örnek yaklaşık
bir dakika sürer:

```bash
PROFILES=P2 REPEATS=1 MESSAGE_COUNT=10 ./scripts/run-mqtt.sh
```

## Kesinti deneyi

```bash
./scripts/run-failover.sh
python3 scripts/analyze_failover.py results/raw/failover_<zaman>
```

`client1`, kural uygulanmamış ağda 90 saniye boyunca saniyede bir istek
gönderir (zaman aşımı 1 saniye). İlk istekten 30 saniye sonra `app1`
durdurulur, 60 saniye sonra yeniden başlatılır. Deney üç kez tekrarlanır;
her tekrar iki sunucu da yanıt verirken başlar. Tek tekrar için
`REPEATS=1 ./scripts/run-failover.sh` kullanılabilir.

- `r<tekrar>_events.csv`, Docker olaylarını nanosaniye cinsinden Unix zamanı
  olarak içerir: `kill` durdurma sinyalinin gönderildiği, `die` sürecin
  sonlandığı, `start` konteynerin başladığı andır. Docker, Caddy ve istemci aynı
  sistem saatini kullanır.
- Toparlanma süresi, `die` anından sonraki ilk beş ardışık başarılı isteğin
  ilkine kadar geçen süredir. İstekler saniyede bir gönderildiği için ölçüm
  çözünürlüğü yaklaşık 1 saniyedir. Hiç istek başarısız olmadıysa “ölçüm
  çözünürlüğünde kesinti gözlenmedi” sonucu yazılır.
- Caddy, `round_robin` ile dağıtım yapar, `/health` yolunu iki saniyede bir
  sorgular ve yanıt vermeyen sunucuyu sıradan çıkarır. Bu mekanizma ikinci
  sunucuya yönlendirmedir; `app1` için yapılan bir onarım değildir.

Deneylerin ham verileri `results/raw/`, özet tabloları ve grafikleri
`results/figures/`, günlükleri `evidence/` altında kendi adlarıyla saklanır.

## Son ölçümler

2 Ocak 2027'de HTTP, MQTT ve kesinti deneyleri Arch Linux üzerinde Docker
Engine 29.10.1 ve Compose 5.8.1 ile yeniden yürütüldü. Mevcut Docker
ağlarıyla çakışmamak için kabul koşusu 10.78 ile başlayan alt ağları kullandı.
Yukarıdaki varsayılan IP planı yeni kurulumlar için geçerlidir.

| Deney | Ham veri | Özet ve grafik | Günlük |
|---|---|---|---|
| HTTP | [CSV](results/raw/http_20270102T122112Z/) | [Özet](results/figures/http_20270102T122112Z/) | [Ağ profili](evidence/http_20270102T122112Z/) |
| MQTT | [CSV](results/raw/mqtt_20270102T122559Z/) | [Özet](results/figures/mqtt_20270102T122559Z/) | [Ağ profili](evidence/mqtt_20270102T122559Z/) |
| Kesinti | [CSV ve Docker olayları](results/raw/failover_20270102T130809Z/) | [Özet](results/figures/failover_20270102T130809Z/) | [Caddy](evidence/failover_20270102T130809Z/) |

[Son kabul kayıtları](evidence/20270102T122058Z-final-acceptance/) temiz
kurulum, sürüm listesi, erişim ve profil temizliği kanıtlarını içerir.

## Durdurma ve temizleme

`./scripts/down.sh` konteynerleri ve ağları kaldırır. Sertifikalar ve yerel
MQTT kimlik bilgileri saklanır.

`./scripts/down.sh --clean` proje verilerini ve `config/mosquitto/generated/`
dizinini de siler. Bir sonraki kurulumda Caddy yeni bir kök sertifikası,
`./scripts/mqtt-setup.sh` ise yeni MQTT sertifikaları ve test parolaları
oluşturur. Her iki işlemden sonra da imajlar ve test kayıtları bilgisayarınızda
kalır.

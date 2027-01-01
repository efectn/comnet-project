# Rapor bölümü: MQTT deneyleri ve kesinti analizi (Aşama 4)

Bu metin `rapor.pdf` için hazırlanan ham bölümdür. Raporun 6–10. bölümlerinin
Aşama 4 ile ilgili kısımlarını kapsar. Bütün sayılar depodaki ham verilerden
`scripts/analyze_mqtt.py` ve `scripts/analyze_failover.py` ile yeniden üretilebilir.

## Ortam

Ölçümler 1 Ocak 2027'de Docker Engine 28.0.4 ile, Apple Silicon bir
bilgisayarda Docker Desktop'ın Linux sanal makinesinde (çekirdek
6.10.14-linuxkit, 8 sanal CPU, yaklaşık 4 GB bellek) yapıldı. Betikler aynı
sanal makinede Ubuntu 24.04 konteynerinden çalıştırıldı. Bütün konteynerler aynı
çekirdek saatini kullandığı için gönderim ve alım zamanları karşılaştırılabilir.

## MQTT deneyi

### Yöntem

Üç profil × iki QoS düzeyi × üç tekrar, toplam 18 koşu yapıldı. Her koşuda iki
sensör saniyede bir mesajla 120'şer mesaj gönderdi; toplam 4320 mesaj üretildi.
Abonelik QoS düzeyi 1, `retain` kapalı, oturumlar `clean_start` ile açıldı.
Yayın bittikten sonra 15 saniye beklendi. `netem` kuralı yalnızca sensörlerin
çıkış arayüzüne uygulandı.

Teslim oranı = benzersiz `(experiment_id, sensor_id, seq)` / üretilen mesaj × 100.
Gecikme = alım zamanı − gönderim zamanı. p95, sıralı ölçümlerde
`ceil(0,95 × n)` sırasındaki değerdir.

### Sonuçlar

Değerler üç tekrarın ortalaması, parantez içi en küçük–en büyük değerdir.

| Profil | QoS | Benzersiz teslim | Yinelenen | Medyan (ms) | p95 (ms) | En yüksek tekil gecikme (ms) |
|---|---|---|---|---|---|---|
| P0 | 0 | %100 (720/720) | 0 | 2,96 (2,50–3,85) | 9,37 (6,54–14,35) | 33,79 |
| P0 | 1 | %100 (720/720) | 0 | 3,80 (3,51–4,04) | 12,53 (8,68–14,99) | 139,25 |
| P1 | 0 | %100 (720/720) | 0 | 54,97 (54,41–55,36) | 62,12 (60,88–63,67) | 103,60 |
| P1 | 1 | %100 (720/720) | 0 | 54,71 (54,04–55,34) | 62,65 (60,13–65,02) | 154,25 |
| P2 | 0 | %100 (720/720) | 0 | 55,24 (55,05–55,49) | 63,03 (62,83–63,21) | 567,71 |
| P2 | 1 | %100 (720/720) | 0 | 55,32 (54,83–55,61) | 63,09 (60,37–64,55) | 322,17 |

Her tekrarın sonucu
[summary_repeats.csv](../results/figures/mqtt_20270101T091151Z/summary_repeats.csv)
dosyasındadır.

![MQTT teslim oranı](../results/figures/mqtt_20270101T091151Z/mqtt_delivery_rate.png)
![MQTT p95 gecikmesi](../results/figures/mqtt_20270101T091151Z/mqtt_p95.png)
![MQTT medyan gecikmesi](../results/figures/mqtt_20270101T091151Z/mqtt_median.png)

### Yorum

- **Hipotez 2:** “P2'de QoS 1'in benzersiz teslim oranı en az QoS 0 kadar olur.”
  Sonuç hipotezle çelişmiyor, ancak iki oran eşit (%100). Bu veriler QoS 1'in
  teslimatta üstün olduğunu **göstermez**.
- **Paket kaybı mesaj kaybına dönüşmedi.** P2 sırasında `netem` iki sensörde
  toplam 38 paket düşürdü (19 + 19, yaklaşık 4055 gönderilen pakete karşılık).
  MQTT TCP üzerinde çalışır; TCP kaybolan paketi yeniden iletir. QoS farkının
  görülmesi için bağlantının kopması gibi bir durum gerekir; bu deneyde
  bağlantı kopması uygulanmadı.
- **Kaybın etkisi uzak kuyrukta görüldü.** 200 ms'yi aşan mesaj sayısı P0 ve
  P1'de 0, P2'de 12'dir (QoS 0'da 3, QoS 1'de 9; toplam 1440 mesaj). Bu, TCP
  yeniden iletim beklemesiyle uyumludur, ancak paket kaydı alınmadığı için
  doğrudan kanıtlanmadı. Oran %5'in altında olduğu için p95 değeri P1 ile P2
  arasında belirgin değişmedi.
- **Gecikme:** P1 ve P2 medyanı P0'a göre yaklaşık 51–52 ms arttı. Bu, eklenen
  50 ms tek yönlü çıkış gecikmesiyle uyumludur.
- **QoS 0 ve 1 gecikmesi:** P0'da QoS 1 ortalaması biraz yüksek, ancak p95
  aralıkları örtüşüyor. Üç tekrarla kesin bir fark olduğu söylenemez.

## Kesinti deneyi

### Yöntem

Normal ağda `client1` 90 saniye boyunca saniyede bir istek gönderdi (zaman aşımı
1 saniye). `app1` yaklaşık 30. saniyede durduruldu, 60. saniyede başlatıldı.
Deney üç kez tekrarlandı. Caddy `round_robin` kullanır ve `/health` yolunu iki
saniyede bir sorgular. Toparlanma süresi, `app1` sürecinin sonlandığı andan
(`die` olayı) sonraki ilk beş ardışık başarılı isteğin ilkine kadar geçen süredir.

### Sonuçlar

| Tekrar | Başarı | Başarısız (zaman aşımı) | Durma (s) | Başlama (s) | Toparlanma | Kesintide app2 yanıtı | app1'in dönüşü |
|---|---|---|---|---|---|---|---|
| 1 | 89/90 | 1 (0) | 30,49 | 60,58 | 1517 ms | 29 | 2425 ms |
| 2 | 90/90 | 0 (0) | 30,38 | 60,38 | Ölçüm çözünürlüğünde kesinti gözlenmedi | 30 | 623 ms |
| 3 | 89/90 | 1 (0) | 30,29 | 60,78 | 1712 ms | 29 | 2221 ms |

Ortalama başarı oranı %99,26 (98,89–100), ortalama başarısız istek 0,67 (0–1).
Kesinti görülen iki tekrarda toparlanma ortalaması 1615 ms'dir (1517–1712).
“app1'in dönüşü”, konteynerin başlamasından `app1`'in ilk yanıtına kadar geçen süredir.

![Kesinti zaman çizelgesi](../results/figures/failover_20270101T090706Z/failover_timeline.png)

### Yorum

- `app1` kapalıyken bütün başarılı yanıtlar `app2`'den geldi. `app1` her tekrarda
  sağlıklı bulunup sıraya döndü (Caddy günlüğünde `host is up`).
- İki başarısız istek HTTP 502 aldı. Caddy bu istekleri, sağlık kontrolü `app1`'i
  listeden çıkarmadan önce `app1`'e yöneltti; günlükteki hata
  `lookup app1 ... no such host`.
- 2. tekrarda sağlık kontrolü, `app1` durduktan yaklaşık 0,5 saniye sonra ve sıra
  `app1`'e gelmeden çalıştı. Yani sonuç, durdurma anının iki saniyelik kontrol
  döngüsüne göre konumuna bağlıdır.
- Bu mekanizma ikinci sunucuya yönlendirmedir; `app1`'i onarmaz ve Caddy'nin
  kendisi tek hata noktası olarak kalır.

## Hatalı denemeler ve düzeltmeler

1. **Kaybolan kesinti olayları.** İlk denemede `app1`'in durma ve başlama zamanları
   deney bittikten sonra `docker events --since` ile sorgulandı ve sonuç boş geldi.
   Docker yalnızca son 256 olayı saklar; sağlık kontrollerinin ürettiği `exec`
   olayları bu listeyi doldurmuştu. Olaylar artık deney boyunca canlı kaydediliyor.
2. **Kurulumda Compose çökmesi.** İmajlar ilk kez indirilirken Compose
   `fatal error: concurrent map writes` ile bir kez sonlandı. Bu, Compose'un
   kendi imaj indirme adımındaki bir hatadır. `./scripts/up.sh` yeniden
   çalıştırılınca kurulum tamamlandı; betikte değişiklik gerekmedi.

## Sınırlılıklar

- Her şey tek bilgisayarda çalıştı; gerçek ağ donanımı ve saat farkı yoktur.
- PDF'nin önerdiği 6 GB yerine sanal makinede yaklaşık 4 GB bellek vardı ve
  aynı anda başka konteynerler de çalışıyordu. Bu durum özellikle P0 gecikme
  dağılımını etkilemiş olabilir.
- HTTP deneyi (Aşama 3) başka bir ortamda yapıldı. HTTP ve MQTT gecikmeleri
  mutlak değer olarak karşılaştırılmamalıdır.
- Arka plandaki `live` sensör yayını deneyler sırasında sürdü. `netem` paket
  sayıları bu trafiği de içerir.
- Kesinti deneyinde istek aralığı 1 saniyedir; daha kısa kesintiler kaçabilir.

## Yapay zekâ desteği

Bu aşamadaki deney betikleri, analiz betikleri, test koşuları ve belgeler yapay
zekâ desteğiyle (Claude) hazırlandı. Sonuçlar depodaki ham ölçümlerden üretildi.

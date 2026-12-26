# Akıllı Kampüs Ağı — Grup 10

Her aşamanın sonunda bu dosyadaki ağ şemasını, tamamlanan işleri ve
kanıt bağlantılarını güncelleyin. Sonraki aşamaları etkileyen sorunları ve
çözümlerini geliştirme notlarına ekleyin. Kapsamı belirlerken proje PDF'sini esas alın.

## Mevcut durum

Görev 1–4 tamamlandı. Beş servis çalışıyor. Kesikli çizgiler ikinci aşamada
eklenecek bağlantıları gösteriyor. Şemadaki ağ geçitleri varsayılan kuruluma ait.

```mermaid
flowchart LR
    client1 --- u["users · 10.77.10.0/24 · Ağ geçidi 10.77.10.1"]
    client2 --- u
    u --- proxy
    proxy --- b["backend · 10.77.30.0/24 · Ağ geçidi 10.77.30.1"]
    b --- app1
    b --- app2
    b -.- collector
    b -.- broker
    broker -.- d["devices · 10.77.20.0/24 · Ağ geçidi 10.77.20.1"]
    d -.- sensor1
    d -.- sensor2
```

- `client1` ve `client2`, `portal.g10.test` üzerinden Caddy'ye TCP 443 ile
  bağlanır. Caddy TLS bağlantısını sonlandırır. `backend` içindeki HTTP
  trafiği şifrelenmez. Ana makineye port açılmaz.
- `app1` ve `app2` aynı Python kodunu çalıştırır. Ana sayfa `APP_ID` değerini
  döndürür. Caddy iki saniyede bir `/health` yolunu sorgular ve bir saniye
  içinde HTTP 200 bekler. İstekleri sağlıklı sunuculara sırayla dağıtır.
- `backend` dış erişime kapalıdır. Proxy IP paketlerini yönlendirmez.
  Servisler birbirini Docker DNS üzerinden bulur. IP adresleri değişebilir.
- İlk kurulumda Compose, henüz üyesi bulunmayan `devices` ağını atladı.
  Başlatma ve durdurma betiklerinde `--all-resources` seçeneği bu yüzden var.

## Geliştirme notları

- **Kesinti deneyi öncesinde** uygulama ve istemci servislerinde `init: true`
  ayarını koruyun. İlk denemede `docker compose stop app1 client1` 10,255 saniye
  sürdü ve iki süreç de zorla sonlandırıldı (çıkış kodu 137). `init: true`
  ile aynı komut 0,166 saniye sürdü (çıkış kodu 143). Bu süreler tek bir
  yerel ölçüme ait. Deneyde durdurma komutunun verildiği ve servisin
  durduğu anları ayrı kaydedin.
- **İstemci imajını** `client1` derler. `client2` aynı yerel imajı kullanır.
  Temiz kurulumda doğrudan `client2` başlatılırsa imaj bulunamayabilir.
- **İstemcileri yeniden oluşturduğunuzda** (örneğin `NET_ADMIN` ekledikten
  sonra) `./scripts/up.sh` çalıştırın. Betik Caddy'nin kök sertifikasını
  iki istemcinin de güven deposuna yükler. Özel anahtar proxy'de kalır.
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

## Sonraki aşamalar

1. Sera içi ve dışı sıcaklıkları için iki sensör, Mosquitto ve collector
   eklenecek. MQTT 5.0 trafiği TLS üzerinden TCP 8883 kullanacak.
   Konu biçimi `campus/g10/<sensor_id>/temperature` olacak. Konu izinlerini
   ve sensörlerin web sunucularına doğrudan erişemediğini ayrı ayrı sınayın.
2. Ağ profilleri ile HTTP ölçümlerini, ardından MQTT ve kesinti deneylerini
   hazırlayın. Ham verileri `results/raw/`, grafikleri `results/figures/`
   altında saklayın. Önceki ölçümlerin üzerine yazmayın.

Deney öncesinde iki hipotez belirlendi. P1'de HTTP yanıt süresinin 95.
yüzdelik değerinin P0'a göre artması bekleniyor. P2'de MQTT QoS 1 ile
benzersiz mesaj teslim oranının en az QoS 0 düzeyinde olması bekleniyor.

## Çalışma kuralları

- Kod ve commit mesajlarını İngilizce, belgeleri Türkçe yazın.
  Commit mesajlarında `feat:`, `test:` ve `docs:` gibi küçük harfli önekler kullanın.
- Compose dosyasında her servisi ayrı tanımlayın. Sabit sürüm etiketleri kullanın.
  Özel anahtarları, parolaları ve `.env` dosyasını Git'e eklemeyin.
- Değişikliklerden sonra ilgili betikleri çalıştırın. Yeni paket kayıtlarını
  kullanırken paket numaralarını yeniden kontrol edin.
- Raporun 10. bölümünde yapay zekâ desteğini açıklayın. İlk aşamada
  yapılandırma, Python uygulaması, betikler, testler ve belgeler için
  yapay zekâdan yararlanıldı.

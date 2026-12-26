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

Aşağıdaki sayılar deney planına aittir. Henüz ölçüm yapılmadı.

### Aşama 2 — MQTT ve veri toplama (Görev 5–6)

- Mosquitto'yu `devices` ve `backend` ağlarına bağlayın. IP yönlendirmesini
  ve anonim erişimi kapatın. MQTT 5.0 için TLS ve TCP 8883 kullanın.
  Test hesaplarını ve sertifikaları yerel olarak oluşturun.
- `sensor1` sera içini, `sensor2` dış ortamı temsil eder. İki farklı sıcaklık
  dağılımı tanımlayın. Ortak Python kodu hem sürekli yayını hem de belirli
  sayıda mesaj göndermeyi desteklesin. Varsayılan aralık bir saniyedir.
- Her sensör yalnızca kendi `campus/g10/<sensor_id>/temperature` konusuna
  yazabilsin. Grup adını `GROUP_ID` değerinden alın. `collector` iki konuyu
  da okuyabilsin, hiçbirine yazamasın. Her servis için ayrı hesap kullanın.
- JSON mesajında `experiment_id`, `sensor_id`, `seq`, `sent_at` ve `value`
  alanlarını taşıyın. Alıcı, mesajı aldığı anda `received_at` değerini ekleyip
  CSV'ye kaydetsin. Yinelenen mesajları analiz öncesinde silmeyin.
- En az 60 saniye veri toplayın. Sertifika zincirini ve sunucu adını doğrulayın.
  Yanlış parolayı, diğer sensörün konusuna yazmayı ve alıcının yayın yapmasını
  ayrı ayrı sınayın. Yetkisiz mesajın ulaşmadığını ve broker kaydını gösterin.
  Ağ yalıtımını ayrıca çalışan web sunucularının IP ve portlarına bağlanarak sınayın.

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
  yapay zekâdan yararlanıldı.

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

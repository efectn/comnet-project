# Ekip üyelerinin katkıları

## Muhammed Efe Cetin — Görev 1–4

- Docker Compose ile üç ağı, iki istemciyi ve iki web sunucusunu yapılandırdı.
- Python ile web uygulamasını geliştirdi. Caddy üzerinde HTTPS, yük dağıtımı ve sağlık denetimlerini yapılandırdı.
- Kurulum ve test betiklerini hazırladı. Ağ yalıtımını sınadı, paketleri kaydedip inceledi.

## Arda Berat Kosor — Görev 5 ve Görev 6 (MQTT veri toplama)

- Eclipse Mosquitto broker servisini MQTT 5.0, TLS (TCP 8883), parola doğrulama ve `acl_file` yetkilendirmesiyle yapılandırdı; yerel CA, sunucu sertifikası ve test hesapları için kurulum betiğini hazırladı.
- Sera iç ve dış ortam sıcaklık dağılımlarını üreten ortak Python sensör uygulamasını (`sensor1`, `sensor2`) ve ölçümleri `snake_case` CSV formatında kaydeden `collector` uygulamasını geliştirdi.
- TLS/sunucu adı doğrulaması, kimlik doğrulama/ACL reddi, ağ yalıtımı ve 60 saniyelik veri toplama için `scripts/check-mqtt.sh` test betiğini hazırladı ve proje belgelerini güncelledi.

## Arda İnanç — Görev 6 (HTTP ölçümü) ve Görev 7

- P0/P1/P2 profillerini uygulayan `scripts/netem.sh` betiğini ekledi, deney konteynerlerine `NET_ADMIN` yetkisi tanımladı ve kuralın uygulanıp kaldırıldığını doğruladı.
- HTTP ölçüm aracını, deney otomasyonunu ve analiz betiğini ekledi.
- Değişikliklerden önce ve sonra Aşama 1 ve 2 testlerini çalıştırdı.
- Üç profil ve üçer tekrarla 900 ölçümlük HTTP deneyini yürüttü, p95 ve başarı oranı grafiklerini ham veriden üretti.
- Zaman aşımına uğrayan isteği ham veri ve proxy kayıtlarında inceledi.
- Kurulum ve kullanım belgelerini güncelledi.

## Harun Dönder — Görev 6 (MQTT deneyleri), Görev 8 ve son testler

- Üç profil, iki QoS düzeyi ve üç tekrarla 18 MQTT deneyini otomatikleştiren `scripts/run-mqtt.sh` betiğini ve teslim oranı, yinelenme ve gecikme analizini (`scripts/analyze_mqtt.py`) ekledi.
- `app1` kesintisini üç kez yineleyen `scripts/run-failover.sh` betiğini ve toparlanma süresi analizini (`scripts/analyze_failover.py`) ekledi; HTTP ölçüm aracına sabit hızlı istek seçeneği kazandırdı.
- 4320 mesajlık MQTT deneyini ve üç kesinti tekrarını yürüttü; grafikleri ham veriden üretti.
- Kaybolan Docker olayları sorununu bulup düzeltti; temiz kurulumu ve önceki aşamaların testlerini yeniden çalıştırdı.
- Kurulum ve kullanım belgelerini güncelledi, Aşama 4 rapor bölümünü hazırladı.

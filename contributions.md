# Ekip üyelerinin katkıları

## Muhammed Efe Cetin — Görev 1–4

- Docker Compose ile üç ağı, iki istemciyi ve iki web sunucusunu yapılandırdı.
- Python ile web uygulamasını geliştirdi. Caddy üzerinde HTTPS, yük dağıtımı ve sağlık denetimlerini yapılandırdı.
- Kurulum ve test betiklerini hazırladı. Ağ yalıtımını sınadı, paketleri kaydedip inceledi.

## Arda Berat Kosor — Görev 5 ve Görev 6 (MQTT veri toplama)

- Eclipse Mosquitto broker servisini MQTT 5.0, TLS (TCP 8883), parola doğrulama ve `acl_file` yetkilendirmesiyle yapılandırdı; yerel CA, sunucu sertifikası ve test hesapları için kurulum betiğini hazırladı.
- Sera iç ve dış ortam sıcaklık dağılımlarını üreten ortak Python sensör uygulamasını (`sensor1`, `sensor2`) ve ölçümleri `snake_case` CSV formatında kaydeden `collector` uygulamasını geliştirdi.
- TLS/sunucu adı doğrulaması, kimlik doğrulama/ACL reddi, ağ yalıtımı ve 60 saniyelik veri toplama için `scripts/check-mqtt.sh` test betiğini hazırladı ve proje belgelerini güncelledi.

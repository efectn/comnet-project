# Akıllı Kampüs Ağı — Grup 10

Kampüs portalına iki istemciden de `https://portal.g10.test` adresiyle
erişilir. Caddy, gelen istekleri iki web sunucusuna sırayla iletir.
İstemciler bu sunuculara doğrudan bağlanamaz.

## Ağ düzeni

| Ağ | Alt ağ | Ağ geçidi | Bağlı servisler |
|---|---|---|---|
| users | 10.77.10.0/24 | 10.77.10.1 | client1, client2, proxy |
| devices | 10.77.20.0/24 | 10.77.20.1 | Henüz kullanılmıyor |
| backend | 10.77.30.0/24 | 10.77.30.1 | proxy, app1, app2 |

İstemciler Caddy'ye 443 numaralı porttan HTTPS ile bağlanır. Caddy, TLS
bağlantısını sonlandırır ve istekleri 8080 numaralı porttan web sunucularına
iletir. `backend` ağındaki bu HTTP trafiği şifrelenmez. Ana makinede
herhangi bir port açılmaz.

## Kurulum

Linux üzerinde Bash, Docker Engine ve `--all-resources` seçeneğini destekleyen
Docker Compose gerekir. Paket kayıtlarını incelemek için bilgisayarınıza
TShark da kurun. İlk kurulumda Docker imajlarını ve gerekli paketleri
indirmek için internet bağlantısı gerekir.

Proje dizininde şu komutu çalıştırın.

```bash
./scripts/up.sh
```

Varsayılan ayarlarla `.env` dosyası oluşturmanız gerekmez. Alt ağlardan biri
mevcut ağlarınızla çakışıyorsa `.env.example` dosyasını `.env` adıyla
kopyalayıp ilgili adres aralığını değiştirin. Sistem çalışıyorsa önce
`./scripts/down.sh` ile durdurun, ardından yeniden başlatın.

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

## Testler ve paket kayıtları

```bash
./scripts/check.sh
./scripts/capture.sh
```

İlk betik ağ ayarlarını, ad çözümlemeyi, sertifikayı ve yük dağıtımını
denetler. [Caddy kayıtlarından](evidence/20261226T231002Z-9SIwn7/proxy.log)
her iki istemcinin de HTTP 200 yanıtı aldığını doğrular. Yük dağıtımı
testinde istek sırasını bozmamak için portala başka istek göndermeyin.

Betik, her sunucunun çalıştığını doğruladıktan sonra iki istemciden de
sunucuya doğrudan bağlanmayı dener. Ağ yalıtımı sayesinde dört bağlantı
denemesinin de başarısız olması beklenir.

İkinci betik `client1` üzerinden DNS, ARP, TCP ve TLS paketlerini kaydeder.
Her çalıştırmada [evidence](evidence/) altında yeni bir dizin açılır.
Aşağıdaki paket numaraları depodaki örnek kayıtlara aittir.

- [DNS kaydında](evidence/20261226T225958Z-UT2nwz/dns.pcap) 1. paket
  `portal.g10.test` sorgusunu, 2. paket ise `10.77.10.4` yanıtını içerir.
  Bu adres, [test çıktısındaki](evidence/20261226T230019Z-bcrk44/check.log)
  proxy adresiyle eşleşir. Docker, konteynerlere IP adreslerini DHCP
  kullanmadan atar. Adları kendi DNS hizmetiyle (`127.0.0.11`) çözer.
  Bunun için ayrı bir yetkili DNS sunucusu kurulmaz.
- [HTTPS kaydında](evidence/20261226T225958Z-UT2nwz/https.pcap) ilk iki
  pakette istemci ARP ile proxy'nin MAC adresini öğrenir. 3–5. paketlerde
  TCP bağlantısı kurulur. 6. pakette istemci `ClientHello` ile sunucu adını
  iletir. 8. pakette sunucu `ServerHello` ile TLS 1.3'ü seçer.

## Durdurma ve temizleme

`./scripts/down.sh` konteynerleri ve ağları kaldırır. Sertifikalar saklanır.

`./scripts/down.sh --clean` proje verilerini de siler. Bir sonraki kurulumda
Caddy yeni bir kök sertifikası oluşturur. Her iki işlemden sonra da imajlar
ve test kayıtları bilgisayarınızda kalır.

# Akıllı Kampüs Ağı — Grup 10

Kampüs portalına iki istemciden de `https://portal.g10.test` adresiyle
erişilir. Caddy, gelen istekleri iki web sunucusuna sırayla iletir.
İstemciler bu sunuculara doğrudan bağlanamaz.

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
Caddy'de kalır.

## Testler ve paket kayıtları

```bash
./scripts/check.sh
./scripts/capture.sh
```

İlk betik ağ ayarlarını, ad çözümlemeyi, sertifikayı ve yük dağıtımını
denetler. Test sırasında portala başka istek göndermeyin. Betik her iki
sunucunun da çalıştığını doğruladıktan sonra istemcilerden sunuculara
doğrudan bağlanmayı dener. Bu dört denemenin zaman aşımına uğraması beklenir.

İkinci betik `client1` üzerinden DNS, ARP, TCP ve TLS paketlerini kaydeder.
Her çalıştırmada [evidence](evidence/) altında yeni bir dizin açılır.
[Ağ şeması ve paket açıklamaları](AGENTS.md) grup 10'un kayıtlarına dayanır.

## Durdurma ve temizleme

`./scripts/down.sh` konteynerleri ve ağları kaldırır. Sertifikalar saklanır.

`./scripts/down.sh --clean` proje verilerini de siler. Bir sonraki kurulumda
Caddy yeni bir kök sertifikası oluşturur. Her iki işlemden sonra da imajlar
ve test kayıtları bilgisayarınızda kalır.

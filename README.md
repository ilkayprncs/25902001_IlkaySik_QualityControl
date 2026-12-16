# P15 · Üretim Hattı Görsel Kalite Kontrol

Üretim hattındaki parçaların fotoğraflarını derin öğrenme modeliyle **sağlam** ya da
**hatalı** olarak sınıflandıran, partileri izleyen ve hata oranı yükselince partiyi
durduran kalite kontrol sistemi.

- **Roller:** hat operatörü, kalite mühendisi, fabrika yöneticisi (yalnızca rapor),
  hat kamerası (API anahtarıyla)
- **Ana veriler:** üretim hatları, partiler, parça görüntüleri, model sürümleri,
  muayene sonuçları, mühendis düzeltmeleri, hat olayları
- **Web arayüzü:** `http://localhost/` — giriş, görüntü gönderme, onay listesi, rapor
- **API belgesi:** `/api/docs` (OpenAPI şeması: `/api/openapi.json`)

---

## 1. Kurulum (final günü bu adımlar yeterlidir)

Gereken: Docker ve Docker Compose v2. Başka hiçbir ön koşul yoktur.

```bash
git clone <depo-adresi> kkontrol
cd kkontrol
cp .env.example .env
docker compose up -d --build
```

Yaklaşık 2–3 dakika sonra altı servis de ayaktadır:

```bash
docker compose ps
curl -s http://localhost/saglik
```

Beklenen çıktı:

```json
{"durum":"ok","veritabani":"ok","redis":"ok","surum":"<commit-sha>"}
```

Migration'lar ve örnek veri (seed) ilk açılışta kendiliğinden uygulanır.
Örnek kullanıcılar:

| Kullanıcı  | Parola        | Rol                 |
|------------|---------------|---------------------|
| `operator` | `operator123` | hat_operatoru       |
| `muhendis` | `muhendis123` | kalite_muhendisi    |
| `yonetici` | `yonetici123` | fabrika_yoneticisi  |
| `kamera`   | `kamera123`   | hat_kamerasi        |

`kamera` kullanıcısının API anahtarı ilk açılış loglarında yazar
(`docker compose logs web | grep "kamera API"`); yenisi için:
`POST /api/kullanicilar/{id}/api-anahtari` (kalite mühendisi yetkisiyle).

Seed'i kapatmak için `.env` içinde `SEED_CALISTIR=0` yapın.

### Web arayüzü

Tarayıcıdan `http://localhost/` adresini açın ve `muhendis / muhendis123` ile girin.
Arayüz nginx tarafından statik dosya olarak sunulur (`arayuz/` klasörü); ek servis
ya da derleme adımı gerektirmez, API'yi aynı adres üzerinden kullanır.

| Ekran | Ne yapar |
|---|---|
| **Muayene** | Parti seçip görüntü sürükleyin; karar, güven skoru ve kayan pencere hata oranı canlı güncellenir |
| **Hatlar ve partiler** | Hat ekleme, parti açma/kapatma, durdurulan partiyi yeniden başlatma, vardiya sonu raporu, hat olayları |
| **Onay listesi** | Belirsiz sonuçlar; kalite mühendisi gerekçe yazarak düzeltir (sonuç değişmez, düzeltme ayrı kayıt olur) |
| **Rapor** | Hat/parti bazında hata ve belirsiz oranı, model sürümüne göre düzeltme oranı, `X-Cache` rozeti |
| **Model sürümleri** | `.onnx` yükleme; yeni sürüm aktif olur, önceki pasife düşer |
| **🔔 Bildirimler** | Arka plan işlerinin ürettiği bildirimler (parti durdurma, belirsiz sonuç, rapor hazır) |

Menüler role göre değişir: hat operatörü onay listesini ve model yüklemeyi görmez,
fabrika yöneticisi görüntü gönderemez ve parti açamaz.

Sunumdaki canlı gösterim için pratik akış: bir parti açın, arka arkaya
`saglam__0.95.png` dosyaları gönderin, sonra iki tane `hatali__0.99.png` gönderin —
kayan pencere oranı eşiği aştığı anda parti kendiliğinden "durduruldu" olur,
bildirim düşer ve yeni görüntü 409 ile reddedilir.

### Hızlı deneme (API ile)

```bash
TOKEN=$(curl -s -X POST http://localhost/api/giris \
  -H 'Content-Type: application/json' \
  -d '{"kullanici_adi":"muhendis","parola":"muhendis123"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])')

# Parti aç
curl -s -X POST http://localhost/api/partiler -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"hat_id":1,"kod":"LOT-100"}'

# Görüntü gönder (VISION_MODU=sahte iken karar dosya adından okunur)
curl -s -X POST http://localhost/api/partiler/1/goruntuler \
  -H "Authorization: Bearer $TOKEN" -F "dosya=@saglam__0.55.png;type=image/png"

# Onay listesi, rapor, bildirimler
curl -s -H "Authorization: Bearer $TOKEN" http://localhost/api/onay-listesi
curl -si -H "Authorization: Bearer $TOKEN" http://localhost/api/rapor | grep -i x-cache
curl -s -H "Authorization: Bearer $TOKEN" http://localhost/api/bildirimler
```

---

## 2. Mimari

Altı konteyner; dışarıya **yalnızca nginx** açılır, `8000` portu dışa kapalıdır.

```
             ┌────────┐
  istemci ──▶│ nginx  │ :80 (ve :443)
             └───┬────┘
                 │ web:8000 (expose, dışa kapalı)
             ┌───▼────┐        ┌──────────┐
             │  web   │───────▶│ postgres │  (adlandırılmış volume)
             │Gunicorn│        └──────────┘
             └───┬────┘        ┌──────────┐
                 │ kuyruk ────▶│  redis   │  (kuyruk + önbellek)
             ┌───▼────┐        └──────────┘
             │ worker │───────▶┌──────────┐
             │  (RQ)  │  HTTP  │  vision  │  (ONNX Runtime, CPU)
             └────────┘        └──────────┘
```

| Servis     | Görevi                                                        |
|------------|---------------------------------------------------------------|
| `nginx`    | Ters vekil; tek dış kapı; 210 MB gövde sınırı (model yükleme)  |
| `web`      | FastAPI + Gunicorn/Uvicorn; API, kurallar, kimlik doğrulama    |
| `worker`   | RQ worker; sınıflandırma, parti raporu, CSV dışa aktarım       |
| `vision`   | **Ek bileşen:** ONNX Runtime ile CPU'da görüntü sınıflandırma  |
| `postgres` | Kalıcı veri (volume: `postgres_verisi`)                       |
| `redis`    | Kuyruk ve rapor önbelleği (volume: `redis_verisi`)            |

Her serviste `healthcheck` ve `restart: unless-stopped` vardır. Görüntüler ve
model dosyaları `veri` ve `modeller` adlı volume'larda tutulur.

Modelin web imajına girmemesi bilinçlidir: model yalnızca `vision` konteynerinde
çalışır, worker ona HTTP ile sorar. Böylece web imajı küçük kalır ve CI hızlıdır.

---

## 3. Ortam değişkenleri

Hepsi `.env` ile değiştirilebilir; depoda yalnızca `.env.example` bulunur.
Zamana ve sınıra bağlı bütün kurallar değişkendir, böylece testlerde kısaltılabilir.

| Değişken | Varsayılan | Anlamı |
|---|---|---|
| `POSTGRES_DB` / `POSTGRES_USER` / `POSTGRES_PASSWORD` | `kkontrol` | Veritabanı |
| `JWT_GIZLI_ANAHTAR` | `degistir-beni` | JWT imza anahtarı (üretimde değiştirin) |
| `JWT_SURE_DK` | `720` | Token geçerlilik süresi (dakika) |
| `KARAR_ESIGI` | `0.80` | Güven bunun altındaysa karar **belirsiz** olur |
| `PENCERE` | `20` | Kayan pencere boyutu (son kaç karar) |
| `HATA_ORANI_ESIGI` | `0.10` | Pencerede bu oran **aşılırsa** parti durur |
| `GORUNTU_MAKS_MB` | `5` | Görüntü boyut sınırı (aşılırsa 413) |
| `MODEL_MAKS_MB` | `200` | Model dosyası sınırı (aşılırsa 413) |
| `GORUNTU_SAKLAMA_GUN` | `30` | Görüntülerin silinme süresi (KVKK) |
| `GORUNTU_SIHIRLI_BAYT_DENETIMI` | `true` | Dosya içeriği gerçekten JPEG/PNG mi |
| `ONBELLEK_SN` | `60` | Rapor önbellek süresi (`X-Cache`) |
| `SAYFA_BOYUT_VARSAYILAN` / `SAYFA_BOYUT_MAKS` | `20` / `100` | Sayfalama |
| `GIRIS_DENEME_SINIRI` | `5` | Bu kadar hatalı denemeden sonra 429 |
| `GIRIS_SINIR_PENCERE_SN` | `60` | Deneme sayacı penceresi (saniye) |
| `VISION_MODU` | `sahte` | `sahte` (dosya adından) / `gercek` (ONNX) |
| `VISION_MODEL_YOLU` | `/veri/modeller/kalite.onnx` | Model dosyası |
| `VISION_SINIF_SIRASI` | `hatali,saglam` | Model çıkışındaki sınıf sırası |
| `VISION_GIRDI_BOYUTU` | `224` | Modelin girdi kenarı (piksel) |
| `MODEL_URL` | boş | Doluysa model imaj oluşturulurken indirilir |
| `NGINX_PORT` | `80` | Dış port |
| `SEED_CALISTIR` | `1` | Açılışta örnek veri yüklensin mi |
| `SURUM` | `yerel` | Çalışan imajın commit SHA'sı (`/saglik`) |

---

## 4. İş kuralları ve durum kodları

| Kural | Davranış |
|---|---|
| Her sonuç, kararı veren model sürümüyle saklanır | `model_surumu_etiketi` sonuçta yer alır |
| Sonuç sonradan değiştirilemez | `PUT/PATCH/DELETE /api/sonuclar/{id}` → **409** |
| Düzeltme ayrı kayıt olarak eklenir | `POST /api/sonuclar/{id}/duzeltmeler` → **201**, geçmiş `/gecmis` ucunda |
| Güven < `KARAR_ESIGI` | Karar **belirsiz**, kalite mühendisinin `/api/onay-listesi` ucuna düşer |
| Düzeltmeyi yalnızca kalite mühendisi yapar | Diğer roller → **403** |
| Düzeltmede gerekçe zorunlu | Gerekçesiz/boş → **422** |
| Son `PENCERE` kararın hatalı oranı `HATA_ORANI_ESIGI`'ni **aşarsa** | Parti `durduruldu` + bildirim üretilir |
| Orana yalnızca `saglam` ve `hatali` girer | `belirsiz` sayılmaz |
| Durdurulmuş/kapatılmış partiye görüntü | **409** |
| Durdurulan partiyi yalnızca kalite mühendisi başlatır | Diğer roller → **403** |
| Görüntü JPEG/PNG ve ≤ 5 MB | Tür hatası **415**, boyut hatası **413** |
| Model `.onnx` ve ≤ 200 MB | **415** / **413**; yüklenince önceki sürüm pasif olur |
| Fabrika yöneticisi görüntü göndermez, parti açmaz | **403** |
| Girişte dakikada 5 hatalı denemeden sonra | **429** |

Eşik **aşılma** koşuludur: oran eşiğe *eşitse* parti durmaz (ör. 20 kararda 2 hatalı
= 0,10 → durmaz; 3 hatalı = 0,15 → durur).

Eşzamanlılık: parti durdurma denetimi parti satırı `SELECT … FOR UPDATE` ile
kilitlenerek yapılır, böylece aynı anda işlenen iki görüntüde parti bir kez durur
ve tek bildirim üretilir.

Bütün hatalar `{"hata": "açıklama"}` biçimindedir; liste uçlarında sayfalama
(`?sayfa=&boyut=`, `boyut` en fazla 100) vardır ve yanıt
`{"toplam","sayfa","boyut","ogeler"}` döner.

---

## 5. Görüntü sınıflandırma modeli

### 5.1 Sahte mod (iş kuralları ve CI testleri)

`VISION_MODU=sahte` iken model çalışmaz; karar ve güven **dosya adından** okunur:

```
hatali__0.93.png  ->  karar: hatalı, güven 0,93
saglam__0.55.png  ->  karar: sağlam, güven 0,55 -> eşiğin altında -> "belirsiz"
```

### 5.2 Gerçek mod (model başarımı)

`VISION_MODU=gercek` iken `vision` konteyneri modeli **ONNX Runtime ile CPU'da**
çalıştırır (GPU gerekmez). Kullanılan kütüphaneler: `onnxruntime`,
`opencv-python-headless`.

**Veri seti:** **DAGM 2007** — endüstriyel optik muayene için yapay olarak
üretilmiş doku yüzey görüntüleri,
<https://huggingface.co/datasets/hdtech/dagm_defect_detection_textured_surfaces>
Veri kümesi 10 doku sınıfından 16 100 görüntü içerir; bir görüntünün yanında
kusur maskesi (`<numara>_label.PNG`) varsa o görüntü **hatalı**, yoksa
**sağlam** sayılır. Görüntüler bilgisayarda üretilmiştir, gerçek kişi verisi
içermez (Yönerge §7).

Veri kümesi dengesizdir (yaklaşık 1 hatalı / 7 sağlam). `egitim/veri_hazirla.py`
arşivi okur, her bölümde sağlam görüntüleri hatalı sayısına eşitler ve eğitim
klasör düzenini oluşturur:

```bash
cd egitim
python veri_hazirla.py --arsiv dagm.zip --cikti veri/dagm --boyut 256
# train/hatali: 1046 · train/saglam: 1046
# test/hatali:  1054 · test/saglam:  1054
```

Kaggle *casting product* veri kümesinin klasör adları (`def_front` / `ok_front`)
da desteklenir; her iki durumda da alfabetik sıralama hatalı sınıfı 0. indise
koyar ve `VISION_SINIF_SIRASI=hatali,saglam` ile uyumlu olur.

**Model:** ImageNet'te önceden eğitilmiş **ResNet18** (`torchvision`,
lisans: BSD-3-Clause) son katmanı iki sınıfa uyarlanarak ince ayarlanır
(transfer öğrenme), sonra ONNX'e aktarılır.

**Eğitim (depoda `egitim/egit.py`):**

```bash
cd egitim
pip install -r requirements.txt
python egit.py --veri veri/dagm --cikti kalite.onnx --donem 6
```

Betik her dönemde test doğruluğunu yazar, en iyi dönemin ağırlıklarını saklar ve
sonunda ONNX dosyasını üretir (girdi `1×3×320×320`, çıkış 2 sınıf; sınıf sırası
`hatali,saglam`). Öğrenme oranı kosinüs eğrisiyle düşürülür.

**Karma eğitim.** Model iki veri setinin **birleşimiyle** eğitilir: DAGM 2007 ve
Kaggle *casting product*. Tek veri setiyle eğitilen model diğerinde zayıf
kalıyordu; karma eğitim ikisinde de yüksek başarım verir. `veri_hazirla.py`
`--ekle` seçeneğiyle ikinci arşivi aynı çıktı dizinine ekler:

```bash
python veri_hazirla.py --arsiv dagm.zip     --cikti veri/karma --boyut 384
python veri_hazirla.py --arsiv casting.zip  --cikti veri/karma --boyut 384 --ekle --en-fazla 1600
python egit.py --veri veri/karma --cikti kalite.onnx --donem 14 --boyut 320
```

**Eğitilen modelin sonuçları** (4 çekirdekli CPU, 14 dönem, ~1 saat 50 dakika):

| Dönem | 1 | 3 | 5 | 7 | 10 | 12 | 14 |
|---|---|---|---|---|---|---|---|
| Test doğruluğu | %66,2 | %85,6 | %85,6 | %94,4 | %98,9 | %99,1 | %99,2 |

2632 görüntülük ayrık test bölümünde ölçülen sonuçlar:

| | Ham doğruluk | T3-etkin* | "belirsiz" |
|---|---|---|---|
| Casting | %99,81 | %99,81 | 0 |
| DAGM | %99,10 | %98,81 | 12 |
| **Toplam** | **%99,24** | **%99,01** | **12** |

\* T3-etkin: güveni `KARAR_ESIGI`'nin (0.80) altında kalan kararlar **"belirsiz"**
olur ve yönergenin T3 ölçütünde **yanlış** sayılır.

Yönergenin T3 eşiği 20 görüntüde en az 17 doğru. Çalışan sistem üzerinden
(API → kuyruk → vision) ölçülen sonuçlar: **casting 20/20**, **DAGM 19/20**.

**Girdi boyutu önemlidir.** Aynı model 224×224 ile eğitildiğinde doğruluk %80'de
kalıyor: DAGM kusurları doku üzerinde ince izler, küçültme sırasında kayboluyor.
Bu yüzden veri 384'te hazırlanır, eğitim ve çıkarım 320'de yapılır. Çıkarım
tarafında `VISION_GIRDI_BOYUTU` değişkeni eğitimdeki `--boyut` ile **aynı**
olmalıdır.

**Model dosyası doğrulanır:** yükleme sırasında uzantıya bakmak yetmez; dosya
vision servisine yüklettirilip gerçekten çalışan bir ONNX modeli olduğu
sınanır. Bozuk ya da ONNX olmayan bir dosya **422** ile reddedilir (aksi hâlde
aktif sürüm olup bütün sınıflandırmaları bozardı). Vision servisine
ulaşılamazsa yükleme **503** verir.

**Modeli sisteme yükleme** (model dosyası git deposunda **tutulmaz**):

```bash
# 1) API ile sürüm olarak yükleyin (önceki sürüm pasif olur)
curl -X POST http://localhost/api/model-surumleri \
  -H "Authorization: Bearer $TOKEN" \
  -F "dosya=@egitim/kalite.onnx" -F "etiket=resnet18-karma-v2" \
  -F "notlar=DAGM 2007 + Kaggle casting, ResNet18 transfer ogrenme"

# 2) Gerçek moda geçin (girdi boyutu eğitimdekiyle ayni olmali)
sed -i 's/^VISION_MODU=.*/VISION_MODU=gercek/; s/^VISION_GIRDI_BOYUTU=.*/VISION_GIRDI_BOYUTU=320/' .env
docker compose up -d vision worker
```

#### Eğitilmiş modeli hazır indirme

Eğitilmiş model bu deponun **Releases** bölümünde yayımlanmıştır (git geçmişinde
**tutulmaz**; `.gitignore` içinde `*.onnx`):

<https://github.com/ilkayprncs/25902001_IlkaySik_QualityControl/releases/tag/model-resnet18-karma-v2>

```bash
MODEL_ADRESI=https://github.com/ilkayprncs/25902001_IlkaySik_QualityControl/releases/download/model-resnet18-karma-v2/kalite.1.onnx
curl -L -o kalite.onnx "$MODEL_ADRESI"
sha256sum kalite.onnx
# beklenen: 924e942049272fecb8dc6de7e9b48978e4eadbd369087958bad454983041dc9b
```

Modeli ya yukarıdaki gibi API ile sürüm olarak yükleyin, ya da `.env` içinde
şu değişkeni verin; `vision` imajı oluşturulurken dosya kendiliğinden iner
(`vision/model_indir.sh`):

```bash
MODEL_URL=https://github.com/ilkayprncs/25902001_IlkaySik_QualityControl/releases/download/model-resnet18-karma-v2/kalite.1.onnx
VISION_MODU=gercek
VISION_GIRDI_BOYUTU=320
```

Üçüncü seçenek: dosyayı doğrudan `modeller` volume'una koymak. **Model hiçbir
durumda commit edilmez.**

**ONNX boru hattı duman testi:** `egitim/duman_modeli_uret.py`, eğitim verisi
olmadan küçük bir ONNX modeli üretir (parlaklığa bakar). Gerçek mod yolunun
(dosya okuma → ön işleme → çıkarım → karar → izlenebilirlik) çalıştığını
doğrulamak içindir; puanlanan model bu değildir.

### 5.3 Kişisel veri

Görüntüler `GORUNTU_SAKLAMA_GUN` sonunda silinir
(`POST /api/bakim/eski-goruntuleri-sil` işi). Testlerde yalnızca izinli/açık veri
setlerinden görüntü kullanılır; gerçek kişisel veri kullanılmaz.

---

## 6. Arka plan işleri ve önbellek

Redis kuyruğu (RQ) üzerinden `worker` servisinde çalışır. Worker kapalıyken
kuyruğa giren iş kaybolmaz; worker açılınca tamamlanır.

| İş | Tetikleyici |
|---|---|
| Görüntüyü sınıflandır + önizleme üret | Görüntü yüklenince kendiliğinden |
| Vardiya sonu parti raporu | `POST /api/partiler/{id}/vardiya-sonu` |
| Düzeltmeleri CSV'ye aktar | `POST /api/duzeltmeler/disa-aktar` |
| Saklama süresi dolan görüntüleri sil | `POST /api/bakim/eski-goruntuleri-sil` |

İşlerin ürettiği bildirimler `GET /api/bildirimler` adresinden okunur.

Rapor (`GET /api/rapor`, `?hat_id=&parti_id=`) hat ve parti bazında hata oranını,
belirsiz sonuç oranını ve model sürümüne göre mühendis düzeltme oranını döner.
Redis'te `ONBELLEK_SN` saniye önbelleğe alınır; yanıtta `X-Cache: HIT|MISS`.

---

## 7. Yayın, dağıtım ve geri dönüş

- **CI** (`.github/workflows/ci.yml`): her push'ta servisleri ayağa kaldırır ve
  kabul testlerini `VISION_MODU=sahte` ile çalıştırır.
**`/saglik` yanıtındaki `surum` alanı:** `SURUM` ortam değişkeni verilmişse o
kullanılır (CD dağıtımında commit SHA ile doldurulur). Verilmemişse ya da
`yerel` ise, compose'un konteynere salt okunur bağladığı `.git` dizininden
çalışan commit'in SHA'sı okunur. Böylece temiz bir klonda hiçbir ek adım
gerekmeden gerçek commit SHA'sı görünür. `git` komutu kullanılmaz, dosyalar
doğrudan okunur.

- **CD** (`.github/workflows/cd.yml`): `main`'e merge edilince `imaj` işi `web`
  ve `vision` imajlarını commit SHA etiketiyle GHCR'ye gönderir; ardından
  dağıtım işi sunucuda `docker compose pull && up -d --no-build` çalıştırır ve
  `/saglik` yanıtındaki `surum` alanının yeni SHA'yı gösterdiğini doğrular.
  Doğrulanamazsa iş akışı **başarısız olur** (servis durumu ve loglar basılır).

İki dağıtım hedefi vardır; depo değişkeni `DAGITIM_HEDEFI` ile seçilir
(Settings → Secrets and variables → Actions → **Variables**):

| `DAGITIM_HEDEFI` | Çalışan iş | Sunucu |
| --- | --- | --- |
| tanımsız / `yerel` (varsayılan) | `dagit_yerel` | kendi makinenizdeki **self-hosted runner** |
| `uzak` | `dagit_uzak` | SSH ile erişilen uzak sunucu |

**Yerel sunucu (self-hosted runner) kurulumu** — sunucu kendi bilgisayarınızdır:

1. Depoda **Settings → Actions → Runners → New self-hosted runner**; işletim
   sisteminizi seçin ve sayfadaki `config` komutunu depo kökünün **dışında**
   bir klasörde çalıştırın (örn. `C:\actions-runner`).
2. Runner'ı servis olarak başlatın (Windows'ta `run.cmd`, ya da
   `svc.sh install && svc.sh start`). Docker Desktop açık olmalıdır.
3. Runner makinesinde `docker`, `docker compose`, `curl` ve `bash` bulunmalıdır
   (Windows'ta Git for Bash + Docker Desktop yeterlidir).
4. Başka secret gerekmez: GHCR oturumu iş akışının kendi
   `secrets.GITHUB_TOKEN`'ı ile açılır (`packages: read`).

**Dağıtıma özgü ayarlar.** `.env` her dağıtımda `.env.example`'dan yeniden
üretildiği için, dağıtılan sistemde kalıcı olması istenen ayarlar **depo
değişkeni** olarak tanımlanır (Settings → Secrets and variables → Actions →
Variables). Desteklenenler: `VISION_MODU` ve `VISION_GIRDI_BOYUTU`. Örneğin
gerçek modelle çalışan bir kurulum için `VISION_MODU=gercek`,
`VISION_GIRDI_BOYUTU=320`. Tanımlı değillerse `.env.example` değerleri geçerli
olur. Yüklenen model dosyası adlandırılmış volume'da durduğu için dağıtımlar
arasında korunur.

Dağıtım işi `COMPOSE_PROJECT_NAME=kkontrol` kullanır; yani elle
`docker compose up` ile başlattığınız yığının **aynısını** yönetir, veritabanı
ve model volume'ları korunur. `.env` her dağıtımda `.env.example`'dan üretilir,
üzerine `SURUM`, `WEB_IMAJ`, `VISION_IMAJ` yazılır.

**Uzak sunucu (SSH) için** gereken GitHub Secrets: `SUNUCU_ADRESI`,
`SUNUCU_KULLANICI`, `SUNUCU_SSH_ANAHTARI`, `SUNUCU_DIZINI`, `GHCR_TOKEN`.
Her iki hedefte de `MODEL_URL` isteğe bağlıdır.
**Secret'lar depoda ve git geçmişinde yer almaz.**

**Önceki sürüme dönüş:**

```bash
./rollback.sh <etiket>        # örn. ./rollback.sh a1b2c3d
```

Betik sırayla: hedef etiketli `web` ve `vision` imajlarının var olduğunu
doğrular (yoksa **hiçbir şeye dokunmadan** hata verir), `.env` içindeki
`SURUM`/`WEB_IMAJ`/`VISION_IMAJ` satırlarını günceller, servisleri yeniden
oluşturur ve `/saglik` yanıtındaki `surum` alanının hedef etikete eşit
olmasını bekler. Dağıtım doğrulanamazsa `.env` eski hâline döndürülür, yani
başarısız bir geri dönüş yapılandırmayı bozmaz. Yeni değerler `.env`'e
yazıldığı için sunucu yeniden başlasa da aynı sürüm ayakta kalır.

**Yedekleme ve geri yükleme:**

```bash
./yedekle.sh                        # ./yedekler/yedek-<tarih>.sql.gz (pg_dump)
./geri_yukle.sh                     # en son yedeği geri yükler
./geri_yukle.sh ./yedekler/yedek-20261214-120000.sql.gz
```

### 7.1 HTTPS

HTTPS ayrı bir compose katmanıdır: `compose.https.yaml`. Alan adı
`nginx/https.conf.template` içine **elle yazılmaz**; `.env` dosyasındaki
`ALAN_ADI` değişkeninden gelir ve nginx açılışta şablonu doldurur.

**Gerçek sunucuda (DuckDNS alan adı + Let's Encrypt):**

```bash
echo "ALAN_ADI=<alan-adi>.duckdns.org" >> .env
```

```bash
docker compose -f compose.yaml -f compose.https.yaml up -d nginx
```

```bash
docker compose -f compose.yaml -f compose.https.yaml run --rm certbot \
  certonly --webroot -w /var/www/certbot -d "<alan-adi>.duckdns.org" \
  --email <eposta> --agree-tos --no-eff-email
```

```bash
docker compose -f compose.yaml -f compose.https.yaml up -d
```

Alan adının sunucunun IP adresine yönlendirilmiş, 80 ve 443 portlarının
dışarıya açık olması gerekir; Let's Encrypt doğrulamayı `/.well-known/
acme-challenge/` yolundan yapar. `certbot` servisi 12 saatte bir yenileme
dener. CD akışının da HTTPS katmanını kullanması için sunucudaki `.env`
dosyasına şunu ekleyin:

```bash
COMPOSE_FILE=compose.yaml:compose.https.yaml
```

**Sunucusuz denemek için (kendi imzaladığımız sertifika):**

```bash
./scripts/yerel_sertifika.sh localhost
```

```bash
ALAN_ADI=localhost docker compose -f compose.yaml -f compose.https.yaml up -d
```

Tarayıcı "güvenilmiyor" uyarısı verir; sertifikayı kendimiz imzaladığımız için
normaldir. Bu kurulumda doğrulananlar: `http://localhost/...` → `301` ile
`https://`'ye yönlenir, TLS 1.3 ile bağlanılır, `Strict-Transport-Security`,
`X-Content-Type-Options` ve `X-Frame-Options` başlıkları döner, ACME doğrulama
yolu HTTP üzerinden erişilebilir kalır ve tüm test takımı HTTPS üzerinden
geçer:

```bash
TEMEL_ADRES=https://localhost TEST_TLS_DOGRULA=0 python -m pytest -q backend/tests
```

`TEST_TLS_DOGRULA=0` yalnızca kendi imzaladığımız sertifika içindir; gerçek
sunucuda verilmez ve sertifika doğrulaması açık kalır.

---

## 8. Testler

```bash
pip install pytest httpx
TEMEL_ADRES=http://localhost ONBELLEK_SN=10 python -m pytest -q backend/tests
```

- `test_kabul.py` — yönergedeki açık kabul testleri **T1**, **T2**, **T3**
  (T3 yalnızca `VISION_MODU=gercek` ve `TEST_GORUNTU_DIZINI` verildiğinde çalışır;
  dizin yapısı: `<dizin>/saglam/*.jpeg`, `<dizin>/hatali/*.jpeg`)
- `test_is_kurallari.py` — parti durdurma, kayan pencere, sonuç değişmezliği,
  yükleme denetimleri, roller
- `test_ortak.py` — sağlık, roller, hata biçimi, sayfalama, önbellek, kuyruk,
  API belgesi, giriş deneme sınırı

Dayanıklılık senaryoları elle denenir:

```bash
docker compose stop redis   # /saglik 503, uçlar 500 vermez; start redis -> düzelir
docker compose stop worker  # iş kuyrukta bekler; start worker -> tamamlanır
docker compose down && docker compose up -d   # veriler durur (volume)
sudo kill -9 $(docker inspect -f '{{.State.Pid}}' kkontrol-web-1)  # kendiliğinden döner
```

---

## 9. Uç nokta özeti

| Yöntem | Yol | Rol |
|---|---|---|
| POST | `/api/kayit`, `/api/giris` | herkes |
| GET | `/saglik` | herkes |
| GET | `/api/docs`, `/api/openapi.json` | herkes |
| GET | `/api/ben` | giriş yapan |
| GET/POST | `/api/hatlar` | okuma: herkes · ekleme: mühendis |
| GET/POST | `/api/partiler` | ekleme: operatör, mühendis |
| POST | `/api/partiler/{id}/kapat` | operatör, mühendis |
| POST | `/api/partiler/{id}/yeniden-baslat` | **yalnızca mühendis** |
| POST | `/api/partiler/{id}/goruntuler` | operatör, kamera, mühendis |
| GET | `/api/goruntuler`, `/api/goruntuler/{id}/onizleme` | giriş yapan |
| GET | `/api/sonuclar`, `/api/sonuclar/{id}`, `/api/sonuclar/{id}/gecmis` | giriş yapan |
| PUT/PATCH/DELETE | `/api/sonuclar/{id}` | **her zaman 409** |
| GET | `/api/onay-listesi` | mühendis, yönetici |
| POST | `/api/sonuclar/{id}/duzeltmeler` | **yalnızca mühendis** |
| GET/POST | `/api/model-surumleri` | yükleme: mühendis |
| GET | `/api/rapor` | giriş yapan (`X-Cache`) |
| GET | `/api/bildirimler` | giriş yapan |
| POST | `/api/partiler/{id}/vardiya-sonu`, `/api/duzeltmeler/disa-aktar` | mühendis (+operatör) |
| GET | `/api/disa-aktarimlar`, `/api/olaylar` | giriş yapan |

---

## 10. Dizin yapısı

```
.
├── compose.yaml            # beş servis + vision
├── compose.https.yaml      # HTTPS katmanı (certbot)
├── .env.example            # bütün ayarlar
├── yedekle.sh / geri_yukle.sh / rollback.sh   # (scripts/ altındakileri çağırır)
├── arayuz/                 # web arayuzu (nginx statik olarak sunar)
├── nginx/nginx.conf, nginx/https.conf.template
├── backend/                # web + worker (aynı imaj)
│   ├── app/                # FastAPI uygulaması, işler, kurallar
│   ├── migrations/         # Alembic
│   └── tests/              # kabul testleri
├── vision/                 # ONNX Runtime servisi (ayrı konteyner)
├── egitim/                 # model eğitimi ve ONNX dışa aktarımı
└── .github/workflows/      # ci.yml, cd.yml
```
<!-- sunum demo -->

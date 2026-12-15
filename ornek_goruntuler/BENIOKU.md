# Örnek görüntüler (sahte mod denemesi)

Bu klasördeki PNG dosyaları **uydurma** test verisidir; gerçek bir üretim
hattından alınmamıştır (Yönerge §7).

`VISION_MODU=sahte` iken karar dosya adından okunur:

| Dosya | Beklenen karar | Güven |
|---|---|---|
| `saglam__0.96.png` | saglam | 0,96 |
| `saglam__0.93.png` | saglam | 0,93 |
| `saglam__0.91.png` | saglam | 0,91 |
| `saglam__0.55.png` | **belirsiz** (0,55 < KARAR_ESIGI 0,80) | 0,55 |
| `hatali__0.99.png` | hatali | 0,99 |
| `hatali__0.94.png` | hatali | 0,94 |

## Önerilen gösterim sırası

1. Üç `saglam__*` dosyasını gönderin → parti açık kalır.
2. `saglam__0.55.png` gönderin → "belirsiz" olur ve **Onay listesi** sekmesinde görünür.
3. `hatali__0.99.png` ve `hatali__0.94.png` gönderin → kayan pencere hata oranı
   %10 eşiğini aştığı için parti **durduruldu** olur, zil simgesinde bildirim çıkar.
4. Durdurulmuş partiye yeni görüntü göndermeyi deneyin → 409 hatası.
5. **Hatlar ve partiler** sekmesinden partiyi yeniden başlatın (yalnızca kalite mühendisi).

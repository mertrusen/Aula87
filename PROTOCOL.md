# AULA F87 protokolü (2.4 GHz dongle)

Kaynak: OpenRGB #5166 (AULA F99, aynı dongle). F87 üzerinde 2026-12-03'te doğrulandı.

## Cihaz
- Dongle: VID `3554` PID `FA09`, üretici "Compx", ürün "2.4G Wireless Receiver"
- Komut kanalı: interface 1, usage_page `0xFF02`, usage `0x0002` (Col01)
- Diğer üretici kanalı: usage_page `0xFF04` (Col06), henüz kullanılmadı
- Gönderme yolu: düz HID output report (`hid.write(pkt)`), report ID öneki yok, `0x13` paketin ilk byte'ı
- Dongle'ın `0xFF04` kanalında 8 byte'lık feature report 6 var (HidP_GetCaps ile ölçüldü), kullanılmıyor.
- Kablolu mod ayrı bir cihaz: aşağıda "Kablolu bağlantı".

## Kablolu bağlantı (USB kablosu): F87'de doğrulanmadı
Kablo takılınca klavye başka bir cihaz olarak görünür: VID `258A` PID `010C`, "BY Tech / Gaming Keyboard" (resmi
uygulamanın KB.ini'si: `VID/PID` kablolu, `VID_Wireless/PID_Wireless` dongle). `0xFF02` kanalı yok; üretici kanalları
interface 1'de usage_page `0xFF00` (Col03/05/06). Bu PC'de kablo hiç takılmadı, aşağıdakiler kaynaktan.

Kaynak: OpenRGB MR 3062 ("Sinowealth 010C", aynı VID/PID'li AULA klavyeler). Kanal: interface 1, usage_page `0xFF00`,
usage `0x0001`, **feature report ID 6, 520 byte** (ID dahil).

| İş | Rapor | Not |
|---|---|---|
| Model sor | `06 82 01 00 01 00 06 00 …` (520 B) gönder, sonra `get_feature_report(6, 520)` | Cevap `06 82 …`, byte 8–13 dongle'daki Psd ile aynı biçim, model = byte 13 |
| Tuş tuş renk | `[1]=08 [4]=01 [6..7]=017A` (378 = 126 LED × 3), RGB `8 + 3·LED`'den | Tek rapor = tam kare, toplam yok. Akış kesilince klavye kendi efektine döner, ~150 ms'de bir tekrar gerekiyor |

Uygulamanın güvenlik kapıları (`device/wired.py`, `worker._connect_wired`):
1. Kanalın rapor biçimi Windows'tan okunur (HidP_GetCaps). Feature report 520 byte ve ID 6 değilse **hiçbir şey
   gönderilmez**.
2. Yalnızca model sorusu gönderilir. Cevaptaki model `MODELS` içinde değilse (F87 Pro `0x0B`, F87 `0x8F`, F87 Pro
   Wired `0xA9`, KB.ini'lerin Psd'leri) başka hiçbir şey gönderilmez. 3 başarısız denemeden sonra cihaz çıkarılıp
   takılana kadar bırakılır.
3. Kablolu bağlantıda klavyenin kalıcı ayarlarına (efekt, renk, parlaklık) dokunulmaz: o komutların kablolu karşılığı
   bilinmiyor. Yalnızca canlı kare gönderilir.

Kablolu bağlantı varken uygulama kabloyu seçer (paket kaybı yok, renk sınırı yok, ~30 kare/sn). Kablo çıkınca dongle'a
döner.

## Paket (20 byte)
| Byte | Anlam |
|---|---|
| 0 | `0x13` sabit |
| 1 | komut |
| 2 | toplam paket sayısı |
| 3 | paket no (0'dan) |
| 4 | mod (yüksek nibble) \| veri uzunluğu (düşük nibble) |
| 5–18 | veri |
| 19 | byte 0–18 toplamı & 0xFF |

## Doğrulanan komutlar
| Komut | Paket | Sonuç (F87) |
|---|---|---|
| `0x05` model ID sor | `13 05 01 00 00 … 00 19` | Cevap `13 05 01 00 0A 03 00 00 00 01 0B 01 …`, model ID = byte[10] = **`0x0B`** (F99 `0xA4`, F75 `0xCD`) |
| `0x88` tek renk, mod `0x20` | `13 88 01 00 23 RR GG BB 00 … CS` | Renk anında uygulanıyor, ama aktif efekt ~1 sn içinde geri eziyor. **10 Hz'de sürekli gönderince sabit kalıyor** (15 sn test edildi). |

## Kendiliğinden gelen paket
`0x05` sorgusundan sonra: `13 0A 01 00 04 05 64 01 00 … 8C`. `0x64` = 100, pil yüzdesi olabilir (doğrulanmadı).

## Bilinen ama denenmemiş (F99'dan)
- ~~`0x88` mod `0x10`, tuş tuş renk~~: doğrulandı, aşağıda
- `0x07`: resmi uygulamanın ilk gönderdiği komut, anlamı bilinmiyor

## Resmi uygulamanın dosyaları
`C:\Program Files (x86)\AULA\F87 PRO\` (OemDrv.exe, Ver 0x201). Klavye tanımı `Dev\kb\F87PRO\KB.ini`:
- `MatrixLen=128`, `CRC=1`, `Fw=24`
- `[KEY]` satırları: `Kn=x1,y1,x2,y2, 0x02,<VK kodu>,0x00,<LED index>`. LED index = sütun*6 + satır (Esc=0, `=1, Tab=2, Caps=3, LShift=4, LCtrl=5, F1=12, 1=7 …). Tuş tuş renk için harita bu.
- `LedOpt1..20`: "hw effect speed light direct random color" sütunları, 20 donanım efekti
- `Light=0..4`, `Speed=0..4`: 5 kademe parlaklık / hız
- `ET\*.txt` (audiobar, flower, happy, stream_h): **yazılım efektleri**. Bunları resmi uygulama hesaplayıp klavyeye sürekli kare gönderiyor, yani sürekli gönderme resmi uygulamanın da yöntemi.
- `Dev\kb\*\Update.exe`: firmware güncelleyici. **Çalıştırma.**

## Resmi uygulamanın trafiği (USBPcap kaydı, 2026-12-03)
Kayıt dosyaları tuş vuruşlarını da içerdiği için 2026-12-04'te silindi; bulgular aşağıda.

Windows'ta hidapi `write()` → ep0 üzerinden SET_REPORT (control transfer). Cevaplar interrupt IN `0x82`.
Klavye her paketi aynen geri yansıtarak onaylıyor (echo). Resmi uygulama bir sonraki paketi echo gelince gönderiyor (~25 ms/paket).

Açılış: `0x07` (cevap `13 07 01 00 01 01 …`), sonra `0x05` model ID.

Her değişiklikte (efekt, renk, parlaklık, kaydet düğmesi) aynı sıra:
1. `0x44` ayar bloğunu oku: `13 44 01 00 00…00 58` → 10 paket cevap (toplam `0x0A`)
2. `0x04` ayar bloğunu yaz: 10 paket, 128 byte (9×14 + 2)
3. `0x09` renk bloğunu yaz: 37 paket (`0x25`), 512 byte (36×14 + 8)

Çok paketli yazmada byte[4] = o paketteki veri uzunluğu (`0x0E` dolu, son paket kalan). Bloklar `5A A5` ile bitiyor.

### Ayar bloğu (128 byte)
| Offset | Anlam |
|---|---|
| 10 | aktif efekt (1=Fixed_on, 2=Respire, 3=Rainbow …, sıra resmi uygulamanın listesi) |
| 56 + 2·e | efekt e'nin parlaklığı (0–4) |
| 57 + 2·e | yüksek nibble = hız (0–4), düşük nibble = renk modu (0 = seçilen renk, 7 = renkli/gökkuşağı) |
| 126–127 | `5A A5` |
Diğer byte'lar çözülmedi; okuyup aynen geri yazıyoruz.

### Renk bloğu (512 byte)
| Offset | Anlam |
|---|---|
| 21–23 | Fixed_on rengi R G B (beyaz → kırmızı → mavi adımlarıyla doğrulandı) |
Geri kalanı efekt paletleri gibi duruyor, çözülmedi. Okuma komutu bilinmiyor; şablon `data/colors_last.bin` (son yazılan blok).

### Doğrulandı
`python f87.py fixed FF0000 4` → efekt 1, parlaklık 4, renk kırmızı; tüm paketler onaylandı, geri okuma tuttu.

Bu bloklar kalıcı ayar. Saniyede birçok kez yazma; animasyon için `0x88` kullan.

## Akış ölçümleri (M1, 2026-12-03)
- ~~24 kare/sn, 11 paket, ~265 paket/sn~~: bu hız klavyenin kaldırabileceğinin üstündeydi, paketlerin bir kısmı kayboluyordu (bkz. aşağıda "Paket kaybı").
- Kare üretimi ≤ 1.2 ms (dalga, OKLab k-means dahil), `tools/engine_bench.py`.
- Akış sürerken ayar bloğu okuma + yazma (0x44 + 0x04, echo bekleyerek) sorunsuz: 0.22 sn. Bu sırada kareler bekletiliyor, iş bitince akış devam ediyor.

## Bilinmeyen
- Renk bloğunun geri kalanı (diğer efektlerin renkleri), ayar bloğunun diğer alanları
- Renk bloğunu okuma komutu
- Tuş atama, makro komutları. Resmi uygulama atamaları klavyenin hafızasına yazıyor: uygulama kapalıyken de kalıyor (kullanıcının numpad ataması böyle). Komutlar kaydedilmedi; Aula87 hiçbir atama komutu göndermiyor, yani resmi uygulamayla yapılan atamalar olduğu gibi kalıyor. Çözmek için: `tools/capture.ps1` açıkken resmi uygulamada tek bir tuşa atama yap, kaydet, kaldır; `tools/decode.py` ile zaman çizelgesi, `tools/blocks.py` ile blok farkı. Kayıt yazılan tuşları da içerdiği için analizden sonra silinmeli.
- Yan barların (sol/sağ) ve yön tuşlarının üstündeki barın LED'leri: `0x88` mod `0x10` ile tuşların LED numaraları gönderildiğinde bunlar efekt renginde kalıyor. Adaylar haritada tuşu olmayan numaralar: 6, 23, 29, 41, 47, 70, 71, 75–77, 87, 88, 93, 99, 100, 102–125 (KB.ini 0..101 arasını 87 tuşa veriyor; kablolu protokolde 126 LED yuvası var). Ayrı bir kanal da olabilir. `tools/side_led_probe.py` bu numaraları bilinen kare komutuyla tek tek beyaz yakıyor (yeni komut yok); klavyeye bakarak çalıştırılmalı, yanan barın numarası buraya yazılmalı.

## Tuş tuş renk (`0x88` mod `0x10`), doğrulandı
`python f87.py keys FFFFFF:0 0000FF:14,9,15,21 --hold 30` → ESC beyaz, WASD mavi.
- Paket: `13 88 <toplam> <no> <0x10|uzunluk> [R G B adet led1 led2 …]… CS`. Gruplar art arda dizilir, 14 byte'tan uzunsa sonraki pakete taşar.
- LED numarası = KB.ini `[KEY]` satırının son alanı.
- **Pakette olmayan tuşlar sönüyor.** Yani bu komut tüm klavyenin anlık karesi; her karede bütün tuşlar gönderilmeli.
- Efekt üstüne yazıldığı için kalıcı değil, sürekli gönderilmeli (~10 Hz yetiyor).
- Yan barlar ve yön tuşlarının üstündeki bar efekt renginde kaldı (bkz. Bilinmeyen).

### Kare biçimi
- Klavye paketlerin 14 byte'lık veri alanlarını uç uca ekleyip tek akış gibi okuyor, uzunluk alanına bakmıyor. Ara paketin sonunda boşluk bırakmak (grubu bölmemek için) akışı kaydırıyor: rastgele tuş demetleri yanlış renge gidiyor. Bu yüzden ara paketler hep dolu olmalı.
- Resmi uygulamanın biçimi (Music modu kaydı): akış düzce paketlere kesiliyor, bütün paketler dolu (`0x1E`), sadece sonuncusu kısa ve sonu sıfır (sıfırlar "adet 0" grup olarak okunup zararsız). Yanan tuş yoksa tek paket `0x88` mod `0x20` siyah. `protocol.frame_packets` varsayılanı bu, ama motor artık kayba dayanıklı biçimi kullanıyor (aşağıda).
- `0x88` paketlerine klavye hiçbir şey döndürmüyor (echo yok); kaybolup kaybolmadığı ancak araya sorgu koyarak ölçülebiliyor.

### Paket kaybı: titremenin asıl sebebi (2026-12-03)
- **Klavye gelen paketleri tek tek alıyor. Bir sonraki paket, önceki alınmadan gelirse öncekinin üstüne yazılıyor, önceki kayboluyor.** Art arda gelenlerin sonuncusu hep sağ kalıyor; sessizlikte tek başına gelen paket hiç kaybolmuyor (120/120).
- Ölçüm yöntemi: akışın içine model sorgusu (0x05) konup cevaplar sayılıyor. **Her 0x05'e klavye iki rapor döndürüyor: 0x05 cevabı ve hemen ardından 0x0A durum paketi.** İkisi de gelmezse sorgu klavyeye ulaşmamış (aşağı yönde kayıp, kare paketleri de aynı yolda kaybolur); sadece biri gelmezse cevap yukarı yönde kaybolmuş (kare paketleri için önemsiz). `tools/loss_split.py`.
- **Kayıp sabit değil, kablosuz hattın durumuna göre değişiyor.** Aynı gün iki ölçüm:
  - sabah (`tools/loss_probe2.py`, sadece 0x05 sayıldı): 3 ms %62, 4 ms %30, 5 ms %20, 5.5 ms %5.6, 6–10 ms %0 (750 sorgu)
  - akşam (`tools/loss_split.py`, aşağı yönde): 7 ms %7.5–8.3, 10 ms %1.7. Sessizlikte iki sorgu art arda: 2 ms %46, 4 ms %15, 5 ms %6, 6 ms %4, 7 ms %1.3, 9 ms %2.5 kayıp.
  Yani bazen klavye paketi 6 ms içinde alıyor, bazen 10 ms'den uzun beklettiği oluyor (muhtemelen radyo tekrarları; dongle'ın USB 3 portuna/kablosuna yakınlığı 2.4 GHz'i bozabilir).
- Düz akışta tek kayıp felaket: grup paket sınırını geçtiği için kaybolan paketin yerine gelen veri (önceki karenin artığı ya da sonraki paket) akışı kaydırıyor ve karenin geri kalanı uydurma renklerle okunuyor. Kullanıcının gördüğü "arada bütün klavye flaş patlıyor" bu. Sabit karelerde kayıp görünmüyordu (aynı veri tekrar geldiği için); "her kare sabit sayıda dolu paket" denemesi de sadece bu yüzden düzelmiş gibi göründü.
- Resmi uygulama paketleri 12 ms arayla gönderiyor (Music modu ~9 kare/sn, kare başına 1–11 paket).

### Çözüm (motor + worker)
- **Kayba dayanıklı kare** (`protocol.aligned_packets`): her paket tam 14 byte ve sadece bütün gruplardan oluşuyor (tek grup ≤ 10 tuş ya da toplam ≤ 6 tuşlu iki grup), grup paket sınırını hiç geçmiyor; boşluk aynı tuşların aynı renkle tekrarıyla doluyor. Bir paket kaybolursa okuma kaymıyor, sadece o paketin tuşları o karede eski kalıyor ya da bir kare sönük kalıyor. Bedeli: tam klavye en az 9 paket (düz akışta 7). Akışın ilk karesi 11 pakete tamamlanıyor ki klavyenin tamponundaki bütün yuvalar hizalı veriyle dolsun. `tests/test_protocol.py::test_lost_packet_never_misparses_aligned_frame` iki olası klavye davranışını da (yuvada eski veri kalır / sonrakiler kayar) benzetiyor.
- Bütün klavye 8 kare üst üste tek renkse tek paketlik `0x88` mod `0x20` (nefes 30 kare/sn, kayıptan etkilenmez).
- Paket bütçesi sabit 11 (tam klavye dalgada 5–6 renk). Kare süresi = paket sayısı × gerçek paket süresi (sorgu hariç); kare aralığı son 3 sn'nin en uzun karesine göre sabit, en fazla 30 kare/sn. Az tuşlu kareler daha hızlı. Sahne değişince aralık yeni sahneden baştan hesaplanıyor (`worker.reset_pacing`).
  - Neden 3 sn: tam klavye sahneleri 10 ve 11 paketlik kareler arasında gidip geliyor. 1 sn'lik pencerede ara ara 11 paketlik kare gelmeyince aralık %9 kısalıp geri uzuyordu: ateş, okyanus, kutup ışığında dakikada 7–17 kez kısa hızlanıp yeniden yavaşlama. Kullanıcı bunu "arada yavaşlıyor" diye gördü. 3 sn'de 0–0.7/dk, ortalama hız %0.4 düşük (2026-12-04, motorun gerçek paket sayılarıyla benzetim).
- **Kendini ayarlayan paket aralığı** (`worker.LinkMonitor`): her 3 karede bir, karenin arkasına bir 0x05 ekleniyor; 0x05 ya da 0x0A gelirse ulaştı sayılıyor. Son 20 sorguda 3+ kayıp → aralık +1 ms; son 40'ta 2+ → +0.5 ms; art arda 120 sorunsuz → −0.5 ms. Aralık 7.5–14 ms, en hızlıdan başlıyor.
  - Sorgu, aralığa sığan (paketi aralığın gerektirdiğinden az) karenin boş yuvasına giriyor, kare süresine eklenmiyor. Kareler hep doluysa 6 karede bir zorla ekleniyor (o kare bir paket uzun). Eskiden sorgu her karenin süresine sayılıyordu, akış ~%9 yavaştı.
  - 2026-12-03 ölçümleri (eski zamanlama): kötü koşulda aralık 40 sn'de 8 → 9.5 ms'ye çıkıp kaybı kesti (dalga ~9.6 kare/sn). İyi koşulda 284 sorgu 0 kayıp, aralık 7 ms'ye indi, dalga/yıldız/gradyan ~10–11 kare/sn ve 6–8 renk. Nefes (tek renk komutu) 29 kare/sn.
- Bütün yazmalar en az `spacing` arayla, worker kareyi hat boşaldığı an motordan istiyor (pull).
- Aralık iki yerden ölçülüyor (`transport.Device.write`):
  - önceki yazmanın başından: `spacing`
  - bitişinden: `spacing − gecikmesiz yazma süresi` (son yazmaların en kısası)
- Normalde ikisi aynı ana düşer. Yazma gecikirse (thread zaman damgasından sonra GIL'i ya da işlemciyi kaybetti, paket dongle'a geç vardı), sadece başlangıçtan ölçmek sonraki paketi ona fazla yaklaştırıyor ve klavye öncekini kaybediyor.
- Görüldüğü yer: başsız demoda kayıp %0 iken, uygulama penceresi açılırken hat bekçisi aralığı 14 ms'ye çıkardı. Düzeltmeden sonra pencere açıkken aralık 7–7.5 ms, son 120 sorguda kayıp %0 (2026-12-04).
- Tam zamanında uyanan beklemeyle yazmaların ~%37'si bitişe göre bekliyor: USB çerçevesi beklemesi yazma süresini 0–1 ms oynatıyor. Bu normal; paketin dongle'a varışları arası böylece hep ≥ aralık.
- Windows zamanlayıcısı: `Event.wait` ~15.6 ms adımlarla uyanıyor (kare aralığını 31/47 ms diye oynatıyordu). `time.sleep` (Python 3.11+) yüksek çözünürlüklü ama her beklemede ~0.5–1 ms geç kalıyor: "7 ms" aralık gerçekte ~7.9 ms'ydi, paket başına ~%10 boşa süre. `transport.sleep_until` ölçtüğü geç kalma payı kadar erken kalkıp kalanı döngüyle bekliyor (döngü genelde < 0.3 ms). Kare aralığı ölçülen gerçek paket süresinden hesaplanıyor.
- **Tam zamanında uyanınca 7 ms yetmedi, taban 7.5 ms** (2026-12-04): 7 ms'de %3–5 kayıp, 7.5 ms'de (USB çerçevesi beklemesiyle gerçekte 8.0 ms) %0–1. Aynı saatte iç içe A/B (`loss_split`, 100 sorgu × 2 konum × 2 tur): yeni uyku 7.5 ms %1/%0, %1/%0; eski uyku 7 ms %5/%1, %19/%12. Eski kodla daha kısa aralıklar: 5 ms %3.3–6.0, 6 ms %1.3–2.0, 6.5 ms %0–2.7.
- Sonuç (2026-12-04, gerçek klavye):
  - Ateş, uygulama penceresi açık: 117 sn'de 11.3 kare/sn. Aralık baştan sona 7.5 ms (ölçülen paket süresi 8.0 ms). Sorgu 377, kayıp 1. Takılma yok (yerel medyandan %10+ uzun aralık 0). Sorgulu kareler sorgusuzlar kadar (89.0 ms).
  - Yıldızlar, başsız: 11.2 kare/sn, sorgu 110, kayıp 1.
  - Önce: tam klavye ~9.4 kare/sn.
  - Araçlar: `tools/gui_pacing.py` (pencereli uygulama), `tools/pacing_probe.py` (başsız worker).

### Klavye uykusu
- Klavye bir süre tuşa basılmayınca uyuyor. Dongle bu sırada paketleri yine kabul ediyor (yazma hatası yok) ama hiçbir şeye cevap gelmiyor, `0x05` de cevapsız. Herhangi bir tuşa basınca uyanıyor.
- Hat bekçisi art arda iki sorguyu kaybedince akışı ~20 ms durdurup temiz bir sorgu atıyor. O da cevapsızsa klavye uykuda: kayıp sayılmıyor, aralığa dokunulmuyor, uyanana kadar saniyede bir soruluyor. Akış sürüyor, klavye uyanınca kaldığı yerden görünüyor.

## Yasak
Firmware, flash, fabrika ayarı komutları. Bilinmeyen komut byte'larını körlemesine deneme.

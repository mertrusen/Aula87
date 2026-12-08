# AULA F87 protokolü (2.4 GHz dongle)

Kaynak: OpenRGB #5166 (AULA F99, aynı dongle). F87 üzerinde 2026-12-03'te doğrulandı.

## Cihaz
- Dongle: VID `3554` PID `FA09`, üretici "Compx", ürün "2.4G Wireless Receiver"
- Komut kanalı: interface 1, usage_page `0xFF02`, usage `0x0002` (Col01)
- Diğer üretici kanalı: usage_page `0xFF04` (Col06), henüz kullanılmadı
- Gönderme yolu: düz HID output report (`hid.write(pkt)`), report ID öneki yok, `0x13` paketin ilk byte'ı
- Dongle'ın `0xFF04` kanalında 8 byte'lık feature report 6 var (HidP_GetCaps ile ölçüldü), kullanılmıyor.
- Kablolu mod ayrı bir cihaz: aşağıda "Kablolu bağlantı".

## Kablolu bağlantı (USB kablosu): F87 Pro'da doğrulandı (2026-12-08)
Kablo takılınca klavye başka bir cihaz olarak görünür: VID `258A` PID `010C`, "BY Tech / Gaming Keyboard" (resmi
uygulamanın KB.ini'si: `VID/PID` kablolu, `VID_Wireless/PID_Wireless` dongle). `0xFF02` kanalı yok; üretici kanalları
interface 1'de usage_page `0xFF00` (Col03/05/06). Üçünden yalnızca biri 520 byte'lık feature report 6 taşıyor, diğer
ikisinin rapor biçimi uymaz (beklenen, log'da yalnızca hata ayıklama satırı).

Kaynak: OpenRGB MR 3062 ("Sinowealth 010C", aynı VID/PID'li AULA klavyeler). Kanal: interface 1, usage_page `0xFF00`,
usage `0x0001`, **feature report ID 6, 520 byte** (ID dahil).

| İş | Rapor | Not |
|---|---|---|
| Model sor | `06 82 01 00 01 00 06 00 …` (520 B) gönder, sonra `get_feature_report(6, 520)` | Cevap `06 82 …`, byte 8–13 dongle'daki Psd ile aynı biçim, model = byte 13 |
| Tuş tuş renk | `[1]=08 [4]=01 [6..7]=017A` (378 = 126 LED × 3), RGB `8 + 3·LED`'den | Tek rapor = tam kare, toplam yok. Akış kesilince klavye kendi efektine **dönmüyor**, tuşlar sönük kalıyor (aşağıda) |
| Tuş haritası yaz | `06 03 00 00 01 00 00 02` + 512 B | Alıcının `0x01` bloğu, byte byte aynı (Default katman) |
| Makro yaz | `06 05 00 00 01 00 LL LL` + blok | Alıcının `0x03` bloğu; LL LL bloğun gerçek boyu (küçük uçlu), gerisi sıfır |
| Ayar bloğunu oku | `06 84 00 00 01 00 80 00` gönder, sonra `get_feature_report(6, 520)` | Cevap 136 B: aynı 8 byte + 128 B ayar bloğu (alıcının `0x44`'ü) |
| Ayar bloğunu yaz | `06 04 00 00 01 00 80 00` + 128 B | Alıcının `0x04` bloğu |
| Renk bloğunu yaz | `06 0A 00 00 01 00 00 02` + 512 B | Alıcının `0x09` bloğu |

Uygulamanın güvenlik kapıları (`device/wired.py`, `worker._connect_wired`):
1. Kanalın rapor biçimi Windows'tan okunur (HidP_GetCaps). Feature report 520 byte ve ID 6 değilse **hiçbir şey
   gönderilmez**.
2. Yalnızca model sorusu gönderilir. Cevaptaki model `MODELS` içinde değilse (F87 Pro `0x0B`, F87 `0x8F`, F87 Pro
   Wired `0xA9`, KB.ini'lerin Psd'leri) başka hiçbir şey gönderilmez. 3 başarısız denemeden sonra cihaz çıkarılıp
   takılana kadar bırakılır.
3. Kalıcı bloklardan yalnızca resmi uygulamanın kablolu kaydında görülenler gönderilir (yukarıdaki tablo). Kendi
   deseni (`0x02`) ve FN1/FN2 katmanlarının kablolu karşılığı görülmedi: kabloda gönderilmez (`wired.Unsupported`).

Kablolu bağlantı varken uygulama kabloyu seçer (paket kaybı yok, renk sınırı yok). Kablo çıkınca dongle'a döner.

F87 Pro'da ölçülenler (2026-12-08):
- Model cevabı byte 8–13 `03 00 00 00 01 0b`: dongle'daki Psd ile aynı, model `0x0B`.
- Tuş tuş kare doğru: 87 tuşun hepsi dongle'daki LED numaralarıyla yanıyor (`tools\wired_led_probe.py`).
- Bir `send_feature_report` (520 B) ~67 ms sürüyor: kontrol ucu, ms'de 8 byte. Yani kablo ~14.5 kare/sn'de doyuyor
  (dongle'ın Dengeli kademesinden biraz hızlı, ama renk sınırı yok).

### Kalıcı bloklar kabloda (resmi uygulamanın kablolu USB kaydı, 2026-12-08)
Kayıt (USBPcap1, cihaz 4) analizden sonra silindi. Resmi uygulamada Caps Lock → Esc, Scroll Lock'a makro, efekt
parlaklığı ve rengi değiştirildi, sonra atamalar geri alındı.
- Bütün bloklar alıcıdakiyle **byte byte aynı**, yalnız zarf farklı: blok tek bir 520 byte'lık feature report'a sığıyor,
  `[1]` kablolu komut, `[4]` `01`, `[6..7]` veri uzunluğu (küçük uçlu), veri `[8]`'den, gerisi sıfır. Paket bölme,
  toplam, echo yok. Resmi uygulama her raporu gönderip ~60 ms sonra sonrakini gönderiyor, onay beklemiyor.
- Komutlar alıcınınkinden farklı numaralı (tablo yukarıda): `0x01` → `0x03`, `0x03` → `0x05`, `0x04` → `0x04`,
  `0x09` → `0x0A`, `0x44` → `0x84`.
- Sıra alıcıdakiyle aynı: önce tuş haritası, ~0.1 sn sonra makro bloğu (makro olmasa da resmi uygulamanın kayıtlı
  makroları gidiyor); efekt değişince `0x84` oku, `0x04` yaz, `0x0A` renk bloğu.
- Kayıttaki son tablo (atamalar geri alınınca) `KeyTable.default()` ile byte byte aynı; makro bloğu (`04 00 0B 00 02 41
  00 …`, tek makro "A") `hwmacro` biçiminde. Ayar bloğunda değişen tek byte `[72]` = efekt 8'in parlaklığı (56 + 2·8).
- `0x0A` yazmasından sonra kesme girişinde `06 0A 07 00 10 …`, model sorusundan sonra `06 0A 05 51 10 …` geliyor
  (alıcının `0x0A` durum paketine benziyor; `0x51` = 81, pil olabilir, doğrulanmadı).
- **Aula87'de:** `WiredDevice.read_settings` / `write_block` alıcının komutlarını bu zarfa çeviriyor
  (`wired.block_report`), yazıcılar (`hwkeymap`, `hardware`) bağlantıyı bilmiyor. Klavyede denendi
  (`tools/hw_keymap_probe.py --wired --macro 120 ScrollLock CapsLock=Escape`): Caps Lock'a her basış Esc olarak
  geldi (hiç Caps Lock gelmedi), Scroll Lock'taki makroyu klavye kendisi oynattı (1000 ms bekleme 1001 ms ölçüldü);
  sonra fabrika tablosu geri yazıldı. Ayar bloğu kablodan okundu, aynen geri yazıldı (67 ms), geri okununca birebir.

### Akış durunca kendi efektine dönüş (2026-12-08)
- Kabloda tuş tuş akış kesilince (yazılım ışığı kapandı, "Klavyede göster", uygulama kapandı) klavye kendi
  efektine dönmedi: Yıldızlar seçiliyken tuşlar sönük kaldı (kullanıcı gördü). OpenRGB'nin "kendisi döner" notu
  bu klavyede tutmuyor. Alıcıda böyle değil, orada akış kesilince klavye kendisi döner.
- Çözüm: ayar bloğu okunup **aynen** yeniden yazılıyor (`0x84` + `0x04`, bilinen komutlar), klavye seçili efekti
  yeniden başlatıyor. Klavyede doğrulandı: Sabit seçip "Klavyede göster"e basınca klavye tek renk yandı.
  Aula87'de `HardwareEffects.resume`: yalnız kabloda, akış gerçekten durunca (`App._apply`) ve kapanışta.

### Yan barlar ve ok tuşlarının üstündeki şerit
- Kullanılmayan LED yuvaları (0–125 arasında 87 tuş dışındakiler) kabloda tek tek yakıldı: sol ve sağ yan bar
  sönük kaldı, hiçbir yuva onları yakmıyor.
- Ok tuşlarının üstündeki şerit canlı kare akarken de kendi RGB kaydırma efektini oynuyor: kareden etkilenmiyor.
- Resmi uygulamada da yan ışık ayarı yok (KB.ini MatrixLen=128, şablonlarda yan bar alanı yok). Barlar klavyenin
  kendi denetiminde; bilinmeyen komut denenmedi.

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

## Tuş haritası, makro, kalıcı tuş tuş renk (USBPcap kaydı, 2026-12-04)
Resmi uygulamayla alınan ikinci kayıt. Analizden sonra silindi, bulgular aşağıda. Dongle bu kez USBPcap4'teydi
(adres 7): port değişince hub numarası da değişiyor. `capture.ps1` bütün hub'ları kaydettiği için sorun değil, analizde
hangi hub'da `13 …` paketleri varsa o kullanılır.

- Resmi uygulama açılışta yalnızca `0x07` ve `0x05` gönderiyor. Tuş haritasını, makroları ve tuş tuş renkleri
  klavyeden **okumuyor**: kendi kaydını tutup her kaydette bütün tabloyu yeniden yazıyor. Okuma komutu görülmedi; yazan
  taraf tabloyu kendisi tutmalı.
- Üçü de bilinen çok paketli yazma biçiminde: byte[4] o paketteki veri uzunluğu, her paket echo ile onaylanıyor, resmi
  uygulama ~24 ms/paket.

### `0x01` tuş haritası yazma (Default, FN1, FN2)
- 37 paket (`0x25`), 512 byte = 128 yuva × 4 byte. Son iki byte (`[510..511]`) `5A A5`.
- **Katman byte[4]'ün üst yarısında** (veri uzunluğu alt yarıda): `0` Default, `1` FN1, `2` FN2. Resmi uygulamanın FN1
  yazması `13 01 25 00 1E …` ile başlıyor, son paketi `13 01 25 24 18 … 5A A5 …`. Başka komut yok, aynı `0x01`.
- Yuva numarası = LED numarası (KB.ini `[KEY]` son alanı, sütun×6 + satır). Tuşu olmayan yuvalar `00 00 00 00`.
- Yuva: `[tür] [b1] [b2] [b3]`, hepsi resmi uygulamanın kaydıyla doğrulandı (2026-12-04, üçüncü kayıt):
  - tür `00`: tuş ya da kısayol, `00 MM 00 KK`. MM değiştirici bit maskesi (01 LCtrl, 02 LShift, 04 LAlt, 08 LWin,
    10 RCtrl, 20 RShift, 40 RAlt, 80 RWin), KK HID usage. Değiştirici tuşun kendisi yalnız biti taşıyor (LShift
    `00 02 00 00`). Kısayol aynı yuvada: Delete → Ctrl+Shift+Z `00 03 00 1D`. **Tuşu kapatmak** `00 00 00 00`.
  - tür `02`: tüketici (medya) tuşu, `02 00 HH LL` (büyük uçlu usage): E9 ses+, EA ses−, E2 sessiz, B5 sonraki,
    B6 önceki, B7 durdur, CD oynat/duraklat, 0192 hesap makinesi, 6F/70 ekran parlaklığı.
  - tür `03`: makro, `03 KİP SAYI SIRA`. KİP `01` SAYI kez, `02` başka bir tuşa basılana kadar, `04` basılı tuttukça
    (SAYI 1). SIRA, `0x03` bloğundaki makronun sırası (0'dan).
  - tür `0D`: Fn (yuva 59, `0D 00 00 00`). Bu yuvaya dokunulmamalı.
  - tür `07`, `08`: FN1 katmanındaki klavye işlevleri (ışık, Win kilidi, …). Fabrika FN1 tablosu KB.ini `[FN1]`'den,
    kayıttakiyle birebir: `data/keymap_fn1_factory.bin`. FN2 fabrikada boş (bütün yuvalar `00`, sonda `5A A5`).
- Win+L (kilitle) `00 08 00 0F`.
- Kayıtta görülen değişiklikler: CapsLock (yuva 3) → `00 00 00 29` (Esc); 3 (yuva 19) → `0D` (J) ve geri; T (yuva 32)
  → makro; Home → `02 00 00 E9` → `02 00 01 92`; End → `00 00 00 00`; Insert → `03 02 01 01`; PrtSc → `03 04 01 00`.
- Kullanıcının resmi uygulamayla önceden yaptığı atamalar da tabloda: Insert → KP4, ScrollLock → KP8, Home → KP5,
  PageUp → KP6, PageDown → NumLock. Geri kalan bütün yuvalarda tuşun kendi HID kodu var, yani varsayılan tablo klavye
  haritasından üretilebilir.
- **Aula87'de (2026-12-04):** `device/keytable.py` fabrika tablosunu klavye haritasından üretiyor; kayıttaki resmi
  tabloyla byte byte, ilk paketiyle birebir aynı (`tests/test_keytable.py`, `data/keymap_official.bin`). Klavyede
  denendi (`tools/hw_keymap_probe.py`): fabrika tablosu ve CapsLock → Esc, 37 paketin hepsi onaylandı (0.35 sn); 90 sn
  dinlemede klavyeden hiç CapsLock gelmedi, basışlar Esc olarak geldi; sonra fabrika tablosu geri yazıldı.
  `device/hwkeymap.py` Tuş Atama'daki "Klavyeye yaz" ile her zaman katmanının yazılabilen atamalarını yazar.

### `0x03` makro yazma (çözüldü, 2026-12-04 üçüncü kayıt)
- Resmi uygulama her kaydette önce `0x01` tablosunu, ~1 sn sonra `0x03` makro bloğunu yazıyor (makro yoksa `0x03`
  yok). Bütün makrolar tek blokta, `5A A5` yok, katman yarısı 0.
- Baş: makro başına `[başlangıç][uzunluk]`, ikisi de küçük uçlu 16 bit, başlangıç bloğun başından.
- Gövde: `[ad uzunluğu, byte] [ad UTF-16LE] [olay × 4]`. İlk kayıttaki `02 74 00` = 2 byte'lık ad "t".
- Olay `[bayrak] [gecikme yüksek] [gecikme düşük] [HID kodu]`, gecikme ms (büyük uçlu). Bayrak `00` basma, `80` bırakma,
  `10` değiştirici basma, `90` değiştirici bırakma (değiştiricinin kodu E0–E7).
- Örnek, "AB" (A, B; B'den sonra 300 ms) tek başına: `04 00 15 00 | 04 41 00 42 00 | 00 00 32 04 | 80 00 32 04 |
  00 01 2C 05 | 80 00 32 05`. İki makro ("KC" = Ctrl+C ve "AB"): `08 00 15 00 1D 00 15 00 …`. Tablodaki SIRA bu
  sıraya bakar; resmi uygulama makroları sıralarken tabloyu da yeniden yazıyor.
- Resmi uygulama kayıtta her olaya 50 ms koyuyor. **Gecikme olaydan sonra bekleniyor** (klavyede ölçüldü,
  2026-12-04, `tools/hw_keymap_probe.py --macro`): Sol Shift, Sağ Shift, 1000 ms, Sol Shift; 2 tur makrosunda Sağ Shift
  bırakma ile sonraki Sol Shift basma arası 998 ms, diğer olaylar arası 7–14 ms, ikinci tur hemen arkasından. Klavye
  makroyu Aula87 kapalıyken kendisi oynattı. Aula87'nin çevirisi (`hwmacro.convert`) buna göre.
- Bloğun sınırı bilinmiyor (resmi uygulamada `MacroBufferSize` diye bir cihaz seçeneği var, değeri görülmedi). Aula87
  bloğu 512 byte'ta kesiyor, sığmayan makro yazılımda kalıyor.
- **Aula87'de:** `device/hwmacro.py` makroyu bu biçime çevirir (resmi bloklarla byte byte aynı,
  `tests/test_hwmacro.py`). Klavyeye yazılamayanlar yazılımda kalır: aç/kapat kipi, metin adımı, makro içinde medya
  tuşu, ilk tuştan önce bekleme, 65 sn'den uzun bekleme, 255'ten çok tekrar. Ad 8 harfe kısalır.

### `0x02` tuş tuş renk yazma (Self-define)
- Sıra: `0x44` ayar bloğunu oku, `0x04` ayar bloğunu yaz, `0x02` renkler. Bu kez `0x09` renk bloğu yazılmadı.
- 28 paket (`0x1C`), 384 byte = 128 LED × RGB, LED numarası sırasıyla. `5A A5` yok. Rengi olmayan LED `00 00 00`.
- Ayar bloğunda değişen: `[10]` 02 → `0x15` (Self-define'ın kodu 21), `[9]` 00 → 01.
- **`[9]` Kendi deseni bayrağı (klavyede görüldü, 2026-12-04):** 1 kaldıkça klavye `[10]`'daki efekt ne olursa olsun
  kendi desenini oynatıyor (efekt 8 + `[9]` = 1 → kendi deseni). Aula87 kaydettikten sonra bayrağı indirmiyordu,
  bütün donanım efektleri kendi deseni olarak görünüyordu. Artık her `0x04` yazmasında `[9]` = 1 yalnız `[10]` = 21
  iken, yoksa 0 (`hardware.flag_stuck`, bağlanınca takılı bulunursa kendiliğinden düzeltilir).
- **Aula87'de (2026-12-04):** Aydınlatma > Klavye > Kendi deseni > "Sahneyi klavyeye kaydet" aynı sırayı gönderir
  (`HardwareEffects.save_keys`: `0x44` oku, `[10]` = 21 ve `[9]` = 1 ile `0x04`, sonra `0x02`). Renkler sahnenin o
  anki karesi, tam parlaklıkta (parlaklığı klavyenin Self-define ayarı belirler). Klavyede denenmedi.
- **Efekt kodu LedOpt sırası değil, LedOpt satırının ilk sütunu** ("hw"): 1–18 sırayla aynı, `LedOpt19=21,…`
  (Self-define), `LedOpt20=0,…` (OFF). Aula87 eskiden Self-define için 19, OFF için 20 yazıyordu; düzeltildi
  (`hw_effects.code`, ayar bloğunda hem `[10]` hem parlaklık/hız çifti bu kodla).

### Durum paketi `0x0A`
Açılışta `13 0A 01 00 04 02 00 …` / `04 02 01`, `0x05`'ten sonra `04 05 64 01` (pil?), `0x02` yazmasından sonra
`04 07 00`. byte[5] tür gibi; çözülmedi.

## Bilinmeyen
- Renk bloğunun geri kalanı (diğer efektlerin renkleri), ayar bloğunun diğer alanları
- Renk bloğunu, tuş haritasını, makroları okuma komutu (resmi uygulama da okumuyor)
- Makro bloğunun en büyük boyu (`MacroBufferSize`).
  Aula87 yalnızca "Klavyeye yaz" açıkken `0x01` (Default katmanı, bütün tablo) ve gerekirse `0x03` gönderir; FN1/FN2'ye
  yalnızca `tools/hw_keymap_probe.py --factory` yazar (fabrika hali). Yöntem: `tools/capture.ps1` açıkken resmi
  uygulamada tek bir değişiklik, kaydet; `tools/decode.py` ile zaman çizelgesi. Kayıt yazılan tuşları da içerdiği için
  analizden sonra silinmeli.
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
- **Daha sık paket: Akıcılık ayarı** (2026-12-04 akşam, temiz hat, `loss_split` 150 sorgu × 2 konum): aşağı yön 7.5 ms %0, 6.5 ms %0–0.7, 5.5 ms %0–0.7, 4.5 ms %0–0.7, 4.0 ms %2, 3.5 ms %1.3–4. **Ama yukarı yön (yalnız biri gelen cevap) 4.5 ms'de %20–21, 4.0'da %29, 3.5'te %34–37**: klavye radyosu cevap gönderemeyecek kadar meşgul; tuş basışları da o yoldan geliyor. 5.5 ms'de yukarı yön %1–3, 6.5 ms'de %0. Bu yüzden alt sınır 5.5 ms. Gerçek paket süresi ~3.9 ms'de doyuyor (USB yazma), 3.5 ms'nin altı hızlanmıyor. Kare/sn (dalga ve ateş, 15 sn): 8.5 ms/12 paket 9.2; 7.5/11 11.1; 6.5/11 12.5; 5.5/11 14.2–14.3; 5.5/10 15.6; 4.5/11 16.6 (kullanılmıyor). Kare başına 10 pakette tam klavyeye ~3 renk sığıyor (11'de ~6–7, 12'de ~9). Hat kötüyken aynı gün 5.5 ms'de sorgu kaybı %9 da görüldü: kayıp olursa hat bekçisi aralığı açıyor.

### Klavye uykusu
- Klavye bir süre tuşa basılmayınca uyuyor. Dongle bu sırada paketleri yine kabul ediyor (yazma hatası yok) ama hiçbir şeye cevap gelmiyor, `0x05` de cevapsız. Herhangi bir tuşa basınca uyanıyor.
- Hat bekçisi art arda iki sorguyu kaybedince akışı ~20 ms durdurup temiz bir sorgu atıyor. O da cevapsızsa klavye uykuda: kayıp sayılmıyor, aralığa dokunulmuyor, uyanana kadar saniyede bir soruluyor. Akış sürüyor, klavye uyanınca kaldığı yerden görünüyor.

## Yasak
Firmware, flash, fabrika ayarı komutları. Bilinmeyen komut byte'larını körlemesine deneme.

# Aula87: AULA F87 için özel uygulama

AULA F87 klavye (resmi F87 Pro uygulamasıyla çalışıyor), 2.4 GHz dongle ile bağlı. Hedef: resmi uygulamadan daha yetenekli bir masaüstü uygulaması (ışık efektleri, tuş tuş RGB, Premiere/DaVinci/After Effects'e göre otomatik profil, render ilerleme çubuğu, ses görselleştirici, bildirim ışığı, makrolar).

- Protokol ve doğrulanan komutlar: [PROTOCOL.md](PROTOCOL.md). Yeni bir şey çözüldükçe oraya yaz.
- Onaylanan uygulama planı (mimari, tasarım dili, aşamalar M0–M6): `%USERPROFILE%\.claude\plans\ya-mur-im-ek-i-ge-quizzical-mitten-of-f8bb1931-0ecb-401e-83a4-fe823b4aff7e.md` (depoda yok)
- Uygulama kodu: `backend/aula87` (Python paketi), ortam `.venv` (proje kökünde).
  - Testler: `cd backend; ..\.venv\Scripts\python.exe -m pytest -q`
  - Uygulama: `cd backend; ..\.venv\Scripts\python.exe -m aula87 [--hidden]` (pencere + tepsi, tek örnek). `--quit` çalışanı kapatır, kapanana kadar bekler. Arayüz değişince: `npm --prefix frontend run build` (tip kontrolü + çıktı `backend/aula87/resources/ui_dist`), sonra `--quit` ve yeniden başlat.
  - Arayüz geliştirme: `cd backend; ..\.venv\Scripts\python.exe -m aula87 --serve [--device]` (geliştirme köprüsü 127.0.0.1:8765, gerçek motor) + `npm --prefix frontend run dev` (Vite 5173, `/api`'yi köprüye yönlendirir). `--device` olmadan klavyesiz önizleme. Köprünün ayarları ve sahneleri ayrı (`%APPDATA%\Aula87\dev`), gerçek sahnelere dokunmaz. Köprü yeniden başlayınca sayfa kendini yeniler. Uygulama penceresi açıkken `--device` kullanma (ikisi birden klavyeye yazar).
  - Arayüz ekran görüntüsü: `node tools\ui_shot.mjs <çıktı.png> [sayfa] [sahne adı] [genişlik] [yükseklik]` (başsız Edge + CDP, 2x; köprü ve Vite açık olmalı). Kullanıcıya göstermek için bunu kullan, en küçük pencere boyutunu da (1100×700) dene.
  - Demolar: `cd backend; ..\.venv\Scripts\python.exe -m aula87 --headless --demo sweep|showcase|hwtest|<hazır sahne id> [--stats] [--seconds N]` (sahne id'leri `resources/scenes.json`: wave, fire, ocean, edit…; showcase: dört sahne tek akışta art arda, `--seconds` sahne başına)
  - Efekt özeti: `.\.venv\Scripts\python.exe tools\effect_sheet.py [çıktı.png] [tür ...]` (her efekt bir satır, renk sınırı uygulanmış: klavyede görünecek hal)
  - Akış doğrulama (gerçek klavye): `tools\loss_split.py <n> <ms...>` (aşağı/yukarı yönde kayıp, en güvenilir ölçü), `tools\loss_matrix.py` (konum × biçim × aralık), `tools\pacing_probe.py <sahne> <sn>` (worker'ın gerçek zamanlaması ve hat bekçisi, saniye saniye kare/sn), `tools\gui_pacing.py` (pencereli uygulamanın kendisi, etkin sahneyle: kare aralığı, takılma, paket aralığı, aralık değişimleri; `--quit` ile kapatınca rapor yazar). Klavye uyuyorsa uyanmasını beklerler.
  - Kare hızı göze hız olarak görünür: ateş gibi her karede yenilenen efektlerde %9'luk kare hızı farkı bile "yavaşladı" diye fark ediliyor. Zamanlamayı değiştirdikten sonra `gui_pacing` ile ölç (tam klavye sahneleri ~11.3 kare/sn, takılma 0 olmalı).
  - Klavye uyuyor: dongle yazmayı kabul eder ama hiçbir şeye cevap gelmez. Donanım testinde cevap yoksa önce uykuyu düşün (bir tuşa basınca uyanır).
  - Motor hızı (donanımsız): `.\.venv\Scripts\python.exe tools\engine_bench.py`
  - Klavye haritası: `backend/aula87/resources/layouts/f87.json`, `tools/gen_layout.py` ile KB.ini'den üretildi (87 tuş).
  - hidapi tuzağı: `read(n, 0)` sonsuza kadar bekler; `Device` nonblocking modda açılıyor.
- Işık sistemi (`backend/aula87/lighting`):
  - Efekt = `layers/*.py` içinde bir `Layer` sınıfı, parametreleri `params.py` yardımcılarıyla (arayüzdeki alanlar bu şemadan otomatik çıkar). Yeni efekt: sınıfı yaz, `layers/__init__.py` içindeki `ALL`'a ekle. Şu an 33 efekt, 6 kategori.
  - Sahne = alttan üste katmanlar (karışım, opaklık, tuş seçimi). Hazır sahneler `resources/scenes.json` (20, salt okunur); kullanıcının sahneleri ve hazırlarda yaptığı değişiklikler `%APPDATA%\Aula87\scenes.json` (`library.py`).
  - Canlı düzenleme sahneyi baştan kurmaz: parametre değişimi katman nesnesini yerinde günceller, ekle/çıkar/sırala `engine.replace_scene` ile saati sürdürür. Hareket `advance()` ile birikir, hız değişince animasyon zıplamaz.
  - Tuşa tepki efektleri Raw Input'tan beslenir (`input/rawinput.py`): kanca değil, yazmaya gecikme eklemez; yalnızca AULA alıcısından (VID_3554) gelen tuşlar, tarama koduyla (klavye düzeninden bağımsız).
  - Arayüz tuzağı: arka uç aynı kareyi tekrar göndermez (`UiPusher`). Sonradan açılan bileşen son kareyi `bridge.last('frame')` ile almalı, yoksa sabit sahnede karanlık kalır.
- Test aracı: `python f87.py list | model | settings | effect N [parlaklık] [hız] | fixed RRGGBB [parlaklık] | color RRGGBB | hold RRGGBB [sn] [hz]`
- USB kaydı: `tools/capture.ps1` (yönetici ister, bütün USBPcap hub'larını kaydeder, `<OutDir>\STOP` ile durur). Dongle hub3'te, cihaz adresi 2. Analiz: tshark → `tools/decode.py` (zaman çizelgesi), `tools/blocks.py` (blok farkları).
  - Kayıtlar kayıt sırasında yazılan bütün tuşları da içerir. `captures/` ve `*.pcap` depoya girmez (.gitignore). Analiz bitince kaydı ve ondan çıkan zaman çizelgelerini sil, bulguyu PROTOCOL.md'ye yaz. Eski kayıtlar 2026-12-04'te silindi.
- Depo: GitHub'da herkese açık. Kişisel bilgi (ad, e-posta, kullanıcı adlı yollar, sağlık bilgisi), ekran görüntüsü ve kayıt dosyası koyma.
- Ortam: Windows, Python 3.13, `hidapi` 0.15 kurulu. Dongle bu PC'ye takılı, komutları Claude doğrudan çalıştırır.
- Kural: firmware/flash/reset komutlarına dokunma.
- Renk körü dostu: testlerde ve varsayılan paletlerde kırmızıyla yeşili birbirinden ayırt etmeye dayanan bir şey yapma (mavi, turuncu, sarı, beyaz karşıtlıkları kullan; durumu yalnızca renkle anlatma).

## Durum
- [x] Dongle kanalı bulundu, model ID `0x0B`
- [x] Tek renk çalışıyor (sürekli gönderilince sabit)
- [x] Tuş tuş renk (mod `0x10`, sürekli gönderim, gönderilmeyen tuşlar söner)
- [ ] Yan barlar / yön tuşu üstü bar LED'leri
- [x] Efekt seçimi, kalıcı sabit renk, parlaklık, hız (0x44 / 0x04 / 0x09 blokları)
- [ ] Renk bloğunun geri kalanı, tuş atama, makro
- [x] Uygulama mimarisi (plan onaylandı)
- [x] M0: iskelet, harita, protocol/blocks/transport, 20 test
- [x] M1: DeviceWorker + efekt motoru + quantize (28 test; dalga 24 kare/sn; akış sırasında kalıcı yazma çalışıyor)
- [x] Animasyon titremesi: asıl sebep paket kaybı (klavye bir paketi almadan sonraki gelirse öncekini kaybediyor; kayıp oranı radyo koşuluna göre 7 ms'de %0–8). Kayba dayanıklı hizalı kareler (flaş yok), kendini ayarlayan paket aralığı (7.5–14 ms), eşit kare aralığı, uykuyu ayırt eden hat bekçisi (PROTOCOL.md "Paket kaybı", "Çözüm")
- [x] Akış hızı (2026-12-04): tam zamanında uyanan bekleme, sorgu boş yuvada, en hızlıdan başlama, kare aralığı 3 sn tutma (sahne değişince sıfır). Tam klavye 9.4 → 11.3 kare/sn, takılma yok, ateş/yıldızlar klavyede doğrulandı
- [ ] M1 kalan: dongle çıkar-tak testi, gizli donanım efektleri (6, 9, 14, 18), pil byte'ı
- [x] M2: arayüz iskeleti + tasarım dili (pywebview + React/Vite/Tailwind, köprü, Genel Bakış, tepsi, tek örnek). Erken exe denemesi yapılmadı: kullanıcı exe'yi uygulama bitene kadar istemiyor, önce animasyonlar ve özelleştirme.
- [x] Efekt kütüphanesi (33 efekt, 20 hazır sahne) + Aydınlatma sayfası (2026-12-04):
  - sahne listesi, efekt kütüphanesi
  - katmanlar: sürükle-sırala, karışım, opaklık
  - Inspector: renk, palet, açı, nokta ve tuş grubu alanları
  - klavyede tuş seçimi: tıkla, kutu, Alt ile çıkar
- [ ] M3 kalan: donanım efekt paneli (16 efekt, parlaklık, hız, renk), profiller, çıkışta bırakılacak efekt
- [ ] M4–M6: tuş atama, makrolar + programa göre profil, paketleme (exe en sona)

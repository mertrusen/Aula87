<p align="center"><img src="backend/aula87/resources/icons/aula87.png" width="88" alt=""></p>

<h1 align="center">Aula87</h1>

<p align="center">
  A lighting studio for the AULA F87 Pro keyboard on Windows.<br>
  <a href="#english">English</a> · <a href="#türkçe">Türkçe</a> ·
  <a href="https://github.com/mertrusen/Aula87/releases/latest">Download</a>
</p>

![Aula87: lighting editor](docs/lighting.png)

## English

Aula87 is an unofficial desktop app for the AULA F87 Pro that does more than the official software can. You get per-key lighting built from layers with a live preview, 35 effects, and lighting that reacts to audio and to your keys. Scenes can also switch on their own with the program in front, such as Premiere Pro, DaVinci Resolve or After Effects. It also remaps keys and plays macros, and can write both into the keyboard's memory so they keep working with Aula87 closed.

It only sends commands that were checked byte for byte against the official software and tested on real hardware. It never touches firmware.

### Features

- **Per-key lighting, built from layers.** A *scene* is what plays on the keyboard; it is made of layers, and each layer is one *effect* (wave, fire, equalizer…). Pick a scene to play it, or press **Add effect** to stack another effect on it. Effects stack from bottom to top. Each layer has its own blend mode (normal, add, lighten, multiply), opacity and set of keys. Pick keys from presets (letters, numbers, F row, arrows, WASD…) or on the keyboard itself: click, drag a box, or hold Alt to subtract.
- **35 effects in 7 categories:** basic, motion, pulse, nature, sparkle, key-reactive and audio-reactive. The 22 built-in scenes are a starting point: copy one and make it your own.
- **A live preview of what the keyboard really shows,** including its color limits. Changes apply instantly, without restarting the animation.
- **Audio-reactive lighting** (equalizer, sound pulse) follows what your PC is playing through WASAPI loopback. It never uses the microphone and nothing is recorded or saved. Audio capture runs only while an audio layer is in use.
- **Key-reactive effects** (key trail, ripple, heatmap, sparks…) read key presses from the AULA keyboard only, through Raw Input, so typing gets no extra latency. Nothing is logged.
- **A scene per program:** when Premiere Pro, Resolve, After Effects or any program you add comes to the front, its scene plays. When you leave it, your usual scene comes back.
- **The keyboard's own effect:** choose the built-in effect, color, brightness and speed. The keyboard keeps them in its memory and plays them while Aula87 is closed. You can also save the current frame of any scene as the keyboard's own per-key pattern.
- **Key remapping:** change any key to another key, a shortcut, a media key or a macro, or turn it off. A **Num Lock layer** turns the right-hand block into a numpad: the F87 has no Num Lock key, so **Win + End** toggles it, and the layer's keys light up while it's on.
- **Macros:** record them from the keyboard or build them step by step (keys, shortcuts, waits, text). Play once, repeat, while held, or toggle on and off. **Ctrl + Alt + Shift + Pause** stops everything.
- **Works with Aula87 closed:** with **Write to keyboard** on (the default), key assignments and macros go into the keyboard's memory. Only what the keyboard can't do by itself stays in the app: the Num Lock layer and a few macro types.
- **Smoothness setting:** trade colors per frame for frame rate, from about 9 to about 15.5 frames per second on the receiver, with a live readout.
- **Key legends** for US, US with Turkish Q letters and Turkish F, or set automatically from your Windows keyboard layout. This only changes the on-screen drawing, never your layout.
- **English and Turkish interface.** It follows the Windows language by default.
- **Lives in the tray and uses little memory.** Closing the window keeps the lighting running. While the window is hidden, the web view is suspended and memory goes back to Windows. Within a few minutes in the tray the whole app uses about 40 MB (Task Manager's Memory column, all processes together); with the window open it's about 245 MB. It can start with Windows.
- **Smooth wireless animation:** frames survive lost radio packets, packet spacing tunes itself, and the app can tell when the keyboard is asleep. Details are in [PROTOCOL.md](PROTOCOL.md).
- **USB cable:** per-key lighting with no color limit and no packet loss (about 15 frames per second, the cable's own limit).

| | |
|---|---|
| ![Overview](docs/overview.png) | ![Effect library](docs/effects.png) |
| **Overview:** live preview, link quality, scenes | **Add effect:** the effect library opens next to the layers |
| ![Scene per program](docs/profiles.png) | ![Turkish interface](docs/turkish.png) |
| **Scene per program** | **Turkish interface** with Turkish Q legends |
| ![Key mapping](docs/keymap.png) | ![Macros](docs/macros.png) |
| **Key mapping:** Num Lock layer turns the right block into a numpad | **Macros:** record, edit steps, bind to a key |

### Compatibility

| Keyboard | Connection | Status |
|---|---|---|
| AULA F87 Pro | 2.4 GHz receiver (USB ID `3554:FA09`) | **Supported and tested** |
| AULA F87 | 2.4 GHz receiver | Should work: same key layout and protocol (model ID `0x8F`). Not tested yet. |
| AULA F87 Pro | USB cable (USB ID `258A:010C`) | **Per-key lighting tested.** The keyboard's own effect, key assignments and macros can't be written over the cable yet: Aula87 writes them the next time the keyboard connects through the receiver. While Aula87 runs, assignments work over the cable too. |
| AULA F75, F99 and other models | Receiver | Not supported: different key layout. They connect, but the lighting won't line up with the keys. |
| Any model | Bluetooth | Not supported: lighting commands go through the receiver or the cable. |

If the keyboard doesn't respond, press a key. On the receiver it falls asleep after a while.

Aula87 can't control the light bars on the sides or the strip above the arrow keys (the official software can't either): the keyboard drives them by itself.

### Download and run

1. Download the latest `Aula87-x.y.z-win64.zip` from [Releases](https://github.com/mertrusen/Aula87/releases/latest).
2. Extract it anywhere and run `Aula87.exe`. No installer and no admin rights needed.
3. It's best not to run the official AULA software at the same time, because both write to the keyboard.

You need Windows 10 or 11 (64-bit) and the Microsoft Edge WebView2 Runtime. Windows 11 already has it. On Windows 10 it usually comes with Edge, or you can install it from Microsoft.

The exe isn't signed, so SmartScreen may warn you. Click **More info → Run anyway**.

### Key assignments and macros

Assignments and macros you make in Aula87 replace the ones written with the official software once you add your first one. Until then Aula87 leaves the keyboard's memory alone. Turning **Write to keyboard** off, or the emergency stop, puts the keyboard's factory key table back. The Fn layers aren't editable yet.

Software assignments (the Num Lock layer, and macros the keyboard can't play by itself) use a low-level keyboard hook while Aula87 runs. It only looks up each key in your assignments and never records anything. Windows doesn't let it act inside programs running as administrator.

### Privacy

- No network access, no telemetry and no account.
- Settings and your scenes are stored in `%APPDATA%\Aula87`.
- Key-reactive effects only see which key went down, and audio-reactive effects only see sound levels. Key assignments only look up each key in your list. All of this stays in memory and is never saved.

### Building from source

You need Python 3.13 and Node.js 22 or newer.

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r backend\requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
cd backend
..\.venv\Scripts\python.exe -m aula87
```

- Tests: `cd backend; ..\.venv\Scripts\python.exe -m pytest -q`
- UI development with live reload: `python -m aula87 --serve` (in `backend`) together with `npm --prefix frontend run dev`. Without `--device` it runs without touching the keyboard.
- Package as an exe: `.\tools\build_exe.ps1`, which creates `dist\Aula87\Aula87.exe` and a zip.

The code is in `backend/aula87` (Python: device, lighting engine, audio, Windows integration) and `frontend/src` (React UI shown in WebView2). The protocol notes are in [PROTOCOL.md](PROTOCOL.md).

### Credits

The wired protocol notes come from the OpenRGB community. Bundled fonts: Barlow and JetBrains Mono (SIL OFL). Icons: Phosphor (MIT). The default palettes use the colorblind-safe Okabe–Ito colors.

AULA is a trademark of its owner. This project is not affiliated with or endorsed by AULA.

---

## Türkçe

![Aula87: Türkçe arayüz](docs/turkish.png)

Aula87, AULA F87 Pro için resmi olmayan bir masaüstü uygulaması ve resmi yazılımın yapamadıklarını yapıyor. Katmanlarla kurulan, canlı önizlemeli tuş tuş aydınlatma, 35 efekt, sese ve tuşlara tepki veren ışık var. Öndeki programa göre sahne de kendiliğinden değişebiliyor: Premiere Pro, DaVinci Resolve, After Effects gibi. Tuş atar, makro oynatır; ikisini de klavyenin hafızasına yazıp Aula87 kapalıyken de çalıştırabilir.

Yalnızca resmi yazılımla byte byte karşılaştırılmış ve gerçek donanımda denenmiş komutlar gönderir. Firmware'e asla dokunmaz.

### Özellikler

- **Katmanlarla tuş tuş aydınlatma.** *Sahne* klavyede çalan şeydir; katmanlardan oluşur, her katman bir *efekttir* (dalga, ateş, ekolayzır…). Sahneye tıklayınca çalar, **Efekt ekle** ile üstüne başka bir efekt koyarsın. Efektler alttan üste dizilir. Her katmanın kendi karışım modu (normal, toplama, en açık, çarpma), opaklığı ve tuş seçimi var. Tuşları hazır gruplardan (harfler, rakamlar, F sırası, oklar, WASD…) ya da doğrudan klavyenin üstünden seçebilirsin: tıkla, kutu çiz, çıkarmak için Alt'a bas.
- **7 kategoride 35 efekt:** temel, hareket, nabız, doğa, parıltı, tuşa tepki ve sese tepki. 22 hazır sahneyle başlayabilir, birini kopyalayıp kendine göre değiştirebilirsin.
- **Klavyenin gerçekte gösterdiğinin canlı önizlemesi,** renk sınırları dahil. Değişiklik anında uygulanır, animasyon baştan başlamaz.
- **Sese tepki veren ışık** (ekolayzır, ses nabzı) bilgisayarda çalan sese WASAPI loopback ile uyar. Mikrofonu asla kullanmaz, hiçbir şey kaydedilmez. Ses yalnızca sese tepki veren bir katman kullanılırken dinlenir.
- **Tuşa tepki veren efektler** (tuş izi, halka dalgası, ısı haritası, kıvılcım…) tuşları Raw Input ile yalnızca AULA klavyesinden okur, yazmaya gecikme eklemez. Hiçbir şey kaydedilmez.
- **Programa göre sahne:** Premiere Pro, Resolve, After Effects ya da eklediğin herhangi bir program öne gelince onun sahnesi oynar. Programdan çıkınca her zamanki sahnen geri gelir.
- **Klavyenin kendi efekti:** donanım efektini, rengini, parlaklığını ve hızını sen seçersin. Klavye bunları hafızasında tutar, Aula87 kapalıyken de oynatır. Herhangi bir sahnenin o anki karesini klavyenin kendi tuş tuş deseni olarak da kaydedebilirsin.
- **Tuş atama:** her tuşu başka bir tuşa, kısayola, medya tuşuna ya da makroya çevirebilir veya kapatabilirsin. **Num Lock katmanı** sağ bloğu numpad yapar: F87'de Num Lock tuşu yok, **Win + End** açıp kapatır, açıkken katmanın tuşları yanar.
- **Makrolar:** klavyeden kaydedersin ya da adım adım kurarsın (tuş, kısayol, bekleme, metin). Bir kez, tekrarlı, basılı tuttukça ya da aç/kapat oynar. **Ctrl + Alt + Shift + Pause** hepsini durdurur.
- **Aula87 kapalıyken de çalışır:** **Klavyeye yaz** açıkken (varsayılan) tuş atamaları ve makrolar klavyenin hafızasına gider. Yalnızca klavyenin kendi başına yapamadıkları uygulamada kalır: Num Lock katmanı ve birkaç makro türü.
- **Akıcılık ayarı:** karedeki renk sayısıyla kare hızı arasında seçim yaparsın; alıcıyla yaklaşık 9'dan 15,5 kare/sn'ye kadar, canlı ölçümle.
- **Tuş harfleri** ABD, ABD + Türkçe Q ve Türkçe F için var ya da Windows klavye düzenine göre otomatik seçilir. Bu yalnızca ekrandaki çizimi değiştirir, klavye düzenini değil.
- **Türkçe ve İngilizce arayüz.** Varsayılan olarak Windows diline uyar.
- **Tepside çalışır, az bellek kullanır.** Pencereyi kapatınca ışık sürer. Pencere gizliyken web görünümü askıya alınır, bellek Windows'a geri verilir. Tepside birkaç dakika içinde uygulamanın tamamı yaklaşık 40 MB'a iner (Görev Yöneticisi'nin Bellek sütunu, bütün süreçler birlikte). Pencere açıkken yaklaşık 245 MB. İstersen Windows ile başlar.
- **Kablosuzda akıcı animasyon:** kareler kaybolan radyo paketlerinden etkilenmez, paket aralığı kendini ayarlar, uygulama klavyenin uyuduğunu anlar. Ayrıntılar [PROTOCOL.md](PROTOCOL.md) dosyasında.
- **USB kablo:** renk sınırı ve paket kaybı olmadan tuş tuş ışık (yaklaşık 15 kare/sn, kablonun kendi sınırı).

### Uyumlu klavyeler

| Klavye | Bağlantı | Durum |
|---|---|---|
| AULA F87 Pro | 2.4 GHz alıcı (USB kimliği `3554:FA09`) | **Destekleniyor, test edildi** |
| AULA F87 | 2.4 GHz alıcı | Çalışması bekleniyor: tuş düzeni ve protokol aynı (model kimliği `0x8F`). Henüz test edilmedi. |
| AULA F87 Pro | USB kablo (USB kimliği `258A:010C`) | **Tuş tuş ışık test edildi.** Klavyenin kendi efekti, tuş atamaları ve makrolar kabloyla henüz yazılamıyor: Aula87 onları klavye alıcıyla bağlandığında yazar. Aula87 açıkken atamalar kabloda da çalışır. |
| AULA F75, F99 ve diğer modeller | Alıcı | Desteklenmiyor: tuş düzeni farklı. Bağlanırlar ama ışık tuşlarla örtüşmez. |
| Herhangi bir model | Bluetooth | Desteklenmiyor: ışık komutları alıcı ya da kablo üzerinden gidiyor. |

Klavye tepki vermiyorsa bir tuşa bas. Alıcıyla kullanırken bir süre sonra uykuya geçiyor.

Yanlardaki ışık barlarını ve ok tuşlarının üstündeki şeridi Aula87 yönetemiyor (resmi yazılım da yönetemiyor): onları klavye kendisi yakar.

### İndir ve çalıştır

1. [Releases](https://github.com/mertrusen/Aula87/releases/latest) sayfasından en son `Aula87-x.y.z-win64.zip` dosyasını indir.
2. İstediğin bir yere çıkar ve `Aula87.exe`'yi çalıştır. Kurulum ya da yönetici izni gerekmez.
3. Resmi AULA yazılımını aynı anda çalıştırmamak daha iyi, çünkü ikisi de klavyeye yazıyor.

Windows 10 ya da 11 (64 bit) ve Microsoft Edge WebView2 Runtime gerekli. Windows 11'de zaten yüklü. Windows 10'da genellikle Edge ile gelir, gelmediyse Microsoft'tan kurulur.

Exe imzalı olmadığı için SmartScreen uyarı verebilir. **Ek bilgi → Yine de çalıştır** de.

### Tuş atamaları ve makrolar

Aula87'de yaptığın atamalar ve makrolar, ilkini eklediğin an resmi yazılımla yazılanların yerine geçer. O zamana kadar Aula87 klavyenin hafızasına dokunmaz. **Klavyeye yaz** kapatılırsa ya da acil durdurmada klavyenin fabrika tuş tablosu geri yazılır. Fn katmanları henüz düzenlenemiyor.

Yazılımda kalan atamalar (Num Lock katmanı, klavyenin kendi oynatamadığı makrolar) Aula87 açıkken düşük seviyeli bir klavye kancası kullanır. Kanca her tuşu yalnızca atama listende arar, hiçbir şey kaydetmez. Windows, yönetici olarak çalışan programların içinde çalışmasına izin vermez.

### Gizlilik

- İnternete bağlanmaz. Telemetri ve hesap yok.
- Ayarlar ve sahnelerin `%APPDATA%\Aula87` klasöründe durur.
- Tuşa tepki veren efektler yalnızca hangi tuşa basıldığını, sese tepki verenler yalnızca ses seviyelerini görür. Tuş atamaları her tuşu yalnızca listende arar. Hepsi bellekte kalır, hiçbir yere kaydedilmez.

### Kaynaktan derleme

Python 3.13 ve Node.js 22 ya da daha yenisi gerekli. Komutlar yukarıdaki [Building from source](#building-from-source) bölümünde. Testler `cd backend; ..\.venv\Scripts\python.exe -m pytest -q`, exe paketi `.\tools\build_exe.ps1` ile.

### Teşekkürler

Kablolu protokol notları OpenRGB topluluğundan. Uygulamayla gelen fontlar: Barlow ve JetBrains Mono (SIL OFL). İkonlar: Phosphor (MIT). Varsayılan paletler renk körü dostu Okabe–Ito renklerini kullanır.

AULA, sahibinin ticari markasıdır. Bu proje AULA ile bağlantılı değildir ve AULA tarafından onaylanmamıştır.

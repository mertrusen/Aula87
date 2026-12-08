/** Python tarafıyla sözleşme (aula87/ui/api.py). Alan adları iki tarafta aynı. */

export type RawKey = {
  id: string
  label: string
  led: number
  vk: number
  rect: [number, number, number, number]
  /** klavye birimi: x, y, genişlik, yükseklik */
  u: [number, number, number, number]
  remappable: boolean
}

export type RawLayout = {
  model: string
  modelId: number
  canvas: { w: number; h: number }
  keys: RawKey[]
  groups: Record<string, string[]>
}

export type DeviceState = {
  /** klavyeyle bağlantı açık (alıcı ya da USB kablosu) */
  connected: boolean
  /** klavye cevap veriyor mu (null: henüz bilinmiyor) */
  awake: boolean | null
  model: string | null
  modelId: number | null
  /** bağlantı yolu: 2.4 GHz alıcı ya da USB kablosu */
  link: 'dongle' | 'wired' | null
}

export type LinkState = { spacingMs: number; lossPct: number; probes: number; lost: number }

export type StreamState = { fps: number; colors: number; packets: number; budget: number; pps: number }

/** Sahne listesindeki katman özeti (üstteki katman önce) */
export type LayerInfo = {
  id: string
  type: string
  name: string
  blend: string
  opacity: number
  enabled: boolean
  colors: string[]
  keys: string
}

export type Preset = {
  id: string
  name: string
  hint: string
  /** uygulamayla gelen sahne (silinemez, değişiklikleri sıfırlanabilir) */
  builtin: boolean
  /** hazır sahne düzenlenmiş */
  modified: boolean
  thumb: string
  layers: LayerInfo[]
}

/** preset: klavyede oynayan sahne (profil etkinse profilin sahnesi); profile: öndeki programın kuralı */
export type LightingState = {
  enabled: boolean
  preset: string
  brightness: number
  profile: { exe: string; name: string } | null
}

// ---- ayarlar ve profiller (aula87/app.py: settings_state) --------------------------------------------------

export type Language = 'auto' | 'tr' | 'en'
/** klavyedeki harf baskısı: ABD, ABD dizilimi + Türkçe Q harfleri, Türkçe F */
export type Legends = 'auto' | 'us' | 'tr-q' | 'tr-f'

export type Profile = { exe: string; name: string; scene: string }

export type SettingsState = {
  language: Language
  legends: Legends
  closeToTray: boolean
  startWithWindows: boolean
  /** Windows ile başlatma yalnızca paketlenmiş sürümde */
  autostartAvailable: boolean
  profilesEnabled: boolean
  profiles: Profile[]
  /** Akıcılık 0-4 (aula87/lighting/engine.py SMOOTHNESS): kare başına paket ve paket aralığının alt sınırı */
  smoothness: number
  /** "Otomatik" seçeneğinin karşılığı: Windows'un dili ve klavye düzeni */
  system: { language: 'tr' | 'en'; legends: 'us' | 'tr-q' | 'tr-f' }
}

export type SettingsChanges = Partial<
  Pick<SettingsState, 'language' | 'legends' | 'closeToTray' | 'startWithWindows' | 'profilesEnabled' | 'profiles' | 'smoothness'>
>

// ---- tuş atamaları (aula87/input/keymap.py, hook.py) -----------------------------------------------------

/** tuş kimliği -> hedef tuş kimliği ("" = tuş kapalı). Kimlikler DOM `code` adları (KeyA, Numpad7, F13...). */
export type KeyMapping = Record<string, string>

export type KeymapState = {
  enabled: boolean
  /** her zaman geçerli tek tuş atamaları */
  remap: KeyMapping
  /** Win basılıyken geçerli atamalar */
  winLayer: KeyMapping
  /** bu çalışmada kanca kurulabilir mi (klavyesiz önizlemede hayır) */
  available: boolean
  /** kanca şu an açık ve atamalar çalışıyor */
  active: boolean
  error: string | null
  /** "Klavyeye yaz": tek tuş atamalarının yazılabilenleri klavyenin hafızasına (device/hwkeymap.py) */
  onKeyboard: boolean
  keyboard: {
    /** klavyede olan (ya da yazılacak) atamaların kaynak tuşları; gerisi yazılımda */
    keys: string[]
    pending: boolean
    error: string | null
    /** kablolu bağlantıda yazılamaz */
    supported: boolean
    offline: boolean
  }
  stats: { mapped: number; blocked: number; slow: number; maxMs: number }
}

export type KeymapChanges = Partial<Pick<KeymapState, 'enabled' | 'remap' | 'winLayer' | 'onKeyboard'>>

// ---- makrolar (aula87/input/macros.py) -------------------------------------------------------------------

/** tap: bas-bırak; down/up: kısayollar için ayrı bas / bırak; wait: ms bekle; text: harf harf yaz */
export type MacroStep =
  | { t: 'tap' | 'down' | 'up'; key: string }
  | { t: 'wait'; ms: number }
  | { t: 'text'; text: string }

/** once: bir kez (repeat kez); hold: basılı tuttukça tekrar; toggle: bas başlasın, bir daha bas dursun */
export type MacroMode = 'once' | 'hold' | 'toggle'

export type Macro = { id: string; name: string; mode: MacroMode; repeat: number; steps: MacroStep[] }

export type MacrosState = {
  macros: Macro[]
  /** bu çalışmada oynatılabilir mi (klavyesiz önizlemede hayır) */
  available: boolean
  /** şu an oynayan makroların kimlikleri */
  running: string[]
  /** makro id -> on: klavyenin hafızasında (Klavyeye yaz açık, bir tuşa atanmış); why: klavyeye neden yazılamaz
   *  (null = yazılabilir; arka uç metni, tx ile çevrilir) */
  keyboard: Record<string, { on: boolean; why: string | null }>
}

/** kaydet: id yoksa yeni makro; verilmeyen alanlar olduğu gibi kalır */
export type MacroChanges = Partial<Omit<Macro, 'id'>> & { id?: string }

// ---- klavyenin kendi efekti (aula87/device/hardware.py) ------------------------------------------------

/** parlaklık ve hız 0-4 (5 kademe); renk: paletin ilk rengi (renkli modda da saklı kalır) */
export type HwEffectSettings = { brightness: number; speed: number; colorful: boolean; color: string }

export type HwEffect = {
  /** klavyedeki numara (resmi uygulamanın LedOpt sırası, gizliler dahil) */
  id: number
  name: string
  /** resmi uygulamadaki adı */
  official: string
  speed: boolean
  brightness: boolean
  /** tek renk seçilebilir */
  color: boolean
  /** renkli (gökkuşağı) modu var */
  colorful: boolean
  /** resmi uygulamada gizli */
  hidden: boolean
  /** null: klavyeden henüz okunmadı */
  settings: HwEffectSettings | null
}

export type HardwareState = {
  /** ayar bloğu klavyeden okundu */
  known: boolean
  /** klavyede seçili efekt */
  effect: number | null
  effects: HwEffect[]
  /** klavyeye yazılmayı bekleyen değişiklik var */
  pending: boolean
  error: string | null
  /** klavyesiz önizleme: yazma yok */
  offline: boolean
  /** bu bağlantıda ayarlanabilir mi (USB kablosunda hayır: komutu bilinmiyor) */
  supported: boolean
  /** ayarlanamıyorsa nedeni */
  note: string | null
}

export type HardwareChanges = { effect?: number; brightness?: number; speed?: number; colorful?: boolean; color?: string }

// ---- efekt kataloğu (aula87/lighting/params.py, layers/__init__.py: catalog) ------------------------------

export type ParamKind = 'color' | 'palette' | 'number' | 'int' | 'enum' | 'bool' | 'angle' | 'point' | 'groups'

export type KeyGroup = { keys: string[]; color: string }

export type ParamValue = string | number | boolean | string[] | number[] | KeyGroup[]

export type ParamSchema = {
  key: string
  label: string
  kind: ParamKind
  default: ParamValue
  min?: number
  max?: number
  step?: number
  unit?: string
  /** gösterim çarpanı (0..1 -> %0..100) */
  scale?: number
  hint?: string
  options?: { value: string; label: string }[]
  minLen?: number
  maxLen?: number
}

export type EffectSchema = {
  type: string
  name: string
  category: string
  description: string
  /** tuşa basınca tepki verir */
  reactive: boolean
  params: ParamSchema[]
}

export type Named = { id: string; name: string }

export type Catalog = {
  effects: EffectSchema[]
  categories: Named[]
  palettes: (Named & { colors: string[] })[]
  blends: (Named & { hint?: string })[]
  groups: Named[]
}

// ---- sahne düzenleme (aula87/lighting/library.py) ------------------------------------------------------

/** null: bütün tuşlar; metin: grup adı ya da tek tuş; liste: tuş kimlikleri ve/veya grup adları */
export type KeySel = null | string | string[]

export type LayerSpec = {
  id: string
  type: string
  /** boş: efektin adı */
  name: string
  params: Record<string, ParamValue>
  keys: KeySel
  opacity: number
  blend: string
  enabled: boolean
}

/** layers: alttan üste (motorun çizim sırası) */
export type SceneSpec = { id: string; name: string; hint: string; builtin: boolean; modified: boolean; layers: LayerSpec[] }

export type LayerChanges = {
  params?: Record<string, ParamValue>
  keys?: KeySel
  opacity?: number
  blend?: string
  enabled?: boolean
  name?: string
}

export type Preview = { fps: number; frames: string[] }

export type Snapshot = {
  version: string
  device: DeviceState
  link: LinkState
  stream: StreamState
  lighting: LightingState
  presets: Preset[]
  catalog: Catalog
  hardware: HardwareState
  settings: SettingsState
  keymap: KeymapState
  macros: MacrosState
}

/** colors: tuş sırasıyla (layout.keys) RRGGBB'ler art arda; null = yazılım ışığı yok (donanım efekti).
 *  live: klavyeye giden kare (true) ya da klavye yokken motorun önizlemesi (false). */
export type FrameEvent = { colors: string | null; live: boolean }

export type Events = {
  device: DeviceState
  link: LinkState
  stream: StreamState
  lighting: LightingState
  frame: FrameEvent
  /** sahne listesi değişti ya da küçük resimler yenilendi */
  scenes: Preset[]
  hardware: HardwareState
  settings: SettingsState
  keymap: KeymapState
  macros: MacrosState
}

export type Methods = {
  snapshot: [void, Snapshot]
  layout: [void, RawLayout]
  'lighting.setPreset': [{ id: string }, LightingState]
  'lighting.setEnabled': [{ enabled: boolean }, LightingState]
  'lighting.setBrightness': [{ value: number }, LightingState]
  'hardware.get': [void, HardwareState]
  'hardware.set': [{ changes: HardwareChanges }, HardwareState]
  'hardware.refresh': [void, null]
  'hardware.saveKeys': [void, HardwareState]
  'effects.catalog': [void, Catalog]
  'effects.preview': [{ type: string; params?: Record<string, ParamValue>; seconds?: number; fps?: number; base?: string }, Preview]
  'effects.posters': [void, Record<string, string>]
  'scene.get': [{ id: string }, SceneSpec]
  'scene.create': [{ name?: string; from?: string }, SceneSpec]
  'scene.rename': [{ id: string; name: string }, SceneSpec]
  'scene.delete': [{ id: string }, { active: string }]
  'scene.reset': [{ id: string }, SceneSpec]
  'layer.add': [{ scene: string; type: string; index?: number }, SceneSpec]
  'layer.update': [{ scene: string; layer: string; changes: LayerChanges }, LayerSpec]
  'layer.remove': [{ scene: string; layer: string }, SceneSpec]
  'layer.move': [{ scene: string; layer: string; index: number }, SceneSpec]
  'layer.duplicate': [{ scene: string; layer: string }, SceneSpec]
  'settings.get': [void, SettingsState]
  'settings.set': [{ changes: SettingsChanges }, SettingsState]
  'system.programs': [void, string[]]
  'keymap.get': [void, KeymapState]
  'keymap.set': [{ changes: KeymapChanges }, KeymapState]
  'macros.get': [void, MacrosState]
  'macros.save': [{ macro: MacroChanges }, Macro]
  'macros.delete': [{ id: string }, MacrosState]
  /** arayüzdeki "Dene": bir tur oynatır; false: zaten oynuyor */
  'macros.play': [{ id: string }, boolean]
  'macros.stop': [void, MacrosState]
  'ui.ready': [void, null]
}

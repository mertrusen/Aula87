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
  /** alıcı (dongle) takılı ve açık */
  connected: boolean
  /** klavye cevap veriyor mu (null: henüz bilinmiyor) */
  awake: boolean | null
  model: string | null
  modelId: number | null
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

export type LightingState = { enabled: boolean; preset: string; brightness: number }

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
  blends: Named[]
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
}

export type Methods = {
  snapshot: [void, Snapshot]
  layout: [void, RawLayout]
  'lighting.setPreset': [{ id: string }, LightingState]
  'lighting.setEnabled': [{ enabled: boolean }, LightingState]
  'lighting.setBrightness': [{ value: number }, LightingState]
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
  'ui.ready': [void, null]
}

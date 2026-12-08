/** Sahte arka uç: arayüzü tarayıcıda, Python ve klavye olmadan geliştirmek için.
 *  Klavye haritasını ve hazır sahneleri Python paketinin kendi dosyalarından okur. */
import rawLayout from '@res/layouts/f87.json'
import scenesFile from '@res/scenes.json'
import { frameToHex } from '../lib/color'
import { toGeometry } from '../lib/geometry'
import { describeLayers, makeCtx, SceneRenderer, type SceneSpec } from '../lib/scenes'
import type { Dispatch, Transport } from './api'
import type {
  Catalog,
  DeviceState,
  HardwareState,
  KeymapChanges,
  KeymapState,
  LightingState,
  Macro,
  MacroChanges,
  MacrosState,
  LinkState,
  Preset,
  RawLayout,
  SettingsChanges,
  SettingsState,
  Snapshot,
  StreamState,
} from './types'

const UNIFORM = new Set(['breathing', 'warm', 'dark'])
/** sahte arka uçta efekt kataloğu yok: Aydınlatma sayfası bunun yerine geliştirme köprüsünü önerir */
const EMPTY_CATALOG: Catalog = { effects: [], categories: [], palettes: [], blends: [], groups: [] }
/** donanım efektleri de yok (Aydınlatma sayfası zaten geliştirme köprüsünü istiyor) */
const NO_HARDWARE: HardwareState = {
  known: false,
  effect: null,
  effects: [],
  pending: false,
  error: null,
  offline: true,
  supported: true,
  note: null,
}

export function createMock(emit: Dispatch): Transport {
  const layout = rawLayout as unknown as RawLayout
  const geom = toGeometry(layout)
  const ctx = makeCtx(geom, layout.groups)
  const specs = scenesFile.scenes as unknown as SceneSpec[]
  const spec = (id: string) => specs.find((s) => s.id === id) ?? specs[0]

  const thumb = (s: SceneSpec) => {
    const r = new SceneRenderer(ctx, s)
    let u8 = r.render(0)
    for (let t = 0.05; t <= 1.5; t += 0.05) u8 = r.render(t)
    return frameToHex(u8)
  }
  const presets: Preset[] = specs.map((s) => ({
    id: s.id,
    name: s.name,
    hint: s.hint,
    builtin: true,
    modified: false,
    layers: describeLayers(s),
    thumb: thumb(s),
  }))

  let lighting: LightingState = { enabled: true, preset: 'wave', brightness: 1, profile: null }
  let settings: SettingsState = {
    language: 'auto',
    legends: 'auto',
    closeToTray: true,
    startWithWindows: false,
    autostartAvailable: false,
    profilesEnabled: true,
    profiles: [],
    smoothness: 1,
    system: { language: navigator.language.startsWith('tr') ? 'tr' : 'en', legends: 'tr-q' },
  }
  let keymap: KeymapState = {
    enabled: true,
    remap: {},
    winLayer: {},
    available: false,
    active: false,
    error: null,
    onKeyboard: false,
    keyboard: { keys: [], pending: false, error: null, supported: true, offline: true },
    stats: { mapped: 0, blocked: 0, slow: 0, maxMs: 0 },
  }
  let macros: MacrosState = { macros: [], available: false, running: [], keyboard: {} }
  let renderer = new SceneRenderer(ctx, spec(lighting.preset))
  let t0 = performance.now()
  const device: DeviceState = { connected: true, awake: true, model: 'AULA F87 Pro', modelId: 0x0b, link: 'dongle' }
  const link: LinkState = { spacingMs: 7, lossPct: 0.4, probes: 0, lost: 0 }
  const stream: StreamState = { fps: 10.2, colors: 8, packets: 11, budget: 11, pps: 140 }

  const updateStream = () => {
    const uniform = UNIFORM.has(lighting.preset)
    stream.fps = lighting.enabled ? (uniform ? 29 + Math.random() * 0.4 : 9.8 + Math.random() * 0.8) : 0
    stream.colors = lighting.enabled ? (uniform ? 1 : 7 + Math.round(Math.random())) : 0
    stream.packets = lighting.enabled ? (uniform ? 1 : 11) : 0
    stream.pps = Math.round(stream.fps * stream.packets + 3)
  }

  setInterval(() => {
    if (!lighting.enabled) return emit('frame', { colors: null, live: true })
    const u8 = renderer.render((performance.now() - t0) / 1000, lighting.brightness)
    emit('frame', { colors: frameToHex(u8), live: true })
  }, 50)

  setInterval(() => {
    link.probes += 3
    if (Math.random() < 0.012 * 3) link.lost += 1
    link.lossPct = Math.max(0, Math.min(3, link.lossPct + (Math.random() - 0.5) * 0.3))
    link.spacingMs = link.lossPct > 1.5 ? 7.5 : 7
    updateStream()
    emit('link', { ...link })
    emit('stream', { ...stream })
  }, 1000)

  const setLighting = (patch: Partial<LightingState>) => {
    const prev = lighting
    lighting = { ...lighting, ...patch }
    if (patch.preset && patch.preset !== prev.preset) {
      renderer = new SceneRenderer(ctx, spec(lighting.preset))
      t0 = performance.now()
    }
    updateStream()
    emit('lighting', lighting)
    return lighting
  }

  return {
    async call(method, params) {
      const p = (params ?? {}) as Record<string, unknown>
      switch (method) {
        case 'snapshot':
          updateStream()
          return {
            version: '0.1.0',
            device,
            link: { ...link },
            stream: { ...stream },
            lighting,
            presets,
            catalog: EMPTY_CATALOG,
            hardware: NO_HARDWARE,
            settings,
            keymap,
            macros,
          } satisfies Snapshot
        case 'keymap.get':
          return keymap
        case 'keymap.set':
          keymap = { ...keymap, ...((p.changes ?? {}) as KeymapChanges) }
          emit('keymap', keymap)
          return keymap
        case 'macros.get':
          return macros
        case 'macros.save': {
          const c = (p.macro ?? {}) as MacroChanges
          const old = macros.macros.find((m) => m.id === c.id)
          let id = c.id ?? ''
          if (!old) for (let i = 1; !id || macros.macros.some((m) => m.id === id); i++) id = `m${i}`
          const m: Macro = { ...(old ?? { name: '', mode: 'once', repeat: 1, steps: [] }), ...c, id }
          if (!m.name) m.name = `Makro ${macros.macros.length + 1}`
          macros = { ...macros, macros: old ? macros.macros.map((x) => (x.id === id ? m : x)) : [...macros.macros, m] }
          emit('macros', macros)
          return m
        }
        case 'macros.delete':
          macros = { ...macros, macros: macros.macros.filter((m) => m.id !== p.id) }
          emit('macros', macros)
          return macros
        case 'macros.play':
          throw new Error('önizlemede makro oynatılmaz')
        case 'macros.stop':
          return macros
        case 'hardware.get':
        case 'hardware.saveKeys':
          return NO_HARDWARE
        case 'settings.get':
          return settings
        case 'settings.set':
          settings = { ...settings, ...((p.changes ?? {}) as SettingsChanges) }
          emit('settings', settings)
          return settings
        case 'system.programs':
          return ['afterfx.exe', 'chrome.exe', 'resolve.exe']
        case 'layout':
          return layout
        case 'lighting.setPreset':
          return setLighting({ preset: String(p.id), enabled: true })
        case 'lighting.setEnabled':
          return setLighting({ enabled: Boolean(p.enabled) })
        case 'lighting.setBrightness':
          return setLighting({ brightness: Math.max(0, Math.min(1, Number(p.value))) })
        case 'ui.ready':
          return null
        default:
          throw new Error(`bilinmeyen çağrı: ${method}`)
      }
    },
  }
}

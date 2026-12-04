import { create } from 'zustand'
import { bridge } from '../bridge/api'
import type {
  Catalog,
  DeviceState,
  HardwareChanges,
  HardwareState,
  HwEffectSettings,
  LightingState,
  LinkState,
  Preset,
  SceneSpec,
  SettingsChanges,
  SettingsState,
  StreamState,
} from '../bridge/types'
import { toGeometry, type Geometry } from '../lib/geometry'
import { editor } from './editor'

export type Page = 'overview' | 'lighting' | 'keymap' | 'macros' | 'profiles' | 'settings'

/** Aydınlatma sayfasının sol paneli: sahneler, klavyenin kendi efekti (efekt kütüphanesi "Efekt ekle"de) */
export type LeftTab = 'scenes' | 'keyboard'

/** Klavye önizlemesinde tuş seçimi: katmanın tuşları ya da "Tuş grupları" efektinde bir grubun tuşları */
export type Picking = { layer: string; group: number | null }

export type AppState = {
  version: string
  mock: boolean
  geom: Geometry
  device: DeviceState
  link: LinkState
  stream: StreamState
  lighting: LightingState
  presets: Preset[]
  catalog: Catalog
  /** saniyede bir örnek, son 2 dakika */
  spacingHistory: number[]
  lossHistory: number[]
  page: Page
  hoverKey: string | null
  /** üstünde durulan tuşun o anki rengi (RRGGBB, null = sönük) */
  hoverColor: string | null
  /** düzenlenen sahne (her zaman etkin sahne); arayüz bunun tek sahibi */
  editing: SceneSpec | null
  selectedLayer: string | null
  picking: Picking | null
  toast: { id: number; text: string } | null
  hardware: HardwareState
  leftTab: LeftTab
  settings: SettingsState
}

const HISTORY = 120

function push(arr: number[], v: number): number[] {
  const out = arr.length >= HISTORY ? arr.slice(arr.length - HISTORY + 1) : arr.slice()
  out.push(v)
  return out
}

export const useApp = create<AppState>(() => ({}) as AppState)

let brightnessTimer = 0
let brightnessPending: number | null = null
let toastTimer = 0
let hwTimer = 0
let hwPending: HardwareChanges | null = null

/** donanım efektinin değişikliğini arayüzde hemen göster (arka uç yarım saniye sonra klavyeye yazar) */
function applyHardware(hw: HardwareState, c: HardwareChanges): HardwareState {
  const effect = c.effect ?? hw.effect
  const effects = hw.effects.map((e) => {
    if (e.id !== effect || !e.settings) return e
    const s: HwEffectSettings = { ...e.settings }
    if (c.brightness !== undefined) s.brightness = c.brightness
    if (c.speed !== undefined) s.speed = c.speed
    if (c.colorful !== undefined) s.colorful = c.colorful
    if (c.color !== undefined) {
      s.color = c.color
      s.colorful = false
    }
    return { ...e, settings: s }
  })
  return { ...hw, effect, effects, pending: true }
}

export const actions = {
  setPage: (page: Page) => useApp.setState({ page, picking: null }),
  setLeftTab: (leftTab: LeftTab) => useApp.setState({ leftTab }),

  /** klavyenin kendi efekti: seç ya da ayarla. Renk seçici sürüklenirken çok sık çağrılır: arka uca en fazla
   *  ~16 kez/sn gider, değişiklikler birleşir, son değer kaybolmaz. */
  setHardware(changes: HardwareChanges) {
    useApp.setState((s) => ({ hardware: applyHardware(s.hardware, changes) }))
    hwPending = { ...(hwPending ?? {}), ...changes }
    if (hwTimer) return
    const flush = () => {
      if (hwPending === null) {
        hwTimer = 0
        return
      }
      const c = hwPending
      hwPending = null
      bridge.call('hardware.set', { changes: c }).then(
        (hardware) => {
          if (!hwTimer && hwPending === null) useApp.setState({ hardware })
        },
        (e) => {
          actions.toast(e)
          // reddedildi: arayüzdeki iyimser değişikliği geri al
          void bridge.call('hardware.get').then((hardware) => useApp.setState({ hardware }))
        },
      )
      hwTimer = window.setTimeout(flush, 60)
    }
    flush()
  },

  refreshHardware() {
    void bridge.call('hardware.refresh')
  },

  /** uygulama ayarları: arayüzde hemen, reddedilirse geri alınır */
  async setSettings(changes: SettingsChanges) {
    const before = useApp.getState().settings
    useApp.setState({ settings: { ...before, ...changes } })
    try {
      useApp.setState({ settings: await bridge.call('settings.set', { changes }) })
    } catch (e) {
      actions.toast(e)
      useApp.setState({ settings: await bridge.call('settings.get') })
    }
  },
  setHover: (hoverKey: string | null, hoverColor: string | null = null) => useApp.setState({ hoverKey, hoverColor }),
  setHoverColor: (hoverColor: string | null) => useApp.setState({ hoverColor }),

  async setPreset(id: string) {
    if (useApp.getState().picking) editor.stopPicking()
    useApp.setState((s) => ({ lighting: { ...s.lighting, preset: id, enabled: true } }))
    void editor.load(id)
    try {
      useApp.setState({ lighting: await bridge.call('lighting.setPreset', { id }) })
    } catch (e) {
      actions.toast(e)
    }
  },

  async setEnabled(enabled: boolean) {
    useApp.setState((s) => ({ lighting: { ...s.lighting, enabled } }))
    useApp.setState({ lighting: await bridge.call('lighting.setEnabled', { enabled }) })
  },

  /** sürüklerken çok sık çağrılır: arka uca en fazla ~16 kez/sn gider, son değer kaybolmaz */
  setBrightness(value: number) {
    useApp.setState((s) => ({ lighting: { ...s.lighting, brightness: value } }))
    brightnessPending = value
    if (brightnessTimer) return
    const flush = () => {
      if (brightnessPending === null) {
        brightnessTimer = 0
        return
      }
      const v = brightnessPending
      brightnessPending = null
      void bridge.call('lighting.setBrightness', { value: v })
      brightnessTimer = window.setTimeout(flush, 60)
    }
    flush()
  },

  /** kısa bilgi/hata notu (viewer'ın altında, birkaç saniye) */
  toast(msg: unknown) {
    const text = msg instanceof Error ? msg.message : String(msg)
    window.clearTimeout(toastTimer)
    useApp.setState({ toast: { id: Date.now(), text } })
    toastTimer = window.setTimeout(() => useApp.setState({ toast: null }), 4000)
  },
}

export async function boot(): Promise<void> {
  const [snap, raw] = await Promise.all([bridge.call('snapshot'), bridge.call('layout')])
  useApp.setState({
    version: snap.version,
    mock: bridge.mock,
    geom: toGeometry(raw),
    device: snap.device,
    link: snap.link,
    stream: snap.stream,
    lighting: snap.lighting,
    presets: snap.presets,
    catalog: snap.catalog,
    spacingHistory: [snap.link.spacingMs],
    lossHistory: [snap.link.lossPct],
    page: 'overview',
    hoverKey: null,
    hoverColor: null,
    editing: null,
    selectedLayer: null,
    picking: null,
    toast: null,
    hardware: snap.hardware,
    leftTab: 'scenes',
    settings: snap.settings,
  })
  bridge.on('settings', (settings) => useApp.setState({ settings }))
  if (!bridge.mock) void editor.load(snap.lighting.preset)
  // değiştirirken arka uçtan dönen ara durum seçiciyi geri çekmesin: yazma bitince son durum zaten gelir
  bridge.on('hardware', (hardware) => {
    if (!hwTimer && hwPending === null) useApp.setState({ hardware })
  })
  bridge.on('device', (device) => useApp.setState({ device }))
  bridge.on('link', (link) =>
    useApp.setState((s) => ({
      link,
      spacingHistory: push(s.spacingHistory, link.spacingMs),
      lossHistory: push(s.lossHistory, link.lossPct),
    })),
  )
  bridge.on('stream', (stream) => useApp.setState({ stream }))
  bridge.on('lighting', (lighting) => {
    // parlaklık sürüklenirken arka uçtan dönen eski değer göstergeyi geri çekmesin
    if (brightnessTimer) lighting = { ...lighting, brightness: useApp.getState().lighting.brightness }
    useApp.setState({ lighting })
    // etkin sahne başka yerden değişti (tepsi menüsü, sahne silindi): düzenlenen sahne de o olsun
    if (!bridge.mock && useApp.getState().editing?.id !== lighting.preset) void editor.load(lighting.preset)
  })
  bridge.on('scenes', (presets) => useApp.setState({ presets }))
}

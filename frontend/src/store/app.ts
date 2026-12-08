import { create } from 'zustand'
import { bridge } from '../bridge/api'
import type {
  Catalog,
  DeviceState,
  HardwareChanges,
  HardwareState,
  HwEffectSettings,
  KeymapChanges,
  KeymapState,
  LightingState,
  LinkState,
  Macro,
  MacroChanges,
  MacrosState,
  Preset,
  SceneSpec,
  SettingsChanges,
  SettingsState,
  StreamState,
} from '../bridge/types'
import { tx } from '../i18n'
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
  keymap: KeymapState
  macros: MacrosState
  /** Makrolar sayfasında açık makro */
  selectedMacro: string | null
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
// makro düzenleme: değişiklikler makro başına birleşir, kısa bir sessizlikten sonra kaydedilir
let macroTimer = 0
let macroSaving = 0
const macroPending = new Map<string, MacroChanges>()
const macroBusy = () => macroTimer !== 0 || macroSaving > 0 || macroPending.size > 0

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
  setPage(page: Page) {
    if (macroBusy()) void actions.flushMacros() // yarım kalan makro düzenlemesi kaybolmasın
    useApp.setState({ page, picking: null })
  },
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

  /** Kendi deseni: sahnenin şu anki görüntüsü tuş tuş klavyenin hafızasına (yazılım ışığı kapanır) */
  async saveHardwareKeys() {
    try {
      const hardware = await bridge.call('hardware.saveKeys')
      useApp.setState({ hardware })
    } catch (e) {
      actions.toast(e)
    }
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
  /** tuş atamaları: arayüzde hemen, reddedilirse geri alınır */
  async setKeymap(changes: KeymapChanges) {
    const before = useApp.getState().keymap
    useApp.setState({ keymap: { ...before, ...changes } })
    try {
      useApp.setState({ keymap: await bridge.call('keymap.set', { changes }) })
    } catch (e) {
      actions.toast(e)
      useApp.setState({ keymap: await bridge.call('keymap.get') })
    }
  },
  // ---- makrolar ----------------------------------------------------------------------------------------
  selectMacro: (selectedMacro: string | null) => useApp.setState({ selectedMacro }),

  /** makroyu düzenle: arayüzde hemen; arka uca 250 ms sessizlikten sonra birleşerek gider (yazarken her harfte değil) */
  editMacro(id: string, changes: MacroChanges) {
    useApp.setState((s) => ({
      macros: { ...s.macros, macros: s.macros.macros.map((m) => (m.id === id ? { ...m, ...changes, id } : m)) },
    }))
    macroPending.set(id, { ...(macroPending.get(id) ?? {}), ...changes })
    window.clearTimeout(macroTimer)
    macroTimer = window.setTimeout(() => void actions.flushMacros(), 250)
  },

  /** bekleyen makro değişikliklerini hemen kaydet (oynatmadan önce, sayfadan çıkarken) */
  async flushMacros() {
    window.clearTimeout(macroTimer)
    macroTimer = 0
    const batch = [...macroPending.entries()]
    macroPending.clear()
    macroSaving++
    try {
      for (const [id, changes] of batch) {
        try {
          await bridge.call('macros.save', { macro: { ...changes, id } })
        } catch (e) {
          actions.toast(e)
        }
      }
    } finally {
      macroSaving--
    }
    if (batch.length && !macroBusy()) useApp.setState({ macros: await bridge.call('macros.get') })
  },

  async createMacro(init: MacroChanges): Promise<Macro | null> {
    await actions.flushMacros()
    try {
      const m = await bridge.call('macros.save', { macro: init })
      useApp.setState((s) => ({
        macros: s.macros.macros.some((x) => x.id === m.id) ? s.macros : { ...s.macros, macros: [...s.macros.macros, m] },
        selectedMacro: m.id,
      }))
      return m
    } catch (e) {
      actions.toast(e)
      return null
    }
  },

  async deleteMacro(id: string) {
    macroPending.delete(id)
    try {
      const macros = await bridge.call('macros.delete', { id })
      useApp.setState((s) => ({
        macros,
        selectedMacro: s.selectedMacro === id ? (macros.macros[0]?.id ?? null) : s.selectedMacro,
      }))
    } catch (e) {
      actions.toast(e)
    }
  },

  /** "Dene": bir tur oynatır (öndeki pencereye, yani sayfadaki deneme alanına yazar) */
  async playMacro(id: string): Promise<boolean> {
    await actions.flushMacros()
    try {
      return await bridge.call('macros.play', { id })
    } catch (e) {
      actions.toast(e)
      return false
    }
  },

  stopMacros() {
    void bridge.call('macros.stop')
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
    // arka uç hataları Türkçe gelir: sözlükte varsa çevrilir
    const text = msg instanceof Error ? tx(msg.message) : String(msg)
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
    keymap: snap.keymap,
    macros: snap.macros,
    selectedMacro: snap.macros.macros[0]?.id ?? null,
  })
  bridge.on('settings', (settings) => useApp.setState({ settings }))
  bridge.on('keymap', (keymap) => useApp.setState({ keymap }))
  // düzenleme sürerken arka uçtan dönen eski liste yazılanı geri almasın; oynayan makrolar her zaman güncellenir
  bridge.on('macros', (macros) =>
    useApp.setState((s) => ({ macros: macroBusy() ? { ...macros, macros: s.macros.macros } : macros })),
  )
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

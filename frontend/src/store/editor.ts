/** Sahne düzenleme. Yerel durum anında değişir (sürgü akıcı kalır); arka uca kısılmış (katman başına ~20/sn) ve
 *  sıralı gider: bir yapı değişikliğinin (katman ekle/sil/taşı) sonucu, ondan önceki bütün ayar değişikliklerini içerir.
 *  Arka uç yankı göndermez; çağrının sonucu (temizlenmiş değer) arada yeni değişiklik yoksa gösterilir. */
import { bridge } from '../bridge/api'
import type { KeyGroup, LayerChanges, LayerSpec, SceneSpec } from '../bridge/types'
import { compactKeys, expandKeys } from '../lib/keys'
import { actions, useApp, type AppState } from './app'

const THROTTLE_MS = 50

let chain: Promise<unknown> = Promise.resolve()
function enqueue<T>(fn: () => Promise<T>): Promise<T> {
  const p = chain.then(fn, fn)
  chain = p.catch(() => undefined)
  return p
}

type Pending = { scene: string; layer: string; changes: LayerChanges; timer: number; last: number }
const pending = new Map<string, Pending>()
const versions = new Map<string, number>()
const keyOf = (scene: string, layer: string) => `${scene}/${layer}`
const isEmpty = (c: LayerChanges) => Object.keys(c).length === 0
const topId = (spec: SceneSpec) => spec.layers[spec.layers.length - 1]?.id ?? null

function merge(a: LayerChanges, b: LayerChanges): LayerChanges {
  const out: LayerChanges = { ...a, ...b }
  if (a.params || b.params) out.params = { ...a.params, ...b.params }
  return out
}

function patchLayer(l: LayerSpec, ch: LayerChanges): LayerSpec {
  const { params, ...rest } = ch
  return { ...l, ...rest, params: params ? { ...l.params, ...params } : l.params }
}

function withLayer(spec: SceneSpec, id: string, fn: (l: LayerSpec) => LayerSpec): SceneSpec {
  return { ...spec, layers: spec.layers.map((l) => (l.id === id ? fn(l) : l)) }
}

/** sunucudan gelen sahneye henüz gönderilmemiş yerel değişiklikleri yeniden uygula */
function withPending(spec: SceneSpec): SceneSpec {
  let out = spec
  for (const p of pending.values())
    if (p.scene === spec.id && !isEmpty(p.changes)) out = withLayer(out, p.layer, (l) => patchLayer(l, p.changes))
  return out
}

function fail(e: unknown) {
  actions.toast(e)
  const id = useApp.getState().editing?.id
  if (id) void load(id, true) // yerel durum sunucudan sapmış olabilir: tazele
}

function send(key: string): void {
  const p = pending.get(key)
  if (!p || isEmpty(p.changes)) return
  const { scene, layer } = p
  const changes = p.changes
  p.changes = {}
  p.last = performance.now()
  const sent = versions.get(key)
  enqueue(() => bridge.call('layer.update', { scene, layer, changes }))
    .then((fresh) => {
      const ed = useApp.getState().editing
      if (ed?.id === scene && versions.get(key) === sent) useApp.setState({ editing: withLayer(ed, layer, () => fresh) })
    })
    .catch(fail)
}

function schedule(key: string) {
  const p = pending.get(key)!
  if (p.timer) return
  const wait = Math.max(0, p.last + THROTTLE_MS - performance.now())
  p.timer = window.setTimeout(() => {
    p.timer = 0
    send(key)
  }, wait)
}

/** bekleyen ayar değişiklikleri hemen kuyruğa (yapı değişikliğinden önce) */
function flushPending() {
  for (const [key, p] of pending) {
    if (p.timer) {
      window.clearTimeout(p.timer)
      p.timer = 0
    }
    send(key)
  }
}

/** bir sahnenin bekleyen değişikliklerini at (sıfırlama): yoldakilerin sonucu da yok sayılır */
function dropPending(scene: string) {
  for (const [key, p] of pending) {
    if (p.scene !== scene) continue
    window.clearTimeout(p.timer)
    pending.delete(key)
    versions.set(key, (versions.get(key) ?? 0) + 1)
  }
}

async function structural(
  call: () => Promise<SceneSpec>,
  pick?: (before: SceneSpec, after: SceneSpec) => string | null,
): Promise<SceneSpec | null> {
  flushPending()
  const before = useApp.getState().editing
  try {
    const after = await enqueue(call)
    const st = useApp.getState()
    if (st.editing?.id !== after.id) return after
    const spec = withPending(after)
    let sel = pick && before ? pick(before, spec) : st.selectedLayer
    if (!spec.layers.some((l) => l.id === sel)) sel = topId(spec)
    const picking = st.picking && spec.layers.some((l) => l.id === st.picking!.layer) ? st.picking : null
    useApp.setState({ editing: spec, selectedLayer: sel, picking })
    return spec
  } catch (e) {
    fail(e)
    return null
  }
}

let loading: string | null = null

async function load(id: string, force = false): Promise<void> {
  if (!force && (loading === id || useApp.getState().editing?.id === id)) return
  loading = id
  try {
    const spec = await enqueue(() => bridge.call('scene.get', { id }))
    const st = useApp.getState()
    if (st.lighting.preset !== id) return // bu arada başka sahneye geçildi
    const same = st.editing?.id === id
    const sel = same && spec.layers.some((l) => l.id === st.selectedLayer) ? st.selectedLayer : topId(spec)
    const patch: Partial<AppState> = { editing: withPending(spec), selectedLayer: sel }
    if (!same) patch.picking = null
    useApp.setState(patch)
  } catch (e) {
    actions.toast(e)
  } finally {
    if (loading === id) loading = null
  }
}

const newLayerId = (before: SceneSpec, after: SceneSpec) => {
  const old = new Set(before.layers.map((l) => l.id))
  return after.layers.find((l) => !old.has(l.id))?.id ?? null
}

export const editor = {
  load,

  /** katmanın ayarlarını değiştir (sürüklerken her harekette çağrılabilir) */
  update(layer: string, ch: LayerChanges) {
    const ed = useApp.getState().editing
    if (!ed) return
    useApp.setState({ editing: withLayer(ed, layer, (l) => patchLayer(l, ch)) })
    const key = keyOf(ed.id, layer)
    versions.set(key, (versions.get(key) ?? 0) + 1)
    let p = pending.get(key)
    if (!p) pending.set(key, (p = { scene: ed.id, layer, changes: {}, timer: 0, last: 0 }))
    p.changes = merge(p.changes, ch)
    schedule(key)
  },

  select(layer: string | null) {
    if (useApp.getState().picking) editor.stopPicking()
    useApp.setState({ selectedLayer: layer })
  },

  /** seçili katmanın üstüne yeni katman */
  async addLayer(type: string) {
    const { editing, selectedLayer } = useApp.getState()
    if (!editing) return
    if (useApp.getState().picking) editor.stopPicking()
    const i = editing.layers.findIndex((l) => l.id === selectedLayer)
    const index = i >= 0 ? i + 1 : editing.layers.length
    await structural(() => bridge.call('layer.add', { scene: editing.id, type, index }), newLayerId)
  },

  async removeLayer(id: string) {
    const { editing } = useApp.getState()
    if (!editing) return
    const i = editing.layers.findIndex((l) => l.id === id)
    await structural(
      () => bridge.call('layer.remove', { scene: editing.id, layer: id }),
      (_, after) => after.layers[Math.max(0, Math.min(i - 1, after.layers.length - 1))]?.id ?? null,
    )
  },

  async duplicateLayer(id: string) {
    const { editing } = useApp.getState()
    if (!editing) return
    await structural(() => bridge.call('layer.duplicate', { scene: editing.id, layer: id }), newLayerId)
  },

  /** index: alttan üste sıra */
  async moveLayer(id: string, index: number) {
    const { editing } = useApp.getState()
    if (!editing) return
    const layers = editing.layers.slice()
    const from = layers.findIndex((l) => l.id === id)
    if (from < 0 || from === index) return
    const [moved] = layers.splice(from, 1)
    layers.splice(index, 0, moved)
    useApp.setState({ editing: { ...editing, layers } }) // sürükleme bırakılınca yerinde kalsın
    await structural(() => bridge.call('layer.move', { scene: editing.id, layer: id, index }))
  },

  async createScene(from?: string) {
    flushPending()
    if (useApp.getState().picking) editor.stopPicking()
    try {
      const spec = await enqueue(() => bridge.call('scene.create', from ? { from } : {}))
      useApp.setState((s) => ({
        lighting: { ...s.lighting, preset: spec.id, enabled: true },
        editing: spec,
        selectedLayer: topId(spec),
        picking: null,
      }))
      return spec
    } catch (e) {
      actions.toast(e)
      return null
    }
  },

  async renameScene(id: string, name: string) {
    const clean = name.trim()
    if (!clean) return
    // yerelde hemen: liste beklemesin
    useApp.setState((s) => ({
      presets: s.presets.map((p) => (p.id === id ? { ...p, name: clean } : p)),
      editing: s.editing?.id === id ? { ...s.editing, name: clean } : s.editing,
    }))
    try {
      const spec = await enqueue(() => bridge.call('scene.rename', { id, name: clean }))
      useApp.setState((s) => ({
        presets: s.presets.map((p) => (p.id === id ? { ...p, name: spec.name, modified: spec.modified } : p)),
        editing: s.editing?.id === id ? { ...s.editing, name: spec.name, modified: spec.modified } : s.editing,
      }))
    } catch (e) {
      fail(e)
    }
  },

  async deleteScene(id: string) {
    flushPending()
    try {
      const { active } = await enqueue(() => bridge.call('scene.delete', { id }))
      useApp.setState((s) => ({ presets: s.presets.filter((p) => p.id !== id) }))
      if (useApp.getState().editing?.id === id) {
        useApp.setState((s) => ({ lighting: { ...s.lighting, preset: active }, picking: null }))
        await load(active, true)
      }
    } catch (e) {
      actions.toast(e)
    }
  },

  /** hazır sahneyi uygulamayla gelen haline döndür */
  async resetScene(id: string) {
    dropPending(id)
    try {
      const spec = await enqueue(() => bridge.call('scene.reset', { id }))
      const st = useApp.getState()
      useApp.setState({ presets: st.presets.map((p) => (p.id === id ? { ...p, name: spec.name, modified: false } : p)) })
      if (st.editing?.id === id) {
        const sel = spec.layers.some((l) => l.id === st.selectedLayer) ? st.selectedLayer : topId(spec)
        useApp.setState({ editing: spec, selectedLayer: sel, picking: null })
      }
    } catch (e) {
      actions.toast(e)
    }
  },

  // ---- klavyede tuş seçimi --------------------------------------------------------------------------

  /** group: "Tuş grupları" efektinde grubun sırası; null = katmanın kendi tuşları */
  startPicking(layer: string, group: number | null = null) {
    const { editing, geom, picking } = useApp.getState()
    const l = editing?.layers.find((x) => x.id === layer)
    if (!l) return
    if (picking) editor.stopPicking()
    // grup adı tuş listesine açılır: seçim tuş tuş düzenlenecek
    if (group === null && !Array.isArray(l.keys)) editor.update(layer, { keys: expandKeys(l.keys, geom) })
    useApp.setState({ picking: { layer, group }, selectedLayer: layer })
  },

  /** seçimin şimdiki tuşları */
  pickedKeys(): string[] {
    const { picking, editing, geom } = useApp.getState()
    const l = picking && editing?.layers.find((x) => x.id === picking.layer)
    if (!picking || !l) return []
    if (picking.group === null) return expandKeys(l.keys, geom)
    return (l.params.groups as KeyGroup[] | undefined)?.[picking.group]?.keys ?? []
  },

  setPicked(ids: string[]) {
    const { picking, editing, geom } = useApp.getState()
    const l = picking && editing?.layers.find((x) => x.id === picking.layer)
    if (!picking || !l) return
    const ordered = expandKeys(ids, geom)
    if (picking.group === null) editor.update(l.id, { keys: ordered })
    else {
      const groups = (l.params.groups as KeyGroup[]).map((g, i) => (i === picking.group ? { ...g, keys: ordered } : g))
      editor.update(l.id, { params: { groups } })
    }
  },

  stopPicking() {
    const { picking, editing, geom } = useApp.getState()
    useApp.setState({ picking: null })
    if (!picking || picking.group !== null || !editing) return
    // tuş listesi bir grubun tam karşılığıysa grup adıyla sakla (Harfler, WASD…)
    const l = editing.layers.find((x) => x.id === picking.layer)
    if (l && Array.isArray(l.keys)) {
      const compact = compactKeys(l.keys, geom)
      if (JSON.stringify(compact) !== JSON.stringify(l.keys)) editor.update(l.id, { keys: compact })
    }
  },
}

/** Sahne çizici: Python motorundaki katmanların (aula87/lighting/layers) tarayıcıdaki kaba karşılığı.
 *  Sadece sahte arka uç kullanıyor (arayüzü Python olmadan açmak için); gerçek uygulamada kareler Python'dan gelir.
 *  Temel efektler (düz, dalga, gradyan, nefes, yıldız, tuş grupları) çizilir; diğerleri renklerinden durağan bir
 *  gradyan olarak görünür. */
import type { LayerInfo } from '../bridge/types'
import type { Geometry } from './geometry'

export type LayerSpec = {
  id?: string
  type: string
  name?: string
  params?: Record<string, unknown>
  keys?: string | string[] | null
  opacity?: number
  blend?: string
  enabled?: boolean
}
export type SceneSpec = { id: string; name: string; hint: string; layers: LayerSpec[] }

type Ctx = { n: number; x: Float32Array; y: Float32Array; index: Map<string, number>; groups: Record<string, string[]> }
type Out = { rgb: Float32Array; a: Float32Array }
type LayerFn = (t: number) => Out

export const TYPE_NAMES: Record<string, string> = {
  solid: 'Düz renk',
  wave: 'Dalga',
  gradient: 'Gradyan',
  twinkle: 'Yıldızlar',
  breathing: 'Nefes',
  groupColors: 'Tuş grupları',
}

const GROUP_NAMES: Record<string, string> = {
  all: 'Tümü',
  letters: 'Harfler',
  numbers: 'Rakamlar',
  frow: 'F sırası',
  nav: 'Gezinme',
  arrows: 'Oklar',
  mods: 'Değiştiriciler',
  wasd: 'WASD',
}

export function makeCtx(geom: Geometry, groups: Record<string, string[]>): Ctx {
  const n = geom.keys.length
  const x = new Float32Array(n)
  const y = new Float32Array(n)
  geom.keys.forEach((k, i) => {
    x[i] = (k.x + k.w / 2) / geom.width
    y[i] = (k.y + k.h / 2) / geom.width // en-boy oranı korunur (Python: ctx.y = cy * aspect)
  })
  return { n, x, y, index: new Map(geom.keys.map((k, i) => [k.id, i])), groups }
}

// ---- renk: OKLab'de karıştırma (Python Ramp ile aynı fikir) ------------------------------------------
const lin = (c: number) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
const gam = (c: number) => (c <= 0.0031308 ? 12.92 * c : 1.055 * Math.max(c, 0) ** (1 / 2.4) - 0.055)
type V3 = [number, number, number]

function hexf(hex: string): V3 {
  const h = hex.replace('#', '')
  return [parseInt(h.slice(0, 2), 16) / 255, parseInt(h.slice(2, 4), 16) / 255, parseInt(h.slice(4, 6), 16) / 255]
}

function toLab([r, g, b]: V3): V3 {
  const R = lin(r), G = lin(g), B = lin(b)
  const l = Math.cbrt(0.4122214708 * R + 0.5363325363 * G + 0.0514459929 * B)
  const m = Math.cbrt(0.2119034982 * R + 0.6806995451 * G + 0.1073969566 * B)
  const s = Math.cbrt(0.0883024619 * R + 0.2817188376 * G + 0.6299787005 * B)
  return [
    0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
  ]
}

function fromLab([L, A, B]: V3): V3 {
  const l = (L + 0.3963377774 * A + 0.2158037573 * B) ** 3
  const m = (L - 0.1055613458 * A - 0.0638541728 * B) ** 3
  const s = (L - 0.0894841775 * A - 1.291485548 * B) ** 3
  const c = (v: number) => Math.min(1, Math.max(0, gam(v)))
  return [
    c(4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s),
    c(-1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s),
    c(-0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s),
  ]
}

/** eşit aralıklı renklerden OKLab rampası, u: 0..1 */
function ramp(colors: string[]) {
  const labs = colors.map((c) => toLab(hexf(c)))
  return (u: number): V3 => {
    if (labs.length === 1) return fromLab(labs[0])
    const f = Math.min(1, Math.max(0, u)) * (labs.length - 1)
    const i = Math.min(labs.length - 2, Math.floor(f))
    const t = f - i
    const a = labs[i], b = labs[i + 1]
    return fromLab([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t])
  }
}

const mirror = (s: number) => {
  const m = ((s % 1) + 1) % 1
  return 1 - Math.abs(1 - 2 * m)
}

// ---- katmanlar ----------------------------------------------------------------------------------
function maskOf(ctx: Ctx, keys: LayerSpec['keys']): Float32Array {
  const m = new Float32Array(ctx.n)
  if (keys === undefined || keys === null || keys === 'all') return m.fill(1)
  for (const item of typeof keys === 'string' ? [keys] : keys) {
    for (const id of ctx.groups[item] ?? [item]) {
      const i = ctx.index.get(id)
      if (i !== undefined) m[i] = 1
    }
  }
  return m
}

const num = (v: unknown, d: number) => (typeof v === 'number' && Number.isFinite(v) ? v : d)
const list = (v: unknown, d: string[]) => (Array.isArray(v) && v.length && v.every((c) => typeof c === 'string') ? (v as string[]) : d)

function makeLayer(ctx: Ctx, spec: LayerSpec): LayerFn {
  const n = ctx.n
  const P = spec.params ?? {}
  const opacity = spec.opacity ?? 1
  const mask = maskOf(ctx, spec.keys)
  const rgb = new Float32Array(n * 3)
  const a = new Float32Array(n)
  const fill = (c: V3, i: number) => {
    rgb[i * 3] = c[0]
    rgb[i * 3 + 1] = c[1]
    rgb[i * 3 + 2] = c[2]
  }
  const proj = (deg: number) => {
    const ang = (deg * Math.PI) / 180
    return Array.from({ length: n }, (_, i) => ctx.x[i] * Math.cos(ang) + ctx.y[i] * Math.sin(ang))
  }

  switch (spec.type) {
    case 'solid': {
      const c = hexf(typeof P.color === 'string' ? P.color : '#FFFFFF')
      for (let i = 0; i < n; i++) (fill(c, i), (a[i] = mask[i] * opacity))
      return () => ({ rgb, a })
    }
    case 'groupColors': {
      const groups = (Array.isArray(P.groups) ? P.groups : []) as { keys: string[]; color: string }[]
      for (const g of groups) {
        const c = hexf(g.color)
        for (const id of g.keys) {
          for (const k of ctx.groups[id] ?? [id]) {
            const i = ctx.index.get(k)
            if (i !== undefined) (fill(c, i), (a[i] = mask[i] * opacity))
          }
        }
      }
      return () => ({ rgb, a })
    }
    case 'wave': {
      const sample = ramp(list(P.colors, ['#0072B2', '#E69F00']))
      const p = proj(num(P.angle, 0))
      const size = num(P.size, 0.6)
      const speed = num(P.speed, 1)
      return (t) => {
        const phase = 0.5 * speed * t // 1×: saniyede yarım dalga boyu
        for (let i = 0; i < n; i++) {
          fill(sample(0.5 + 0.5 * Math.sin(2 * Math.PI * (p[i] / size - phase))), i)
          a[i] = mask[i] * opacity
        }
        return { rgb, a }
      }
    }
    case 'gradient': {
      const sample = ramp(list(P.colors, ['#0072B2', '#E69F00']))
      const p = proj(num(P.angle, 0))
      const lo = Math.min(...p), hi = Math.max(...p)
      const speed = num(P.speed, 0)
      return (t) => {
        for (let i = 0; i < n; i++) {
          let u = (p[i] - lo) / Math.max(hi - lo, 1e-6)
          if (speed) u = mirror(u / 2 + 0.25 * speed * t)
          fill(sample(u), i)
          a[i] = mask[i] * opacity
        }
        return { rgb, a }
      }
    }
    case 'breathing': {
      const colors = list(P.colors, ['#56B4E9']).map(hexf)
      const period = Math.max(0.1, num(P.period, 3))
      const min = num(P.min, 0.05)
      return (t) => {
        const c = colors[Math.floor(t / period) % colors.length]
        const level = min + (1 - min) * Math.sin((Math.PI * (t % period)) / period) ** 2
        for (let i = 0; i < n; i++) (fill([c[0] * level, c[1] * level, c[2] * level], i), (a[i] = mask[i] * opacity))
        return { rgb, a }
      }
    }
    case 'twinkle': {
      const colors = list(P.colors, ['#FFFFFF']).map(hexf)
      const fade = Math.max(0.05, num(P.fade, 1.4))
      // yıldız sayısı -> boştaki tuşun saniyede yanma olasılığı (yanık oranı f = d / (1 + d), d = olasılık × süre)
      let lit = 0
      for (let i = 0; i < n; i++) lit += mask[i] > 0 ? 1 : 0
      const f = Math.min(0.95, num(P.count, 15) / Math.max(1, lit))
      const rate = f / (1 - f) / fade
      const start = new Float64Array(n).fill(-1e9)
      const col = new Uint8Array(n)
      let last: number | null = null
      return (t) => {
        const dt = last === null ? 0 : Math.max(0, t - last)
        last = t
        for (let i = 0; i < n; i++) {
          if (t - start[i] > fade && mask[i] && Math.random() < rate * dt) {
            start[i] = t
            col[i] = Math.floor(Math.random() * colors.length)
          }
          const ph = Math.min(1, Math.max(0, (t - start[i]) / fade))
          fill(colors[col[i]], i)
          a[i] = mask[i] * (ph < 1 ? Math.sin(Math.PI * ph) ** 2 : 0) * opacity
        }
        return { rgb, a }
      }
    }
    default: {
      // bilinmeyen efekt: renklerinden soldan sağa durağan gradyan
      const colors = layerColors(spec)
      const sample = ramp(colors)
      for (let i = 0; i < n; i++) (fill(sample(ctx.x[i]), i), (a[i] = mask[i] * opacity))
      return () => ({ rgb, a })
    }
  }
}

export class SceneRenderer {
  private layers: { fn: LayerFn; blend: string }[]
  private out: Float32Array
  private u8: Uint8Array

  constructor(private ctx: Ctx, spec: SceneSpec) {
    this.layers = spec.layers
      .filter((l) => l.enabled !== false)
      .map((l) => ({ fn: makeLayer(ctx, l), blend: l.blend ?? 'normal' }))
    this.out = new Float32Array(ctx.n * 3)
    this.u8 = new Uint8Array(ctx.n * 3)
  }

  render(t: number, brightness = 1): Uint8Array {
    const { n } = this.ctx
    const out = this.out.fill(0)
    for (const { fn, blend } of this.layers) {
      const { rgb, a } = fn(t)
      for (let i = 0; i < n; i++) {
        for (let c = 0; c < 3; c++) {
          const j = i * 3 + c
          if (blend === 'add') out[j] += rgb[j] * a[i]
          else if (blend === 'max') out[j] = Math.max(out[j], rgb[j] * a[i])
          else if (blend === 'multiply') out[j] *= 1 - a[i] + rgb[j] * a[i]
          else out[j] = out[j] * (1 - a[i]) + rgb[j] * a[i]
        }
      }
    }
    for (let i = 0; i < n; i++) {
      let m = 0
      for (let c = 0; c < 3; c++) {
        const v = Math.round(Math.min(1, Math.max(0, out[i * 3 + c] * brightness)) * 255)
        this.u8[i * 3 + c] = v
        m = Math.max(m, v)
      }
      if (m < 3) this.u8.fill(0, i * 3, i * 3 + 3) // Python: BLACK_CUTOFF
    }
    return this.u8
  }
}

export function layerColors(spec: LayerSpec): string[] {
  const P = spec.params ?? {}
  const out: string[] = []
  if (typeof P.color === 'string') out.push(P.color)
  if (typeof P.color2 === 'string') out.push(P.color2)
  if (Array.isArray(P.colors)) out.push(...(P.colors as string[]))
  if (Array.isArray(P.groups)) out.push(...(P.groups as { color: string }[]).map((g) => g.color))
  return out.length ? out : ['#FFFFFF']
}

export function layerKeys(spec: LayerSpec): string {
  if (spec.type === 'groupColors') return `${((spec.params?.groups as unknown[]) ?? []).length} grup`
  if (typeof spec.keys === 'string') return GROUP_NAMES[spec.keys] ?? spec.keys
  if (Array.isArray(spec.keys)) return `${spec.keys.length} tuş`
  return 'Tümü'
}

/** Katmanlar paneli için: üstteki katman önce (kurgu programlarındaki iz sırası gibi). */
export function describeLayers(spec: SceneSpec): LayerInfo[] {
  return spec.layers
    .map((l, i) => ({
      id: l.id ?? `l${i + 1}`,
      type: l.type,
      name: l.name || TYPE_NAMES[l.type] || l.type,
      blend: l.blend ?? 'normal',
      opacity: l.opacity ?? 1,
      enabled: l.enabled !== false,
      colors: layerColors(l),
      keys: layerKeys(l),
    }))
    .reverse()
}

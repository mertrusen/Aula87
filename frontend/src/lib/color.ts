export type RGB = [number, number, number]

export function hexToRgb(hex: string): RGB {
  const h = hex.replace('#', '')
  return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)]
}

export function rgbToHex([r, g, b]: RGB): string {
  return '#' + [r, g, b].map((v) => Math.round(Math.max(0, Math.min(255, v))).toString(16).padStart(2, '0')).join('')
}

/** "RRGGBBRRGGBB…" -> Uint8Array [r,g,b,r,g,b…] */
export function parseFrame(hex: string): Uint8Array {
  const n = hex.length >> 1
  const out = new Uint8Array(n)
  for (let i = 0; i < n; i++) out[i] = parseInt(hex.substr(i * 2, 2), 16)
  return out
}

export function frameToHex(buf: Uint8Array): string {
  let s = ''
  for (let i = 0; i < buf.length; i++) s += buf[i].toString(16).padStart(2, '0')
  return s
}

export function mix(a: RGB, b: RGB, t: number): RGB {
  return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t]
}

/** LED rengini ekranda okunur hale getirir: LED'ler düşük değerde bile parlak görünür, ekranda karanlık kalır.
 *  En parlak kanalı yukarı çeker, tonu korur. */
export function ledToScreen(r: number, g: number, b: number): RGB {
  const m = Math.max(r, g, b)
  if (m === 0) return [0, 0, 0]
  const target = 70 + 185 * Math.pow(m / 255, 0.55)
  const k = target / m
  return [r * k, g * k, b * k]
}

export const css = ([r, g, b]: RGB, a = 1) =>
  a >= 1 ? `rgb(${r | 0} ${g | 0} ${b | 0})` : `rgb(${r | 0} ${g | 0} ${b | 0} / ${a})`

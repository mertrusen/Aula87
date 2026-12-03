import type { RawLayout } from '../bridge/types'

export type KeyGeom = {
  id: string
  label: string
  led: number
  vk: number
  /** kare renklerindeki sırası (layout.keys sırası) */
  index: number
  x: number
  y: number
  w: number
  h: number
}

export type Geometry = {
  model: string
  keys: KeyGeom[]
  byId: Map<string, KeyGeom>
  /** hazır tuş grupları (harfler, F sırası, WASD…): grup adı -> tuş kimlikleri */
  groups: Record<string, string[]>
  /** birim cinsinden genişlik / yükseklik (F87: 18,25 x 6,25) */
  width: number
  height: number
}

export function toGeometry(raw: RawLayout): Geometry {
  const keys = raw.keys.map((k, index) => ({
    id: k.id,
    label: k.label,
    led: k.led,
    vk: k.vk,
    index,
    x: k.u[0],
    y: k.u[1],
    w: k.u[2],
    h: k.u[3],
  }))
  return {
    model: raw.model,
    keys,
    byId: new Map(keys.map((k) => [k.id, k])),
    groups: raw.groups,
    width: Math.max(...keys.map((k) => k.x + k.w)),
    height: Math.max(...keys.map((k) => k.y + k.h)),
  }
}

/** Tuş adları: arayüzde gösterilecek okunur ad (ipucu ve Inspector için). */
const NAMES: Record<string, string> = {
  Escape: 'Esc',
  Backspace: 'Geri sil',
  Tab: 'Sekme',
  CapsLock: 'Büyük harf kilidi',
  Enter: 'Enter',
  ShiftLeft: 'Sol Shift',
  ShiftRight: 'Sağ Shift',
  ControlLeft: 'Sol Ctrl',
  ControlRight: 'Sağ Ctrl',
  AltLeft: 'Sol Alt',
  AltRight: 'Sağ Alt (AltGr)',
  MetaLeft: 'Windows',
  ContextMenu: 'Menü',
  Fn: 'Fn',
  Space: 'Boşluk',
  PrintScreen: 'Ekran görüntüsü',
  ScrollLock: 'Scroll Lock',
  Pause: 'Pause',
  Insert: 'Insert',
  Delete: 'Delete',
  Home: 'Home',
  End: 'End',
  PageUp: 'Page Up',
  PageDown: 'Page Down',
  ArrowUp: 'Yukarı ok',
  ArrowDown: 'Aşağı ok',
  ArrowLeft: 'Sol ok',
  ArrowRight: 'Sağ ok',
}

export function keyName(k: KeyGeom): string {
  return NAMES[k.id] ?? k.label
}

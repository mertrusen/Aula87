import type { RawLayout } from '../bridge/types'
import { t, tk } from '../i18n'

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
  Backspace: tk('Geri sil'),
  Tab: tk('Sekme'),
  CapsLock: tk('Büyük harf kilidi'),
  Enter: 'Enter',
  ShiftLeft: tk('Sol Shift'),
  ShiftRight: tk('Sağ Shift'),
  ControlLeft: tk('Sol Ctrl'),
  ControlRight: tk('Sağ Ctrl'),
  AltLeft: tk('Sol Alt'),
  AltRight: tk('Sağ Alt (AltGr)'),
  MetaLeft: 'Windows',
  ContextMenu: tk('Menü'),
  Fn: 'Fn',
  Space: tk('Boşluk'),
  PrintScreen: tk('Ekran görüntüsü'),
  ScrollLock: 'Scroll Lock',
  Pause: 'Pause',
  Insert: 'Insert',
  Delete: 'Delete',
  Home: 'Home',
  End: 'End',
  PageUp: 'Page Up',
  PageDown: 'Page Down',
  ArrowUp: tk('Yukarı ok'),
  ArrowDown: tk('Aşağı ok'),
  ArrowLeft: tk('Sol ok'),
  ArrowRight: tk('Sağ ok'),
}

export function keyName(k: KeyGeom): string {
  return NAMES[k.id] ? t(NAMES[k.id]) : k.label
}

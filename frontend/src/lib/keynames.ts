/** Tuş atama ve makrolarda tuş adları: klavyedeki tuşlar o anki baskıyla, klavyede olmayan hedefler (numpad,
 *  F13–F24, medya) sabit tabloyla, makro hedefleri ("macro:<id>") makronun adıyla. */
import type { Macro } from '../bridge/types'
import { t, tk } from '../i18n'
import type { Geometry, KeyGeom } from './geometry'
import { legendFor, type LegendSet } from './legends'

export const MACRO = 'macro:'

export type Target = { id: string; label: string; short?: string }

/** klavyede olmayan hedefler; label çevrilir (tk), short tuşun üstüne sığan kısa ad */
export const VIRTUAL_GROUPS: { title: string; items: Target[] }[] = [
  {
    title: tk('Numpad'),
    items: [
      ...Array.from({ length: 10 }, (_, i) => ({ id: `Numpad${i}`, label: `Num ${i}` })),
      { id: 'NumpadDecimal', label: 'Num .' },
      { id: 'NumpadAdd', label: 'Num +' },
      { id: 'NumpadSubtract', label: 'Num −' },
      { id: 'NumpadMultiply', label: 'Num ×' },
      { id: 'NumpadDivide', label: 'Num ÷' },
      { id: 'NumpadEnter', label: 'Num Enter', short: 'N.Ent' },
    ],
  },
  {
    title: tk('Ek işlev tuşları (F13–F24)'),
    items: Array.from({ length: 12 }, (_, i) => ({ id: `F${i + 13}`, label: `F${i + 13}` })),
  },
  {
    title: tk('Medya'),
    items: [
      { id: 'MediaPlayPause', label: tk('Oynat / Duraklat'), short: '⏯' },
      { id: 'MediaTrackNext', label: tk('Sonraki parça'), short: '⏭' },
      { id: 'MediaTrackPrevious', label: tk('Önceki parça'), short: '⏮' },
      { id: 'MediaStop', label: tk('Durdur'), short: '⏹' },
      { id: 'AudioVolumeUp', label: tk('Sesi aç'), short: tk('Ses +') },
      { id: 'AudioVolumeDown', label: tk('Sesi kıs'), short: tk('Ses −') },
      { id: 'AudioVolumeMute', label: tk('Sessiz') },
    ],
  },
]
export const VIRTUAL = new Map(VIRTUAL_GROUPS.flatMap((g) => g.items.map((it) => [it.id, it] as const)))
/** adı çevrilen hedefler (medya) */
export const TRANSLATED = new Set(VIRTUAL_GROUPS[2].items.map((it) => it.id))

/** klavyenin içinde işlenir, bilgisayara hiç gelmez: atanamaz, makroya giremez */
export const LOCKED = new Set(['Fn'])

const ARROW_NAMES: Record<string, string> = { ArrowUp: '↑', ArrowDown: '↓', ArrowLeft: '←', ArrowRight: '→' }

/** fiziksel tuşun o anki baskıdaki adı */
export function keyName(k: KeyGeom, set: LegendSet): string {
  if (k.id in ARROW_NAMES) return ARROW_NAMES[k.id]
  if (k.id === 'Space') return t('Boşluk')
  return legendFor(set, k.id, k.label).main || k.id
}

/** herhangi bir tuş kimliğinin adı (klavyedeki ya da sanal) */
export function anyKeyName(id: string, geom: Geometry, set: LegendSet, short = false): string {
  const v = VIRTUAL.get(id)
  if (v) {
    const s = short && v.short ? v.short : v.label
    return TRANSLATED.has(id) ? t(s) : s
  }
  const k = geom.byId.get(id)
  return k ? keyName(k, set) : id
}

/** atama hedefinin adı: "" kapalı, makro, tuş */
export function targetName(id: string, geom: Geometry, set: LegendSet, macros: Macro[], short = false): string {
  if (id === '') return t('Kapalı')
  if (id.startsWith(MACRO)) {
    const m = macros.find((x) => x.id === id.slice(MACRO.length))
    const name = m ? m.name : t('Silinmiş makro')
    return short && name.length > 8 ? `${name.slice(0, 7)}…` : name
  }
  return anyKeyName(id, geom, set, short)
}

/** makroya giren tuş olabilir mi (klavyedeki tuşlar Fn hariç + sanal hedefler; arka uç da denetler) */
export function isMacroKey(id: string, geom: Geometry): boolean {
  return (geom.byId.has(id) && !LOCKED.has(id)) || VIRTUAL.has(id)
}

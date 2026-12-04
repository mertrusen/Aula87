/** Katman tuş seçimi: grup adları, tuş listeleri ve ikisinin karışımı arasında çeviri. */
import type { KeySel } from '../bridge/types'
import { t, tk } from '../i18n'
import { keyName, type Geometry } from './geometry'

// yazısız tuşlar için kısa ad (liste özetinde)
const SHORT: Record<string, string> = { Space: tk('Boşluk'), ArrowUp: '↑', ArrowDown: '↓', ArrowLeft: '←', ArrowRight: '→' }

/** Tuş listesinin kısa özeti: "J K L", uzunsa "Q W E R T +21". */
export function keysSummary(ids: string[], geom: Geometry, max = 5): string {
  const short = (id: string) => {
    const k = geom.byId.get(id)
    return SHORT[id] ? t(SHORT[id]) : k ? k.label || keyName(k) : id
  }
  const head = ids.slice(0, max).map(short).join(' ')
  return ids.length > max ? `${head} +${ids.length - max}` : head
}

/** Tuş listesi uzun adlarla, ipucu için: "J, K, L". */
export function keysTitle(ids: string[], geom: Geometry): string {
  return ids
    .map((id) => {
      const k = geom.byId.get(id)
      return k ? keyName(k) : id
    })
    .join(', ')
}

/** Seçimi tuş kimliklerine açar (klavye sırasıyla, tekrarsız). */
export function expandKeys(sel: KeySel, geom: Geometry): string[] {
  if (sel === null || sel === 'all') return geom.keys.map((k) => k.id)
  const items = typeof sel === 'string' ? [sel] : sel
  const want = new Set<string>()
  for (const it of items) {
    const g = geom.groups[it]
    if (g) g.forEach((id) => want.add(id))
    else if (geom.byId.has(it)) want.add(it)
  }
  return geom.keys.filter((k) => want.has(k.id)).map((k) => k.id)
}

/** Tuş listesini en kısa haliyle yazar: hepsi -> null, bir grubun tam karşılığı -> grup adı. */
export function compactKeys(ids: string[], geom: Geometry): KeySel {
  const set = new Set(ids)
  if (set.size === geom.keys.length) return null
  for (const [name, members] of Object.entries(geom.groups)) {
    if (name === 'all') continue
    if (members.length === set.size && members.every((id) => set.has(id))) return name
  }
  return geom.keys.filter((k) => set.has(k.id)).map((k) => k.id)
}

/** Seçili grup çipi: null = "Tümü", grup adı, ya da "custom" (elle seçilmiş liste). */
export function selectionKind(sel: KeySel, geom: Geometry): string {
  if (sel === null || sel === 'all') return 'all'
  if (typeof sel === 'string' && geom.groups[sel]) return sel
  return 'custom'
}

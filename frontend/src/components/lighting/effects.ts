/** Efekt kataloğu yardımcıları: kategori simgeleri, katman adı, önizleme önbelleği. */
import {
  CursorClickIcon,
  HeartbeatIcon,
  LeafIcon,
  SparkleIcon,
  SquareIcon,
  WaveformIcon,
  WaveSineIcon,
  type Icon,
} from '@phosphor-icons/react'
import { useMemo } from 'react'
import { bridge } from '../../bridge/api'
import type { EffectSchema, LayerSpec, Preview } from '../../bridge/types'
import { tx } from '../../i18n'
import { useApp } from '../../store/app'

export const CATEGORY_ICON: Record<string, Icon> = {
  temel: SquareIcon,
  hareket: WaveSineIcon,
  nabiz: HeartbeatIcon,
  doga: LeafIcon,
  parilti: SparkleIcon,
  tepki: CursorClickIcon,
  ses: WaveformIcon,
}

export function useEffects(): Map<string, EffectSchema> {
  const effects = useApp((s) => s.catalog.effects)
  return useMemo(() => new Map(effects.map((e) => [e.type, e])), [effects])
}

export function layerTitle(l: LayerSpec, e: EffectSchema | undefined): string {
  return l.name || tx(e?.name) || l.type
}

/** Katmanın renkleri (şemadaki renk ve palet ayarları, grupların renkleri): katman şeridi için */
export function layerColors(l: LayerSpec, e: EffectSchema | undefined): string[] {
  const out: string[] = []
  for (const p of e?.params ?? []) {
    const v = l.params[p.key]
    if (p.kind === 'color' && typeof v === 'string') out.push(v)
    else if (p.kind === 'palette' && Array.isArray(v)) out.push(...(v as string[]))
    else if (p.kind === 'groups' && Array.isArray(v)) out.push(...(v as { color: string }[]).map((g) => g.color))
  }
  return out.length ? out : ['#FFFFFF']
}

const previews = new Map<string, Promise<Preview>>()

/** Efektin varsayılan ayarlarla 3 sn'lik önizlemesi (bir kez istenir) */
export function loadPreview(type: string): Promise<Preview> {
  let p = previews.get(type)
  if (!p) {
    p = bridge.call('effects.preview', { type, seconds: 3, fps: 15 })
    p.catch(() => previews.delete(type))
    previews.set(type, p)
  }
  return p
}

let posters: Promise<Record<string, string>> | null = null

export function loadPosters(): Promise<Record<string, string>> {
  if (!posters) {
    posters = bridge.call('effects.posters')
    posters.catch(() => (posters = null))
  }
  return posters
}

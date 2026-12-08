import { CaretLeftIcon, CaretRightIcon, EyeIcon, EyeSlashIcon, LockSimpleOpenIcon } from '@phosphor-icons/react'
import { Tabs } from 'radix-ui'
import { useCallback, useEffect, useRef, useState } from 'react'
import type { LayerInfo, Preset } from '../bridge/types'
import { t, tk, tx, txKeys } from '../i18n'
import { pct } from '../lib/format'
import { actions, useApp } from '../store/app'
import { MiniBoard } from './KeyboardView'

const BLEND: Record<string, string> = { normal: tk('Üstüne'), add: tk('Ekle'), max: tk('Parlak'), multiply: tk('Karart') }

function PresetTile({ p, n, active }: { p: Preset; n: number; active: boolean }) {
  const geom = useApp((s) => s.geom)
  return (
    <button
      onClick={() => void actions.setPreset(p.id)}
      data-active={active || undefined}
      className={`group relative flex min-w-[140px] max-w-[210px] flex-1 flex-col rounded-md border p-1.5 text-left transition-colors duration-150 ${
        active ? 'border-tally/80 bg-raised/60' : 'border-line bg-raised/25 hover:border-line-strong hover:bg-raised/45'
      }`}
    >
      <div className="rounded-sm bg-stage p-2">
        <MiniBoard geom={geom} colors={p.thumb} />
      </div>
      <div className="mt-2 flex items-center justify-between px-1">
        <span className="text-base font-medium text-text">{tx(p.name)}</span>
        {active ? <span className="label text-tally">{t('Aktif')}</span> : n <= 9 && <span className="num text-[10px] text-faint">{n}</span>}
      </div>
      <div className="truncate px-1 pb-0.5 text-xs text-muted">{tx(p.hint)}</div>
    </button>
  )
}

function PresetBin() {
  const presets = useApp((s) => s.presets)
  const current = useApp((s) => (s.lighting.enabled ? s.lighting.preset : null))

  // 1-9: hazır sahneyi uygula (yazı alanındayken değil)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.altKey || e.metaKey || (e.target as HTMLElement).tagName === 'INPUT') return
      const i = Number(e.key) - 1
      if (i >= 0 && i < presets.length) void actions.setPreset(presets[i].id)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [presets])

  // Şerit pencereden genişse sığmayan sahneler görünmüyordu: kenarda solma + ok, tekerlek yatay kaydırır
  const strip = useRef<HTMLDivElement>(null)
  const [edge, setEdge] = useState({ left: false, right: false })
  const measure = useCallback(() => {
    const el = strip.current
    if (!el) return
    const left = el.scrollLeft > 2
    const right = el.scrollLeft + el.clientWidth < el.scrollWidth - 2
    setEdge((e) => (e.left === left && e.right === right ? e : { left, right }))
  }, [])
  useEffect(() => {
    const el = strip.current
    if (!el) return
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    const onWheel = (e: WheelEvent) => {
      if (Math.abs(e.deltaY) <= Math.abs(e.deltaX) || el.scrollWidth <= el.clientWidth) return
      e.preventDefault()
      el.scrollLeft += e.deltaY
    }
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => {
      ro.disconnect()
      el.removeEventListener('wheel', onWheel)
    }
  }, [measure, presets.length])
  // 1-9 ile ya da başka yerden seçilen sahne şeritte görünür olsun
  useEffect(() => {
    strip.current?.querySelector<HTMLElement>('[data-active]')?.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'smooth' })
  }, [current])
  const page = (dir: 1 | -1) => {
    const el = strip.current
    if (el) el.scrollBy({ left: dir * el.clientWidth * 0.8, behavior: 'smooth' })
  }

  return (
    <div className="relative h-full">
      <div ref={strip} onScroll={measure} className="h-full overflow-x-auto overflow-y-hidden">
        <div className="flex gap-2.5 p-3">
          {presets.map((p, i) => (
            <PresetTile key={p.id} p={p} n={i + 1} active={p.id === current} />
          ))}
          <div className="w-px shrink-0" />
        </div>
      </div>
      {edge.left && <StripEdge side="left" onClick={() => page(-1)} />}
      {edge.right && <StripEdge side="right" onClick={() => page(1)} />}
    </div>
  )
}

function StripEdge({ side, onClick }: { side: 'left' | 'right'; onClick: () => void }) {
  const Icon = side === 'left' ? CaretLeftIcon : CaretRightIcon
  return (
    <div
      className={`pointer-events-none absolute inset-y-0 flex w-16 items-center ${
        side === 'left' ? 'left-0 justify-start bg-linear-to-r pl-2' : 'right-0 justify-end bg-linear-to-l pr-2'
      } from-panel via-panel/80 to-transparent`}
    >
      <button
        onClick={onClick}
        aria-label={side === 'left' ? t('Önceki sahneler') : t('Sonraki sahneler')}
        className="pointer-events-auto flex size-8 items-center justify-center rounded-full border border-line-strong bg-raised text-dim shadow-md transition-colors hover:border-tally/70 hover:text-text"
      >
        <Icon size={16} weight="bold" />
      </button>
    </div>
  )
}

function clipBackground(colors: string[]) {
  if (colors.length === 1) return colors[0]
  // motor gibi OKLab'de karıştır: maviden turuncuya geçerken araya yeşilimsi ton girmesin
  return `linear-gradient(in oklab to right, ${colors.map((c, i) => `${c} ${(i / (colors.length - 1)) * 100}%`).join(', ')})`
}

function LayerRow({ l }: { l: LayerInfo }) {
  return (
    <div className="grid h-9 grid-cols-[22px_22px_120px_80px_76px_52px_minmax(0,1fr)] items-center gap-2 border-b border-line px-3 text-sm">
      {l.enabled ? (
        <EyeIcon size={15} weight="light" className="text-dim" />
      ) : (
        <EyeSlashIcon size={15} weight="light" className="text-faint" />
      )}
      <LockSimpleOpenIcon size={15} weight="light" className="text-faint" />
      <span className="truncate text-text">{tx(l.name)}</span>
      <span className="truncate text-muted">{txKeys(l.keys)}</span>
      <span className="text-muted">{tx(BLEND[l.blend] ?? l.blend)}</span>
      <span className="num text-xs text-dim">{pct(l.opacity * 100, 0)}</span>
      <div className="mr-1 h-[18px] rounded-sm border border-black/40" style={{ background: clipBackground(l.colors) }} />

    </div>
  )
}

function LayerTracks() {
  const preset = useApp((s) => s.presets.find((p) => p.id === s.lighting.preset))
  if (!preset) return null
  return (
    <div>
      <div className="grid h-7 grid-cols-[22px_22px_120px_80px_76px_52px_minmax(0,1fr)] items-center gap-2 border-b border-line px-3">
        <span />
        <span />
        <span className="label">{t('Katman')}</span>
        <span className="label">{t('Tuşlar')}</span>
        <span className="label">{t('Karışım')}</span>
        <span className="label">{t('Opaklık')}</span>
        <span className="label">{tx(preset.name)}</span>
      </div>
      {preset.layers.map((l) => (
        <LayerRow key={l.id} l={l} />
      ))}
    </div>
  )
}

function TabTrigger({ value, children }: { value: string; children: string }) {
  return (
    <Tabs.Trigger
      value={value}
      className="label relative h-full px-3 text-muted transition-colors hover:text-dim data-[state=active]:text-text data-[state=active]:after:absolute data-[state=active]:after:inset-x-3 data-[state=active]:after:bottom-0 data-[state=active]:after:h-[2px] data-[state=active]:after:bg-tally"
    >
      {children}
    </Tabs.Trigger>
  )
}

export function BottomPanel() {
  const [tab, setTab] = useState('scenes')
  const count = useApp((s) => s.presets.length)
  return (
    <section className="flex min-h-0 flex-col border-t border-line bg-panel">
      <Tabs.Root value={tab} onValueChange={setTab} className="flex min-h-0 flex-1 flex-col">
        <div className="flex h-9 shrink-0 items-center border-b border-line pl-1 pr-4">
          <Tabs.List className="flex h-full">
            <TabTrigger value="scenes">{t('Hazır sahneler')}</TabTrigger>
            <TabTrigger value="layers">{t('Katmanlar')}</TabTrigger>
          </Tabs.List>
          <div className="flex-1" />
          <span className="text-xs text-faint">
            {tab === 'scenes' ? t('{n} sahne · 1–{k} tuşlarıyla seç', { n: count, k: Math.min(count, 9) }) : t('Düzenleme Aydınlatma sayfasında')}
          </span>
        </div>
        <Tabs.Content value="scenes" className="min-h-0 flex-1 overflow-hidden outline-none">
          <PresetBin />
        </Tabs.Content>
        <Tabs.Content value="layers" className="min-h-0 flex-1 overflow-y-auto outline-none">
          <LayerTracks />
        </Tabs.Content>
      </Tabs.Root>
    </section>
  )
}

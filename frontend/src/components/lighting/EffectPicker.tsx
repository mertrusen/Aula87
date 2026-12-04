/** "Efekt ekle": efekt kütüphanesi, sahneye katman eklemek için. Efekt tek başına çalan bir şey değil, sahnenin
 *  bir katmanı; bu yüzden ayrı bir sekme yerine katmanların yanında açılır. Tıklanan efekt etkin sahneye seçili
 *  katmanın üstüne eklenir, üzerine gelince canlı önizlemesi ve açıklaması görünür. */
import { MagnifyingGlassIcon, PlusIcon, XIcon } from '@phosphor-icons/react'
import { HoverCard, Popover } from 'radix-ui'
import { useEffect, useMemo, useState } from 'react'
import type { EffectSchema, Preview } from '../../bridge/types'
import { getLang, t, tx } from '../../i18n'
import { editor } from '../../store/editor'
import { useApp } from '../../store/app'
import { Badge } from '../ui'
import { loadPosters, loadPreview } from './effects'
import { MiniCanvas } from './MiniCanvas'

export const MAX_LAYERS = 16

function EffectPreview({ e, poster }: { e: EffectSchema; poster: string | null }) {
  const geom = useApp((s) => s.geom)
  const [clip, setClip] = useState<Preview | null>(null)
  useEffect(() => {
    let alive = true
    loadPreview(e.type).then((p) => alive && setClip(p), () => undefined)
    return () => {
      alive = false
    }
  }, [e.type])
  return (
    <>
      <div className="rounded-md bg-stage p-2">
        <MiniCanvas geom={geom} poster={poster} frames={clip?.frames} fps={clip?.fps} />
      </div>
      <div className="mt-2.5 flex items-center gap-2">
        <span className="text-md font-medium text-text">{tx(e.name)}</span>
        {e.reactive && <Badge tone="info">{t('Tuşa tepki')}</Badge>}
        {e.category === 'ses' && <Badge tone="info">{t('Sese tepki')}</Badge>}
      </div>
      <p className="mt-1 text-sm leading-[17px] text-muted">{tx(e.description)}</p>
      {e.reactive && <p className="mt-1.5 text-xs text-faint">{t('Önizlemede yazma taklidi oynar; klavyede senin basışlarına tepki verir.')}</p>}
      {e.category === 'ses' && (
        <p className="mt-1.5 text-xs text-faint">{t('Önizlemede örnek bir müzik oynar; klavyede bilgisayarın çaldığı sese tepki verir. Mikrofon kullanılmaz.')}</p>
      )}
    </>
  )
}

function EffectRow({ e, poster, onPick }: { e: EffectSchema; poster: string | null; onPick: (type: string) => void }) {
  const geom = useApp((s) => s.geom)
  return (
    <HoverCard.Root openDelay={300} closeDelay={40}>
      <HoverCard.Trigger asChild>
        <button
          onClick={() => onPick(e.type)}
          className="group mx-1.5 flex h-[36px] w-[calc(100%-12px)] items-center gap-2.5 rounded-md pl-2 pr-2 text-left outline-none hover:bg-hover focus-visible:bg-hover"
        >
          <div className="w-[50px] shrink-0 overflow-hidden rounded-xs">
            <MiniCanvas geom={geom} poster={poster} />
          </div>
          <span className="min-w-0 flex-1 truncate text-base text-dim group-hover:text-text group-focus-visible:text-text">{tx(e.name)}</span>
          {e.reactive && <Badge tone="info">{t('Tepki')}</Badge>}
          {e.category === 'ses' && <Badge tone="info">{t('Ses')}</Badge>}
          <PlusIcon size={13} className="shrink-0 text-faint opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100" />
        </button>
      </HoverCard.Trigger>
      <HoverCard.Portal>
        <HoverCard.Content
          side="left"
          align="start"
          sideOffset={10}
          collisionPadding={10}
          className="z-[60] w-[300px] rounded-lg bg-raised p-3 shadow-pop outline-none"
        >
          <EffectPreview e={e} poster={poster} />
        </HoverCard.Content>
      </HoverCard.Portal>
    </HoverCard.Root>
  )
}

const norm = (s: string) => s.toLocaleLowerCase(getLang() === 'en' ? 'en-US' : 'tr-TR')

function EffectList({ onPick }: { onPick: (type: string) => void }) {
  const catalog = useApp((s) => s.catalog)
  const [q, setQ] = useState('')
  const [posters, setPosters] = useState<Record<string, string> | null>(null)
  useEffect(() => {
    let alive = true
    loadPosters().then((p) => alive && setPosters(p), () => undefined)
    return () => {
      alive = false
    }
  }, [])
  const match = useMemo(() => {
    const n = norm(q.trim())
    return (e: EffectSchema) => !n || norm(tx(e.name)).includes(n) || norm(tx(e.description)).includes(n)
  }, [q])
  const shown = catalog.effects.filter(match)

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="px-3 pb-1.5">
        <label className="flex h-[26px] items-center gap-1.5 rounded-md border border-line bg-base px-2 focus-within:border-line-strong">
          <MagnifyingGlassIcon size={13} className="shrink-0 text-faint" />
          <input
            autoFocus
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder={t('Efekt ara')}
            spellCheck={false}
            className="min-w-0 flex-1 bg-transparent text-sm text-text outline-none placeholder:text-faint"
          />
          {q && (
            <button aria-label={t('Aramayı temizle')} onClick={() => setQ('')} className="text-faint hover:text-text">
              <XIcon size={12} />
            </button>
          )}
        </label>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto pb-2">
        {catalog.categories.map((c) => {
          const items = shown.filter((e) => e.category === c.id)
          if (items.length === 0) return null
          return (
            <section key={c.id}>
              <div className="label flex h-7 items-end px-3.5 pb-1">
                {tx(c.name)}
                <span className="num ml-1.5 text-faint">{items.length}</span>
              </div>
              {items.map((e) => (
                <EffectRow key={e.type} e={e} poster={posters?.[e.type] ?? null} onPick={onPick} />
              ))}
            </section>
          )
        })}
        {shown.length === 0 && <p className="px-3.5 pt-4 text-sm text-muted">{t('“{q}” ile eşleşen efekt yok.', { q })}</p>}
      </div>
    </div>
  )
}

/** Katman panelindeki "Efekt ekle" düğmesi ve açılan kütüphane */
export function AddEffectButton() {
  const count = useApp((s) => s.editing?.layers.length ?? 0)
  const [open, setOpen] = useState(false)
  const pick = (type: string) => {
    setOpen(false)
    void editor.addLayer(type)
  }
  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger asChild>
        <button
          disabled={count >= MAX_LAYERS}
          className="flex h-[26px] items-center gap-1.5 rounded-md border border-line-strong px-2 text-sm text-dim hover:bg-hover hover:text-text disabled:opacity-40 data-[state=open]:bg-hover data-[state=open]:text-text"
        >
          <PlusIcon size={13} />
          <span>{t('Efekt ekle')}</span>
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          side="top"
          align="end"
          sideOffset={6}
          collisionPadding={10}
          className="z-50 flex h-[min(560px,var(--radix-popover-content-available-height))] w-[330px] flex-col rounded-lg bg-raised pt-3 shadow-pop outline-none"
        >
          <div className="px-3.5 pb-2.5">
            <div className="text-md font-medium text-text">{t('Sahneye efekt ekle')}</div>
            <p className="mt-0.5 text-xs leading-[16px] text-muted">
              {t('Seçtiğin efekt bu sahneye yeni bir katman olarak, seçili katmanın üstüne eklenir. Katmanlar üst üste karışır; tuşlarını ve opaklığını sonra ayarlarsın.')}
            </p>
          </div>
          <EffectList onPick={pick} />
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  )
}

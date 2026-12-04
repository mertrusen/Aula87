/** Alt panel: sahnenin katmanları, kurgu programındaki izler gibi. Üstteki katman önce; sürükleyerek sıralanır. */
import { closestCenter, DndContext, PointerSensor, useSensor, useSensors, type DragEndEvent, type Modifier } from '@dnd-kit/core'
import { SortableContext, useSortable, verticalListSortingStrategy } from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import {
  CaretDownIcon,
  CheckIcon,
  CopyIcon,
  DotsSixVerticalIcon,
  DotsThreeIcon,
  EyeIcon,
  EyeSlashIcon,
  PencilSimpleIcon,
  PlusIcon,
  TrashIcon,
} from '@phosphor-icons/react'
import { DropdownMenu } from 'radix-ui'
import { useState } from 'react'
import type { LayerSpec } from '../../bridge/types'
import { t, tx } from '../../i18n'
import { pct } from '../../lib/format'
import { expandKeys, selectionKind } from '../../lib/keys'
import { editor } from '../../store/editor'
import { useApp } from '../../store/app'
import { IconButton, menuContent, menuItem, MenuItem, MenuSeparator, Scrub } from '../ui'
import { CATEGORY_ICON, layerColors, layerTitle, useEffects } from './effects'
import { gradientCss } from './fields'

const MAX_LAYERS = 16
// Pencere en küçükken (1100 px) orta sütun ~500 px kalır: geniş düzen ~630 px ister. Dar alanda Karışım
// sütunu gizlenir (karışım sağdaki panelde de var), kalanlar daralır.
const COLS =
  'grid-cols-[18px_26px_22px_minmax(110px,1fr)_108px_92px_76px_minmax(70px,1.1fr)_28px] @max-[640px]:grid-cols-[18px_26px_22px_minmax(90px,1fr)_84px_64px_minmax(50px,1fr)_28px]'
const WIDE_ONLY = '@max-[640px]:hidden'
const vertical: Modifier = ({ transform }) => ({ ...transform, x: 0 })

function keysLabel(l: LayerSpec): string {
  const { geom, catalog } = useApp.getState()
  if (l.type === 'groupColors') {
    const n = (l.params.groups as { keys: string[] }[] | undefined)?.length ?? 0
    return t('{n} grup', { n })
  }
  const kind = selectionKind(l.keys, geom)
  if (kind === 'custom') return t('{n} tuş', { n: expandKeys(l.keys, geom).length })
  return tx(catalog.groups.find((g) => g.id === kind)?.name) || kind
}

function BlendMenu({ l }: { l: LayerSpec }) {
  const blends = useApp((s) => s.catalog.blends)
  const cur = blends.find((b) => b.id === l.blend)
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <button
          onClick={(e) => e.stopPropagation()}
          className="flex h-[22px] min-w-0 items-center justify-between gap-1 rounded-sm px-1.5 text-sm text-muted hover:bg-hover hover:text-text data-[state=open]:bg-hover"
        >
          <span className="truncate">{tx(cur?.name) || l.blend}</span>
          <CaretDownIcon size={10} className="shrink-0" />
        </button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="start" sideOffset={4} className={menuContent} onClick={(e) => e.stopPropagation()}>
          <div className="label px-2 pb-1 pt-1.5">{t('Karışım')}</div>
          {blends.map((b) => (
            <MenuItem key={b.id} icon={b.id === l.blend ? CheckIcon : undefined} onSelect={() => editor.update(l.id, { blend: b.id })}>
              {tx(b.name)}
            </MenuItem>
          ))}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  )
}

function LayerRow({ l, selected }: { l: LayerSpec; selected: boolean }) {
  const effects = useEffects()
  const e = effects.get(l.type)
  const ename = tx(e?.name)
  const Icon = CATEGORY_ICON[e?.category ?? 'temel']
  const [renaming, setRenaming] = useState(false)
  const [menu, setMenu] = useState(false)
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, transform, transition, isDragging } = useSortable({ id: l.id })
  const dim = l.enabled ? '' : 'opacity-45'

  return (
    <div
      ref={setNodeRef}
      style={{ transform: CSS.Translate.toString(transform), transition }}
      onClick={() => editor.select(l.id)}
      onDoubleClick={() => setRenaming(true)}
      onContextMenu={(ev) => {
        ev.preventDefault()
        editor.select(l.id)
        setMenu(true)
      }}
      className={`group relative grid h-9 ${COLS} items-center gap-2 border-b border-line pl-1.5 pr-2 text-sm ${
        selected ? 'bg-raised' : 'bg-panel hover:bg-raised/40'
      } ${isDragging ? 'z-10 shadow-pop' : ''}`}
    >
      {selected && <span className="absolute inset-y-0 left-0 w-[2px] bg-tally" />}
      <button
        ref={setActivatorNodeRef}
        {...attributes}
        {...listeners}
        aria-label={t('Sırasını değiştirmek için sürükle')}
        className="grid h-full cursor-grab place-items-center text-faint hover:text-dim active:cursor-grabbing"
        onClick={(ev) => ev.stopPropagation()}
      >
        <DotsSixVerticalIcon size={14} weight="bold" />
      </button>
      <IconButton
        icon={l.enabled ? EyeIcon : EyeSlashIcon}
        label={l.enabled ? t('Gizle') : t('Göster')}
        tip={false}
        size={15}
        className={l.enabled ? 'text-dim' : 'text-faint'}
        onClick={(ev) => {
          ev.stopPropagation()
          editor.update(l.id, { enabled: !l.enabled })
        }}
      />
      <Icon size={15} weight="light" className={`text-muted ${dim}`} />
      {renaming ? (
        <input
          autoFocus
          defaultValue={l.name || ename}
          spellCheck={false}
          aria-label={t('Katman adı')}
          onClick={(ev) => ev.stopPropagation()}
          onFocus={(ev) => ev.target.select()}
          onBlur={(ev) => {
            const v = ev.target.value.trim()
            setRenaming(false)
            if (v !== (l.name || ename)) editor.update(l.id, { name: v === ename ? '' : v })
          }}
          onKeyDown={(ev) => {
            if (ev.key === 'Enter') ev.currentTarget.blur()
            if (ev.key === 'Escape') setRenaming(false)
          }}
          className="h-[24px] min-w-0 rounded-sm border border-line-strong bg-base px-1.5 text-sm text-text outline-none"
        />
      ) : (
        <span className={`truncate ${selected ? 'text-text' : 'text-dim'} ${dim}`}>{layerTitle(l, e)}</span>
      )}
      <span className={`truncate text-muted ${dim}`}>{keysLabel(l)}</span>
      <div className={`min-w-0 ${WIDE_ONLY}`}>
        <BlendMenu l={l} />
      </div>
      <div onClick={(ev) => ev.stopPropagation()}>
        <Scrub
          className="min-w-0! w-full"
          value={Math.round(l.opacity * 100)}
          min={0}
          max={100}
          format={(v) => pct(v, 0)}
          onChange={(v) => editor.update(l.id, { opacity: v / 100 })}
        />
      </div>
      <div className={`h-[16px] rounded-xs border border-black/40 ${dim}`} style={{ background: gradientCss(layerColors(l, e)) }} />
      <DropdownMenu.Root open={menu} onOpenChange={setMenu}>
        <DropdownMenu.Trigger asChild>
          <IconButton
            icon={DotsThreeIcon}
            label={t('Katman işlemleri')}
            tip={false}
            className={menu || selected ? '' : 'opacity-0 group-hover:opacity-100'}
            onClick={(ev) => ev.stopPropagation()}
          />
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content align="end" sideOffset={4} className={menuContent} onCloseAutoFocus={(ev) => ev.preventDefault()}>
            <MenuItem icon={PencilSimpleIcon} onSelect={() => setRenaming(true)}>
              {t('Yeniden adlandır')}
            </MenuItem>
            <MenuItem icon={CopyIcon} hint="Ctrl+D" onSelect={() => void editor.duplicateLayer(l.id)}>
              {t('Çoğalt')}
            </MenuItem>
            <MenuItem icon={l.enabled ? EyeSlashIcon : EyeIcon} onSelect={() => editor.update(l.id, { enabled: !l.enabled })}>
              {l.enabled ? t('Gizle') : t('Göster')}
            </MenuItem>
            <MenuSeparator />
            <MenuItem icon={TrashIcon} hint="Del" onSelect={() => void editor.removeLayer(l.id)}>
              {t('Sil')}
            </MenuItem>
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
    </div>
  )
}

/** "Efekt ekle": kategorilere ayrılmış menü */
export function AddEffectMenu({ full = false }: { full?: boolean }) {
  const catalog = useApp((s) => s.catalog)
  const count = useApp((s) => s.editing?.layers.length ?? 0)
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <button
          disabled={count >= MAX_LAYERS}
          className={`flex h-[26px] items-center gap-1.5 rounded-md border border-line-strong px-2 text-sm text-dim hover:bg-hover hover:text-text disabled:opacity-40 data-[state=open]:bg-hover ${
            full ? 'w-full justify-center' : ''
          }`}
        >
          <PlusIcon size={13} />
          {t('Efekt ekle')}
        </button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="end" sideOffset={4} className={menuContent}>
          {catalog.categories.map((c) => {
            const Icon = CATEGORY_ICON[c.id]
            return (
              <DropdownMenu.Sub key={c.id}>
                <DropdownMenu.SubTrigger className={`${menuItem} data-[state=open]:bg-hover`}>
                  <Icon size={15} weight="light" className="text-muted" />
                  <span className="flex-1">{tx(c.name)}</span>
                  <CaretDownIcon size={10} className="-rotate-90 text-faint" />
                </DropdownMenu.SubTrigger>
                <DropdownMenu.Portal>
                  <DropdownMenu.SubContent sideOffset={6} className={menuContent}>
                    {catalog.effects
                      .filter((e) => e.category === c.id)
                      .map((e) => (
                        <MenuItem key={e.type} onSelect={() => void editor.addLayer(e.type)}>
                          {tx(e.name)}
                        </MenuItem>
                      ))}
                  </DropdownMenu.SubContent>
                </DropdownMenu.Portal>
              </DropdownMenu.Sub>
            )
          })}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  )
}

export function LayerPanel() {
  const editing = useApp((s) => s.editing)
  const selected = useApp((s) => s.selectedLayer)
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 4 } }))
  const layers = editing?.layers ?? []
  const display = [...layers].reverse()

  const onDragEnd = (e: DragEndEvent) => {
    if (!e.over || e.active.id === e.over.id) return
    const to = display.findIndex((l) => l.id === e.over!.id)
    void editor.moveLayer(String(e.active.id), layers.length - 1 - to)
  }

  return (
    <section className="@container flex min-h-0 min-w-0 flex-col overflow-hidden border-t border-line bg-panel">
      <header className="flex h-9 shrink-0 items-center gap-2 border-b border-line pl-3 pr-2">
        <span className="label text-dim">{t('Katmanlar')}</span>
        <span className="num text-[10px] text-faint">
          {layers.length}/{MAX_LAYERS}
        </span>
        <span className="truncate text-xs text-faint">· {t('üstteki katman öne çizilir')}</span>
        <div className="flex-1" />
        <AddEffectMenu />
        <IconButton icon={CopyIcon} label={t('Katmanı çoğalt (Ctrl+D)')} disabled={!selected} onClick={() => selected && void editor.duplicateLayer(selected)} />
        <IconButton icon={TrashIcon} label={t('Katmanı sil (Del)')} disabled={!selected} onClick={() => selected && void editor.removeLayer(selected)} />
      </header>
      <div className={`grid h-6 shrink-0 ${COLS} items-center gap-2 border-b border-line pl-1.5 pr-2`}>
        <span />
        <span />
        <span />
        <span className="label">{t('Katman')}</span>
        <span className="label">{t('Tuşlar')}</span>
        <span className={`label ${WIDE_ONLY}`}>{t('Karışım')}</span>
        <span className="label">{t('Opaklık')}</span>
        <span className="label">{t('Renkler')}</span>
        <span />
      </div>
      <div
        className="min-h-0 flex-1 overflow-y-auto"
        onClick={(e) => {
          if (e.target === e.currentTarget) editor.select(null)
        }}
      >
        {layers.length === 0 ? (
          <div className="grid h-full place-items-center text-sm text-muted">{t('Bu sahnede katman yok. “Efekt ekle” ile başla.')}</div>
        ) : (
          <DndContext sensors={sensors} collisionDetection={closestCenter} modifiers={[vertical]} onDragEnd={onDragEnd}>
            <SortableContext items={display.map((l) => l.id)} strategy={verticalListSortingStrategy}>
              {display.map((l) => (
                <LayerRow key={l.id} l={l} selected={l.id === selected} />
              ))}
            </SortableContext>
          </DndContext>
        )}
      </div>
    </section>
  )
}

/** Sol panel: sahneler (kendi sahnelerin + hazırlar) ve klavyenin kendi efekti. Efekt kütüphanesi burada değil,
 *  katmanlardaki "Efekt ekle" düğmesinde (EffectPicker): efekt sahnenin bir katmanı, tek başına çalmaz. */
import {
  ArrowCounterClockwiseIcon,
  CopyIcon,
  DotsThreeIcon,
  FileIcon,
  PencilSimpleIcon,
  PlusIcon,
  TrashIcon,
} from '@phosphor-icons/react'
import { AlertDialog, DropdownMenu, Tabs } from 'radix-ui'
import { useState } from 'react'
import type { Preset } from '../../bridge/types'
import { editor } from '../../store/editor'
import { actions, useApp, type LeftTab } from '../../store/app'
import { MiniBoard } from '../KeyboardView'
import { Badge, Button, IconButton, menuContent, MenuItem, MenuSeparator } from '../ui'
import { HardwareList } from './Hardware'
import { t, tx } from '../../i18n'

// ---- sahneler ------------------------------------------------------------------------------------------

function ConfirmDelete({ p, open, onOpenChange }: { p: Preset; open: boolean; onOpenChange: (v: boolean) => void }) {
  return (
    <AlertDialog.Root open={open} onOpenChange={onOpenChange}>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className="fixed inset-0 z-50 bg-black/50" />
        <AlertDialog.Content className="fixed left-1/2 top-1/2 z-50 w-[340px] -translate-x-1/2 -translate-y-1/2 rounded-lg bg-raised p-4 shadow-pop outline-none">
          <AlertDialog.Title className="text-md font-medium text-text">{t('“{name}” silinsin mi?', { name: p.name })}</AlertDialog.Title>
          <AlertDialog.Description className="mt-1.5 text-sm text-muted">
            {t('Sahne ve bütün katmanları silinir. Bu geri alınamaz.')}
          </AlertDialog.Description>
          <div className="mt-4 flex justify-end gap-2">
            <AlertDialog.Cancel asChild>
              <Button>{t('Vazgeç')}</Button>
            </AlertDialog.Cancel>
            <AlertDialog.Action asChild>
              <Button primary icon={TrashIcon} onClick={() => void editor.deleteScene(p.id)}>
                {t('Sil')}
              </Button>
            </AlertDialog.Action>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  )
}

function SceneRow({ p, active }: { p: Preset; active: boolean }) {
  const geom = useApp((s) => s.geom)
  const [renaming, setRenaming] = useState(false)
  const [menu, setMenu] = useState(false)
  const [confirm, setConfirm] = useState(false)
  const name = p.builtin ? tx(p.name) : p.name
  const sub = (p.builtin ? tx(p.hint) : p.hint) || t('{n} katman', { n: p.layers.length })

  return (
    <div
      role="button"
      tabIndex={0}
      aria-current={active ? 'true' : undefined}
      onClick={() => !active && void actions.setPreset(p.id)}
      onKeyDown={(e) => e.key === 'Enter' && !renaming && void actions.setPreset(p.id)}
      onDoubleClick={() => setRenaming(true)}
      onContextMenu={(e) => {
        e.preventDefault()
        setMenu(true)
      }}
      className={`group relative mx-1.5 flex h-[44px] items-center gap-2.5 rounded-md pl-2 pr-1 outline-none transition-colors duration-100 focus-visible:outline-1 focus-visible:outline-tally ${
        active ? 'bg-raised' : 'hover:bg-raised/50'
      }`}
    >
      {active && <span className="absolute inset-y-2 left-0 w-[2px] rounded-full bg-tally" />}
      <div className="w-[62px] shrink-0">
        <MiniBoard geom={geom} colors={p.thumb} />
      </div>
      <div className="min-w-0 flex-1">
        {renaming ? (
          <input
            autoFocus
            defaultValue={p.name}
            spellCheck={false}
            aria-label={t('Sahne adı')}
            onClick={(e) => e.stopPropagation()}
            onFocus={(e) => e.target.select()}
            onBlur={(e) => {
              setRenaming(false)
              if (e.target.value.trim() && e.target.value.trim() !== p.name) void editor.renameScene(p.id, e.target.value)
            }}
            onKeyDown={(e) => {
              e.stopPropagation()
              if (e.key === 'Enter') e.currentTarget.blur()
              if (e.key === 'Escape') setRenaming(false)
            }}
            className="h-[22px] w-full rounded-sm border border-line-strong bg-base px-1 text-base text-text outline-none"
          />
        ) : (
          <div className={`truncate text-base ${active ? 'text-text' : 'text-dim'}`}>{name}</div>
        )}
        <div className="flex items-center gap-1.5">
          {p.modified && <Badge tone="tally">{t('Düzenlendi')}</Badge>}
          <span className="truncate text-xs text-muted">{sub}</span>
        </div>
      </div>
      <DropdownMenu.Root open={menu} onOpenChange={setMenu}>
        <DropdownMenu.Trigger asChild>
          <IconButton
            icon={DotsThreeIcon}
            label={t('Sahne işlemleri')}
            tip={false}
            className={menu ? '' : 'opacity-0 group-hover:opacity-100 focus-visible:opacity-100'}
            onClick={(e) => e.stopPropagation()}
          />
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content
            side="right"
            align="start"
            sideOffset={6}
            className={menuContent}
            onClick={(e) => e.stopPropagation()}
            onCloseAutoFocus={(e) => e.preventDefault()}
          >
            <MenuItem icon={CopyIcon} onSelect={() => void editor.createScene(p.id)}>
              {t('Kopyasını oluştur')}
            </MenuItem>
            <MenuItem icon={PencilSimpleIcon} onSelect={() => setRenaming(true)}>
              {t('Yeniden adlandır')}
            </MenuItem>
            {p.builtin ? (
              <MenuItem icon={ArrowCounterClockwiseIcon} disabled={!p.modified} onSelect={() => void editor.resetScene(p.id)}>
                {t('Varsayılana döndür')}
              </MenuItem>
            ) : (
              <>
                <MenuSeparator />
                <MenuItem icon={TrashIcon} onSelect={() => setConfirm(true)}>
                  {t('Sil…')}
                </MenuItem>
              </>
            )}
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
      {!p.builtin && <ConfirmDelete p={p} open={confirm} onOpenChange={setConfirm} />}
    </div>
  )
}

function SceneGroup({ title, items, active, empty }: { title: string; items: Preset[]; active: string; empty?: string }) {
  return (
    <section className="pb-1">
      <div className="label flex h-8 items-end px-3.5 pb-1.5">
        {title}
        <span className="num ml-1.5 text-faint">{items.length}</span>
      </div>
      {items.length === 0 && empty ? (
        <p className="mx-3.5 rounded-md border border-dashed border-line px-2.5 py-2 text-xs leading-[16px] text-muted">{empty}</p>
      ) : (
        items.map((p) => <SceneRow key={p.id} p={p} active={p.id === active} />)
      )}
    </section>
  )
}

function NewSceneMenu() {
  const active = useApp((s) => s.lighting.preset)
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <IconButton icon={PlusIcon} label={t('Yeni sahne')} />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="end" sideOffset={4} className={menuContent}>
          <MenuItem icon={FileIcon} onSelect={() => void editor.createScene()}>
            {t('Boş sahne')}
          </MenuItem>
          <MenuItem icon={CopyIcon} onSelect={() => void editor.createScene(active)}>
            {t('Etkin sahnenin kopyası')}
          </MenuItem>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  )
}

function SceneList() {
  const presets = useApp((s) => s.presets)
  const active = useApp((s) => s.lighting.preset)
  const mine = presets.filter((p) => !p.builtin)
  const builtin = presets.filter((p) => p.builtin)
  return (
    <div className="min-h-0 flex-1 overflow-y-auto pb-3">
      <SceneGroup
        title={t('Kendi sahnelerin')}
        items={mine}
        active={active}
        empty={t('Henüz yok. + ile boş bir sahne başlat ya da bir hazır sahnenin kopyasını oluştur.')}
      />
      <SceneGroup title={t('Hazır sahneler')} items={builtin} active={active} />
    </div>
  )
}

// ---- panel ---------------------------------------------------------------------------------------------

function TabTrigger({ value, children }: { value: string; children: string }) {
  return (
    <Tabs.Trigger
      value={value}
      className="label relative h-full px-2.5 text-muted transition-colors hover:text-dim data-[state=active]:text-text data-[state=active]:after:absolute data-[state=active]:after:inset-x-2.5 data-[state=active]:after:bottom-0 data-[state=active]:after:h-[2px] data-[state=active]:after:bg-tally"
    >
      {children}
    </Tabs.Trigger>
  )
}

export function LeftPanel() {
  const tab = useApp((s) => s.leftTab)
  return (
    <aside className="row-span-2 flex min-h-0 flex-col border-r border-line bg-panel">
      <Tabs.Root value={tab} onValueChange={(v) => actions.setLeftTab(v as LeftTab)} className="flex min-h-0 flex-1 flex-col">
        <div className="flex h-9 shrink-0 items-center border-b border-line pl-1 pr-1.5">
          <Tabs.List className="flex h-full">
            <TabTrigger value="scenes">{t('Sahneler')}</TabTrigger>
            <TabTrigger value="keyboard">{t('Klavye')}</TabTrigger>
          </Tabs.List>
          <div className="flex-1" />
          {tab === 'scenes' && <NewSceneMenu />}
        </div>
        <Tabs.Content value="scenes" className="flex min-h-0 flex-1 flex-col outline-none">
          <SceneList />
        </Tabs.Content>
        <Tabs.Content value="keyboard" className="flex min-h-0 flex-1 flex-col outline-none">
          <HardwareList />
        </Tabs.Content>
      </Tabs.Root>
    </aside>
  )
}

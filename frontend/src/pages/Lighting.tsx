/** Aydınlatma: solda sahneler ve efektler, ortada canlı klavye, altta katmanlar, sağda seçili katmanın ayarları. */
import { CaretDownIcon, CheckIcon, InfoIcon, LightbulbIcon, SelectionIcon, WarningIcon } from '@phosphor-icons/react'
import { DropdownMenu } from 'radix-ui'
import { useCallback, useEffect, useMemo } from 'react'
import type { KeyGroup, LayerSpec } from '../bridge/types'
import { layerTitle, useEffects } from '../components/lighting/effects'
import { Inspector } from '../components/lighting/Inspector'
import { LayerPanel } from '../components/lighting/LayerPanel'
import { LeftPanel } from '../components/lighting/LeftPanel'
import { TopBar } from '../components/TopBar'
import { Button, menuContent, MenuItem } from '../components/ui'
import { Viewer } from '../components/Viewer'
import { expandKeys } from '../lib/keys'
import { editor } from '../store/editor'
import { actions, useApp } from '../store/app'

const invert = () => {
  const cur = new Set(editor.pickedKeys())
  editor.setPicked(useApp.getState().geom.keys.map((k) => k.id).filter((id) => !cur.has(id)))
}

function PickBar({ layer, count, group }: { layer: LayerSpec; count: number; group: number | null }) {
  const effects = useEffects()
  const geom = useApp((s) => s.geom)
  const groups = useApp((s) => s.catalog.groups)
  const title = layerTitle(layer, effects.get(layer.type)) + (group !== null ? ` · ${group + 1}. grup` : '')
  return (
    <div className="absolute left-1/2 top-4 z-10 flex -translate-x-1/2 items-center gap-1.5 whitespace-nowrap rounded-lg border border-line-strong bg-panel/95 py-1 pl-3 pr-1 shadow-pop">
      <SelectionIcon size={15} weight="light" className="text-tally" />
      <span className="text-sm text-text">Tuş seçimi</span>
      <span className="max-w-[150px] truncate text-sm text-muted @max-[720px]:hidden">· {title}</span>
      <span className="num text-xs text-dim">{count} tuş</span>
      <span className="mx-1 h-4 w-px bg-line" />
      <Button onClick={() => editor.setPicked(geom.keys.map((k) => k.id))}>Tümü</Button>
      <Button onClick={() => editor.setPicked([])}>Hiçbiri</Button>
      <Button onClick={invert}>Ters çevir</Button>
      <DropdownMenu.Root>
        <DropdownMenu.Trigger asChild>
          <Button>
            Grup ekle
            <CaretDownIcon size={10} />
          </Button>
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content align="end" sideOffset={4} className={menuContent}>
            {groups
              .filter((g) => g.id !== 'all')
              .map((g) => (
                <MenuItem key={g.id} onSelect={() => editor.setPicked([...editor.pickedKeys(), ...(geom.groups[g.id] ?? [])])}>
                  {g.name}
                </MenuItem>
              ))}
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
      <Button primary icon={CheckIcon} onClick={() => editor.stopPicking()}>
        Bitti
      </Button>
    </div>
  )
}

function DisabledBanner() {
  const enabled = useApp((s) => s.lighting.enabled)
  if (enabled) return null
  return (
    <div className="absolute left-1/2 top-14 z-10 flex -translate-x-1/2 items-center gap-2.5 whitespace-nowrap rounded-lg border border-line-strong bg-panel/95 py-1 pl-3 pr-1 shadow-pop">
      <InfoIcon size={15} weight="light" className="text-info" />
      <span className="text-sm text-dim">Yazılım ışığı kapalı: klavyede donanım efekti çalışıyor.</span>
      <Button primary onClick={() => void actions.setEnabled(true)}>
        Aç
      </Button>
    </div>
  )
}

function Toast() {
  const toast = useApp((s) => s.toast)
  if (!toast) return null
  return (
    <div
      key={toast.id}
      role="status"
      className="absolute bottom-14 left-1/2 z-20 flex max-w-[80%] -translate-x-1/2 items-center gap-2 rounded-lg border border-line-strong bg-raised px-3 py-2 shadow-pop"
    >
      <WarningIcon size={15} weight="light" className="shrink-0 text-tally" />
      <span className="text-sm text-text">{toast.text}</span>
    </div>
  )
}

function LightingViewer() {
  const picking = useApp((s) => s.picking)
  const layer = useApp((s) => (s.picking ? s.editing?.layers.find((l) => l.id === s.picking!.layer) : undefined))
  const geom = useApp((s) => s.geom)
  const keys = useMemo(() => {
    if (!picking || !layer) return null
    if (picking.group === null) return expandKeys(layer.keys, geom)
    return (layer.params.groups as KeyGroup[] | undefined)?.[picking.group]?.keys ?? []
  }, [picking, layer, geom])
  const onChange = useCallback((ids: string[]) => editor.setPicked(ids), [])
  const pick = useMemo(() => (keys ? { keys: new Set(keys), onChange } : null), [keys, onChange])

  return (
    <Viewer pick={pick} chrome={!pick}>
      {pick && layer && picking && <PickBar layer={layer} count={pick.keys.size} group={picking.group} />}
      {pick && (
        <div className="pointer-events-none absolute bottom-5 left-1/2 -translate-x-1/2 whitespace-nowrap text-xs text-muted">
          Tıkla: ekle / çıkar · Sürükle: kutuyla ekle · Alt + sürükle: çıkar · Enter: bitti
        </div>
      )}
      {!pick && <DisabledBanner />}
      <Toast />
    </Viewer>
  )
}

/** Del: katmanı sil, Ctrl+D: çoğalt. Tuş seçiminde: Enter/Esc bitir, Ctrl+A hepsi, Ctrl+I ters çevir. */
function useShortcuts() {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.altKey || e.metaKey) return
      const t = e.target as HTMLElement | null
      if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return
      const st = useApp.getState()
      const k = e.key.toLowerCase()
      if (st.picking) {
        if (e.key === 'Escape' || (e.key === 'Enter' && t?.tagName !== 'BUTTON')) editor.stopPicking()
        else if (e.ctrlKey && k === 'a') editor.setPicked(st.geom.keys.map((x) => x.id))
        else if (e.ctrlKey && k === 'i') invert()
        else return
        e.preventDefault()
        return
      }
      const sel = st.selectedLayer
      if (!sel) return
      if (e.key === 'Delete' && !e.ctrlKey && !e.shiftKey) void editor.removeLayer(sel)
      else if (e.ctrlKey && k === 'd') void editor.duplicateLayer(sel)
      else return
      e.preventDefault()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])
}

function MockNotice() {
  return (
    <div className="grid min-h-0 flex-1 place-items-center bg-stage">
      <div className="w-[440px]">
        <LightbulbIcon size={34} weight="light" className="text-faint" />
        <h2 className="mt-4 text-xl font-medium text-text">Aydınlatma</h2>
        <p className="mt-1.5 text-base text-muted">
          Bu sayfa gerçek ışık motoruyla çalışır; tarayıcıdaki sahte arka uçta efekt kataloğu yok.
        </p>
        <p className="mt-4 text-sm text-dim">Geliştirirken motoru başlat (backend klasöründe):</p>
        <code className="num mt-1.5 block rounded-md border border-line bg-base px-3 py-2 text-sm text-text">
          ..\.venv\Scripts\python.exe -m aula87 --serve
        </code>
      </div>
    </div>
  )
}

export function Lighting() {
  const mock = useApp((s) => s.mock)
  useShortcuts()
  return (
    <>
      <TopBar title="Aydınlatma" />
      {mock ? (
        <MockNotice />
      ) : (
        <div className="grid min-h-0 flex-1 grid-cols-[236px_minmax(0,1fr)_316px] grid-rows-[minmax(0,1fr)_248px]">
          <LeftPanel />
          <LightingViewer />
          <Inspector />
          <LayerPanel />
        </div>
      )}
    </>
  )
}

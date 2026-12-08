/** Sağ panel: seçili katmanın ayarları (efekt şemasından kurulur) ya da katman seçili değilse sahnenin bilgisi. */
import { ArrowCounterClockwiseIcon, CaretDownIcon, CaretRightIcon, CopyIcon, StackIcon, TrashIcon } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import type { LayerSpec } from '../../bridge/types'
import { t, tx } from '../../i18n'
import { pct } from '../../lib/format'
import { editor } from '../../store/editor'
import { useApp } from '../../store/app'
import { Badge, Button, IconButton, Row, Scrub, Section, Segmented, Toggle } from '../ui'
import { CATEGORY_ICON, useEffects } from './effects'
import { KeysField, ParamField, ParamRow, sameValue } from './fields'
import { HardwareInspector } from './Hardware'

function NameInput({ value, placeholder, onCommit }: { value: string; placeholder: string; onCommit: (v: string) => void }) {
  const [text, setText] = useState(value)
  useEffect(() => setText(value), [value])
  const commit = () => text.trim() !== value && onCommit(text.trim())
  return (
    <input
      value={text}
      placeholder={placeholder}
      spellCheck={false}
      aria-label={t('Katman adı')}
      onChange={(e) => setText(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === 'Enter') e.currentTarget.blur()
        if (e.key === 'Escape') {
          setText(value)
          e.currentTarget.blur()
        }
      }}
      className="-mx-1 h-[26px] w-full min-w-0 rounded-md border border-transparent bg-transparent px-1 text-lg font-medium text-text outline-none placeholder:text-text hover:border-line focus:border-line-strong focus:bg-base"
    />
  )
}

function LayerInspector({ layer }: { layer: LayerSpec }) {
  const effects = useEffects()
  const categories = useApp((s) => s.catalog.categories)
  const e = effects.get(layer.type)
  const Icon = CATEGORY_ICON[e?.category ?? 'temel']
  const category = tx(categories.find((c) => c.id === e?.category)?.name)
  const params = e?.params ?? []
  const changed = params.some((p) => !sameValue(layer.params[p.key], p.default))

  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <header className="border-b border-line px-4 pb-3.5 pt-3">
        <div className="mb-2 flex h-4 items-center justify-between">
          <button className="label hover:text-dim" onClick={() => editor.select(null)} title={t('Sahne bilgisine dön')}>
            {t('Sahne')} <span className="text-faint">›</span> <span className="text-dim">{t('Katman')}</span>
          </button>
          <div className="flex gap-0.5">
            <IconButton icon={CopyIcon} label={t('Katmanı çoğalt (Ctrl+D)')} onClick={() => void editor.duplicateLayer(layer.id)} />
            <IconButton icon={TrashIcon} label={t('Katmanı sil (Del)')} onClick={() => void editor.removeLayer(layer.id)} />
          </div>
        </div>
        <div className="flex items-start gap-2.5">
          <div className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-md border border-line bg-raised text-dim">
            <Icon size={17} weight="light" />
          </div>
          <div className="min-w-0 flex-1">
            <NameInput value={layer.name} placeholder={tx(e?.name) || layer.type} onCommit={(name) => editor.update(layer.id, { name })} />
            <div className="flex items-center gap-1.5 text-xs text-muted">
              {category}
              {layer.name && e && <span className="text-faint">· {tx(e.name)}</span>}
              {e?.reactive && <Badge tone="info">{t('Tuşa tepki')}</Badge>}
            </div>
          </div>
        </div>
        {e && <p className="mt-2 text-xs leading-[16px] text-muted">{tx(e.description)}</p>}
      </header>

      {params.length > 0 && (
        <Section
          title={tx(e?.name) || t('Efekt')}
          aside={
            changed && (
              <button
                className="flex items-center gap-1 text-xs text-muted hover:text-text"
                onClick={() => editor.update(layer.id, { params: Object.fromEntries(params.map((p) => [p.key, structuredClone(p.default)])) })}
              >
                <ArrowCounterClockwiseIcon size={11} />
                {t('Hepsini sıfırla')}
              </button>
            )
          }
        >
          {params.map((p) => (
            <ParamField
              key={p.key}
              p={p}
              layer={layer}
              value={layer.params[p.key] ?? p.default}
              onChange={(v) => editor.update(layer.id, { params: { [p.key]: v } })}
            />
          ))}
        </Section>
      )}

      <Section title={t('Katman')} className="border-b-0">
        <ParamRow label={t('Görünür')}>
          <div className="flex h-[26px] items-center">
            <Toggle checked={layer.enabled} onChange={(v) => editor.update(layer.id, { enabled: v })} />
          </div>
        </ParamRow>
        <ParamRow label={t('Tuşlar')} wide>
          <KeysField layer={layer} />
        </ParamRow>
        <BlendGroup layer={layer} />
      </Section>
    </div>
  )
}

/** Opaklık + karışım: çoğu zaman dokunulmaz, o yüzden katlı. Varsayılandan farklıysa açık başlar; kapalıyken özet
 *  gösterir. Karışım adları kısa ("Üstüne", "Ekle"…), seçilenin ne yaptığı altında tek cümleyle yazar. */
function BlendGroup({ layer }: { layer: LayerSpec }) {
  const blends = useApp((s) => s.catalog.blends)
  const custom = layer.opacity < 1 || layer.blend !== 'normal'
  const [open, setOpen] = useState(custom)
  const cur = blends.find((b) => b.id === layer.blend)
  const Caret = open ? CaretDownIcon : CaretRightIcon
  return (
    <div className="mt-2 border-t border-line pt-1">
      <button
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="-mx-1 flex h-8 w-[calc(100%+8px)] items-center gap-1.5 rounded-sm px-1 text-sm text-muted hover:bg-hover hover:text-text"
      >
        <Caret size={11} className="shrink-0" />
        <span className="truncate">{t('Alttakiyle karışım')}</span>
        <span className={`ml-auto shrink-0 text-xs ${custom ? 'text-tally' : 'text-faint'}`}>
          {tx(cur?.name) || layer.blend} · {pct(layer.opacity * 100, 0)}
        </span>
      </button>
      {open && (
        <div className="pt-1">
          <ParamRow
            label={t('Opaklık')}
            hint={t('bu katman ne kadar güçlü görünsün')}
            modified={layer.opacity < 1}
            onReset={() => editor.update(layer.id, { opacity: 1 })}
          >
            <Scrub
              className="w-full"
              value={Math.round(layer.opacity * 100)}
              min={0}
              max={100}
              format={(v) => pct(v, 0)}
              onChange={(v) => editor.update(layer.id, { opacity: v / 100 })}
            />
          </ParamRow>
          <ParamRow
            label={t('Karışım')}
            wide
            modified={layer.blend !== 'normal'}
            onReset={() => editor.update(layer.id, { blend: 'normal' })}
          >
            <Segmented
              value={layer.blend}
              options={blends.map((b) => ({ value: b.id, label: tx(b.name) }))}
              onChange={(blend) => editor.update(layer.id, { blend })}
            />
            {cur?.hint && <p className="mt-1.5 text-xs leading-[16px] text-muted">{tx(cur.hint)}</p>}
          </ParamRow>
        </div>
      )}
    </div>
  )
}

function SceneInspector() {
  const editing = useApp((s) => s.editing)
  const meta = useApp((s) => s.presets.find((p) => p.id === s.editing?.id))
  const effects = useEffects()
  if (!editing) return <div className="p-4 text-sm text-muted">{t('Sahne yükleniyor…')}</div>
  const builtin = meta?.builtin ?? editing.builtin
  const modified = meta?.modified ?? editing.modified
  const on = editing.layers.filter((l) => l.enabled).length
  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <header className="border-b border-line px-4 pb-3.5 pt-3">
        <div className="label mb-2">{t('Sahne')}</div>
        <div className="flex items-start gap-2.5">
          <div className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-md border border-line bg-raised text-dim">
            <StackIcon size={17} weight="light" />
          </div>
          <div className="min-w-0 flex-1">
            <NameInput value={tx(meta?.name ?? editing.name)} placeholder={t('Adsız sahne')} onCommit={(n) => n && void editor.renameScene(editing.id, n)} />
            <div className="mt-0.5 flex items-center gap-1.5">
              {builtin ? <Badge>{t('Hazır')}</Badge> : <Badge>{t('Kendi sahnen')}</Badge>}
              {modified && <Badge tone="tally">{t('Düzenlendi')}</Badge>}
            </div>
          </div>
        </div>
        {editing.hint && <p className="mt-2 text-xs leading-[16px] text-muted">{tx(editing.hint)}</p>}
      </header>
      <Section title={t('Özet')}>
        <Row k={t('Katman')}>{editing.layers.length}</Row>
        <Row k={t('Görünür katman')}>{on}</Row>
        <Row k={t('Tuşa tepki veren')}>{editing.layers.filter((l) => effects.get(l.type)?.reactive).length}</Row>
      </Section>
      <Section title={t('İşlemler')} className="border-b-0">
        <div className="flex flex-wrap gap-2">
          <Button icon={CopyIcon} onClick={() => void editor.createScene(editing.id)}>
            {t('Kopyasını oluştur')}
          </Button>
          {builtin && (
            <Button icon={ArrowCounterClockwiseIcon} disabled={!modified} onClick={() => void editor.resetScene(editing.id)}>
              {t('Varsayılana döndür')}
            </Button>
          )}
        </div>
        <p className="mt-3 text-xs leading-[16px] text-muted">
          {builtin
            ? t('Hazır sahneyi düzenleyebilirsin; asıl hali saklı kalır, istediğin an geri dönersin.')
            : t('Sahneyi silmek için soldaki listede sağ tıkla.')}{' '}
          {t('Katmanı seçince ayarları burada görünür.')}
        </p>
      </Section>
    </div>
  )
}

export function Inspector() {
  const layer = useApp((s) => s.editing?.layers.find((l) => l.id === s.selectedLayer))
  const keyboard = useApp((s) => s.leftTab === 'keyboard')
  return (
    <aside className="row-span-2 flex min-h-0 flex-col border-l border-line bg-panel">
      {keyboard ? <HardwareInspector /> : layer ? <LayerInspector key={layer.id} layer={layer} /> : <SceneInspector />}
    </aside>
  )
}

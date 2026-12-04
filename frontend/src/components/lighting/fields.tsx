/** Efekt ayar alanları: her biri katalogdaki bir ayar türüne (ParamKind) karşılık gelir. Inspector bunları şemadan
 *  kurar; yeni bir efekt eklemek için arayüzde hiçbir şey yazmak gerekmez. */
import { closestCenter, DndContext, PointerSensor, useSensor, useSensors, type DragEndEvent } from '@dnd-kit/core'
import { arrayMove, horizontalListSortingStrategy, SortableContext, useSortable } from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import {
  ArrowCounterClockwiseIcon,
  CaretDownIcon,
  CheckIcon,
  CrosshairIcon,
  PaletteIcon,
  PlusIcon,
  SelectionIcon,
  TrashIcon,
  XIcon,
} from '@phosphor-icons/react'
import { DropdownMenu, Popover } from 'radix-ui'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { HexColorPicker } from 'react-colorful'
import type { KeyGroup, LayerSpec, ParamSchema, ParamValue } from '../../bridge/types'
import { t, tx } from '../../i18n'
import { pct } from '../../lib/format'
import { expandKeys, keysSummary, keysTitle, selectionKind } from '../../lib/keys'
import { editor } from '../../store/editor'
import { useApp } from '../../store/app'
import { Button, Chip, decimals, formatValue, IconButton, menuContent, MenuItem, Scrub, Segmented, Tip, Toggle } from '../ui'

/** Hızlı renkler: Okabe-Ito (renk körü dostu) + stüdyo tonları. Kırmızı-yeşil ayrımına dayanan çift yok. */
export const SWATCHES = [
  '#0072B2', '#56B4E9', '#E8F1F8', '#F0E442', '#E69F00', '#D55E00', '#CC79A7', '#FFFFFF',
  '#0B2A5B', '#6FA8DC', '#BFE8FF', '#FFE3B0', '#F2A93B', '#A88BEB', '#7B3FA0', '#16181D',
]

const popover = 'z-50 rounded-lg bg-raised p-3 shadow-pop outline-none'

export function gradientCss(colors: string[]): string {
  if (colors.length === 0) return 'transparent'
  if (colors.length === 1) return colors[0]
  return `linear-gradient(in oklab to right, ${colors.map((c, i) => `${c} ${(i / (colors.length - 1)) * 100}%`).join(', ')})`
}

const sameValue = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b)

// ---- renk ----------------------------------------------------------------------------------------------

export function ColorPicker({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const [text, setText] = useState(value)
  useEffect(() => setText(value), [value])
  const commit = () => {
    const m = /^#?([0-9a-f]{6})$/i.exec(text.trim())
    if (m) onChange('#' + m[1].toUpperCase())
    else setText(value)
  }
  return (
    <div className="flex w-[216px] flex-col gap-2.5">
      <HexColorPicker color={value} onChange={(c) => onChange(c.toUpperCase())} />
      <div className="flex items-center gap-2">
        <span className="size-[22px] shrink-0 rounded-sm border border-black/40" style={{ background: value }} />
        <input
          value={text}
          spellCheck={false}
          aria-label={t('Renk kodu')}
          onChange={(e) => setText(e.target.value)}
          onBlur={commit}
          onKeyDown={(e) => e.key === 'Enter' && commit()}
          className="num h-[24px] min-w-0 flex-1 rounded-md border border-line bg-base px-2 text-sm text-text outline-none focus:border-line-strong"
        />
      </div>
      <div className="grid grid-cols-8 gap-1.5">
        {SWATCHES.map((c) => (
          <button
            key={c}
            aria-label={c}
            title={c}
            onClick={() => onChange(c)}
            className={`aspect-square rounded-xs border ${c === value ? 'border-text' : 'border-black/40 hover:border-line-strong'}`}
            style={{ background: c }}
          />
        ))}
      </div>
    </div>
  )
}

export function ColorField({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <Popover.Root>
      <Popover.Trigger asChild>
        <button className="flex h-[26px] w-full items-center gap-2 rounded-md border border-line bg-raised px-1.5 hover:border-line-strong">
          <span className="h-[16px] w-[28px] rounded-xs border border-black/40" style={{ background: value }} />
          <span className="num text-sm text-text">{value}</span>
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content side="left" align="start" sideOffset={10} collisionPadding={8} className={popover}>
          <ColorPicker value={value} onChange={onChange} />
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  )
}

// ---- palet: sürükleyerek sıralanan renkler -------------------------------------------------------------

function Swatch({
  id,
  color,
  onChange,
  onRemove,
}: {
  id: string
  color: string
  onChange: (c: string) => void
  onRemove: (() => void) | null
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id })
  return (
    <Popover.Root>
      <Popover.Trigger asChild>
        <button
          ref={setNodeRef}
          {...attributes}
          {...listeners}
          aria-label={t('Renk {c}', { c: color })}
          className={`size-[26px] shrink-0 rounded-sm border border-black/50 shadow-[inset_0_0_0_1px_rgb(255_255_255/0.06)] outline-offset-2 data-[state=open]:outline data-[state=open]:outline-1 data-[state=open]:outline-tally ${
            isDragging ? 'z-10 scale-110' : ''
          }`}
          style={{ background: color, transform: CSS.Translate.toString(transform), transition }}
        />
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content side="left" align="start" sideOffset={10} collisionPadding={8} className={popover}>
          <ColorPicker value={color} onChange={onChange} />
          {onRemove && (
            <Popover.Close asChild>
              <Button icon={TrashIcon} className="mt-2.5 w-full justify-center" onClick={onRemove}>
                {t('Bu rengi çıkar')}
              </Button>
            </Popover.Close>
          )}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  )
}

function fitPalette(colors: string[], min: number, max: number): string[] {
  const out = colors.slice(0, max)
  while (out.length < min) out.push(out[out.length - 1] ?? '#FFFFFF')
  return out
}

export function PaletteField({
  value,
  min,
  max,
  onChange,
}: {
  value: string[]
  min: number
  max: number
  onChange: (v: string[]) => void
}) {
  const palettes = useApp((s) => s.catalog.palettes)
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 4 } }))
  const ids = value.map((_, i) => String(i))
  const onDragEnd = (e: DragEndEvent) => {
    if (!e.over || e.active.id === e.over.id) return
    onChange(arrayMove(value, Number(e.active.id), Number(e.over.id)))
  }
  const add = () => {
    const next = SWATCHES.find((c) => !value.includes(c)) ?? '#FFFFFF'
    onChange([...value, next])
  }
  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-1.5">
        <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={onDragEnd}>
          <SortableContext items={ids} strategy={horizontalListSortingStrategy}>
            {value.map((c, i) => (
              <Swatch
                key={i}
                id={ids[i]}
                color={c}
                onChange={(nc) => onChange(value.map((x, j) => (j === i ? nc : x)))}
                onRemove={value.length > min ? () => onChange(value.filter((_, j) => j !== i)) : null}
              />
            ))}
          </SortableContext>
        </DndContext>
        {value.length < max && <IconButton icon={PlusIcon} label={t('Renk ekle')} onClick={add} className="border border-dashed border-line-strong" />}
        <div className="flex-1" />
        <DropdownMenu.Root>
          <Tip label={t('Hazır palet')} side="bottom">
            <DropdownMenu.Trigger asChild>
              <button
                aria-label={t('Hazır palet')}
                className="flex h-[26px] items-center gap-1 rounded-md px-1.5 text-muted hover:bg-hover hover:text-text data-[state=open]:bg-hover"
              >
                <PaletteIcon size={16} weight="light" />
                <CaretDownIcon size={10} />
              </button>
            </DropdownMenu.Trigger>
          </Tip>
          <DropdownMenu.Portal>
            <DropdownMenu.Content align="end" sideOffset={4} className={`${menuContent} w-[220px]`}>
              <div className="label px-2 pb-1 pt-1.5">{t('Hazır paletler')}</div>
              {palettes.map((p) => (
                <DropdownMenu.Item
                  key={p.id}
                  onSelect={() => onChange(fitPalette(p.colors, min, max))}
                  className="flex cursor-default flex-col gap-1 rounded-md px-2 py-1.5 outline-none data-[highlighted]:bg-hover"
                >
                  <span className="text-sm text-dim">{tx(p.name)}</span>
                  <span className="h-[8px] rounded-xs border border-black/40" style={{ background: gradientCss(p.colors) }} />
                </DropdownMenu.Item>
              ))}
            </DropdownMenu.Content>
          </DropdownMenu.Portal>
        </DropdownMenu.Root>
      </div>
      {value.length > 1 && <div className="h-[6px] rounded-xs border border-black/40" style={{ background: gradientCss(value) }} />}
    </div>
  )
}

// ---- sayı ------------------------------------------------------------------------------------------------

export function NumberField({ p, value, onChange }: { p: ParamSchema; value: number; onChange: (v: number) => void }) {
  const scale = p.scale ?? 1
  const isInt = p.kind === 'int'
  const step = (p.step ?? (isInt ? 1 : 0.01)) * scale
  const lo = (p.min ?? 0) * scale
  const hi = (p.max ?? 1) * scale
  const digits = decimals(step)
  const steps = Math.max(1, (hi - lo) / step)
  return (
    <Scrub
      className="w-full"
      value={value * scale}
      min={lo}
      max={hi}
      step={step}
      pxPerStep={Math.min(12, Math.max(0.6, 260 / steps))}
      format={(v) => formatValue(v, digits, p.unit && tx(p.unit))}
      onChange={(v) => onChange(isInt ? Math.round(v / scale) : Number((v / scale).toFixed(digits + 2)))}
    />
  )
}

// ---- açı: kadran + sayı -------------------------------------------------------------------------------

function Dial({ value, onChange }: { value: number; onChange: (v: number) => void }) {
  const ref = useRef<SVGSVGElement>(null)
  const set = (e: React.PointerEvent) => {
    const r = ref.current!.getBoundingClientRect()
    let a = (Math.atan2(e.clientY - (r.top + r.height / 2), e.clientX - (r.left + r.width / 2)) * 180) / Math.PI
    if (a < 0) a += 360
    const snap = e.shiftKey ? 45 : 5
    onChange((Math.round(a / snap) * snap) % 360)
  }
  const rad = (value * Math.PI) / 180
  return (
    <svg
      ref={ref}
      viewBox="-20 -20 40 40"
      className="size-[34px] shrink-0 cursor-grab touch-none active:cursor-grabbing"
      role="slider"
      aria-label={t('Yön')}
      aria-valuenow={value}
      onPointerDown={(e) => {
        e.currentTarget.setPointerCapture(e.pointerId)
        set(e)
      }}
      onPointerMove={(e) => e.buttons & 1 && set(e)}
    >
      <circle r={18} fill="var(--color-raised)" stroke="var(--color-line-strong)" strokeWidth={1.2} />
      {[0, 90, 180, 270].map((t) => (
        <line
          key={t}
          x1={Math.cos((t * Math.PI) / 180) * 14}
          y1={Math.sin((t * Math.PI) / 180) * 14}
          x2={Math.cos((t * Math.PI) / 180) * 17}
          y2={Math.sin((t * Math.PI) / 180) * 17}
          stroke="var(--color-faint)"
          strokeWidth={1.2}
        />
      ))}
      <line x1={0} y1={0} x2={Math.cos(rad) * 13} y2={Math.sin(rad) * 13} stroke="var(--color-tally)" strokeWidth={2} strokeLinecap="round" />
      <circle r={2.4} fill="var(--color-dim)" />
    </svg>
  )
}

export function AngleField({ value, onChange, unit }: { value: number; onChange: (v: number) => void; unit?: string }) {
  return (
    <div className="flex items-center gap-2">
      <Dial value={value} onChange={onChange} />
      <Scrub
        className="flex-1"
        value={Math.round(value)}
        min={0}
        max={359}
        step={1}
        pxPerStep={1}
        format={(v) => formatValue(v, 0, unit ?? '°')}
        onChange={onChange}
      />
    </div>
  )
}

// ---- nokta: klavye üzerinde merkez seçimi ----------------------------------------------------------------

export function PointField({ value, onChange }: { value: number[]; onChange: (v: number[]) => void }) {
  const geom = useApp((s) => s.geom)
  const ref = useRef<SVGSVGElement>(null)
  const pad = 0.4
  const W = geom.width
  const H = geom.height
  const set = (e: React.PointerEvent) => {
    const svg = ref.current!
    const pt = new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM()!.inverse())
    const x = Math.min(1, Math.max(0, pt.x / W))
    const y = Math.min(1, Math.max(0, pt.y / H))
    onChange([Number(x.toFixed(3)), Number(y.toFixed(3))])
  }
  const [x, y] = value
  return (
    <div className="flex flex-col gap-1.5">
      <svg
        ref={ref}
        viewBox={`${-pad} ${-pad} ${W + pad * 2} ${H + pad * 2}`}
        className="block w-full cursor-crosshair touch-none rounded-md border border-line bg-base"
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId)
          set(e)
        }}
        onPointerMove={(e) => e.buttons & 1 && set(e)}
        role="slider"
        aria-label={t('Merkez')}
      >
        {geom.keys.map((k) => (
          <rect key={k.id} x={k.x + 0.08} y={k.y + 0.08} width={k.w - 0.16} height={k.h - 0.16} rx={0.12} fill="#262624" />
        ))}
        <line x1={x * W} x2={x * W} y1={-pad} y2={H + pad} stroke="rgb(242 169 59 / 0.45)" strokeWidth={0.05} />
        <line x1={-pad} x2={W + pad} y1={y * H} y2={y * H} stroke="rgb(242 169 59 / 0.45)" strokeWidth={0.05} />
        <circle cx={x * W} cy={y * H} r={0.32} fill="#F2A93B" stroke="#0d0d0c" strokeWidth={0.1} />
      </svg>
      <div className="flex items-center justify-between">
        <span className="num text-xs text-muted">
          x {pct(x * 100, 0)} · y {pct(y * 100, 0)}
        </span>
        <button
          onClick={() => onChange([0.5, 0.5])}
          className="flex items-center gap-1 rounded-sm px-1 text-xs text-muted hover:text-text"
        >
          <CrosshairIcon size={12} weight="light" />
          {t('Ortala')}
        </button>
      </div>
    </div>
  )
}

// ---- seçenek ---------------------------------------------------------------------------------------------

export function EnumField({
  options,
  value,
  onChange,
}: {
  options: { value: string; label: string }[]
  value: string
  onChange: (v: string) => void
}) {
  if (options.length <= 3) return <Segmented value={value} options={options} onChange={onChange} />
  const cur = options.find((o) => o.value === value)
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <button className="flex h-[26px] w-full items-center justify-between rounded-md border border-line bg-raised px-2 text-sm text-text hover:border-line-strong data-[state=open]:border-line-strong">
          {cur?.label ?? value}
          <CaretDownIcon size={11} className="text-muted" />
        </button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="start" sideOffset={4} className={menuContent}>
          {options.map((o) => (
            <MenuItem key={o.value} icon={o.value === value ? CheckIcon : undefined} onSelect={() => onChange(o.value)}>
              {o.label}
            </MenuItem>
          ))}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  )
}

// ---- tuş grupları (groupColors) --------------------------------------------------------------------------

const MAX_GROUPS = 12

export function GroupsField({ layer, value, onChange }: { layer: LayerSpec; value: KeyGroup[]; onChange: (v: KeyGroup[]) => void }) {
  const picking = useApp((s) => s.picking)
  const geom = useApp((s) => s.geom)
  const add = () => {
    const used = new Set(value.map((g) => g.color))
    const color = SWATCHES.find((c) => !used.has(c)) ?? '#FFFFFF'
    onChange([...value, { keys: [], color }])
    // yeni grubun tuşlarını hemen seçtir
    window.setTimeout(() => editor.startPicking(layer.id, value.length), 0)
  }
  return (
    <div className="flex flex-col gap-1">
      {value.map((g, i) => {
        const active = picking?.layer === layer.id && picking.group === i
        const ids = expandKeys(g.keys, geom)
        const n = ids.length
        return (
          <div
            key={i}
            className={`flex h-[30px] items-center gap-2 rounded-md border px-1.5 ${active ? 'border-tally/60 bg-tally/5' : 'border-line bg-raised/40'}`}
          >
            <Popover.Root>
              <Popover.Trigger asChild>
                <button aria-label={t('Grup {n} rengi', { n: i + 1 })} className="h-[18px] w-[26px] shrink-0 rounded-xs border border-black/50" style={{ background: g.color }} />
              </Popover.Trigger>
              <Popover.Portal>
                <Popover.Content side="left" align="start" sideOffset={10} collisionPadding={8} className={popover}>
                  <ColorPicker value={g.color} onChange={(c) => onChange(value.map((x, j) => (j === i ? { ...x, color: c } : x)))} />
                </Popover.Content>
              </Popover.Portal>
            </Popover.Root>
            <span className="num min-w-0 flex-1 truncate text-xs text-dim" title={n ? `${t('{n} tuş', { n })}: ${keysTitle(ids, geom)}` : undefined}>
              {n === 0 ? t('tuş yok') : keysSummary(ids, geom)}
            </span>
            <button
              onClick={() => (active ? editor.stopPicking() : editor.startPicking(layer.id, i))}
              className={`flex h-[22px] items-center gap-1 rounded-sm px-1.5 text-xs ${active ? 'text-tally' : 'text-muted hover:bg-hover hover:text-text'}`}
            >
              {active ? <CheckIcon size={12} /> : <SelectionIcon size={13} weight="light" />}
              {active ? t('Bitti') : t('Tuşları seç')}
            </button>
            {value.length > 1 && (
              <IconButton
                icon={XIcon}
                size={12}
                label={t('Grubu sil')}
                className="size-[22px]"
                onClick={() => {
                  if (active) editor.stopPicking()
                  onChange(value.filter((_, j) => j !== i))
                }}
              />
            )}
          </div>
        )
      })}
      {value.length < MAX_GROUPS && (
        <button
          onClick={add}
          className="flex h-[26px] items-center justify-center gap-1.5 rounded-md border border-dashed border-line-strong text-sm text-muted hover:text-text"
        >
          <PlusIcon size={13} />
          {t('Grup ekle')}
        </button>
      )}
    </div>
  )
}

// ---- katmanın tuşları --------------------------------------------------------------------------------------

export function KeysField({ layer }: { layer: LayerSpec }) {
  const geom = useApp((s) => s.geom)
  const groups = useApp((s) => s.catalog.groups)
  const picking = useApp((s) => s.picking)
  const active = picking?.layer === layer.id && picking.group === null
  const kind = active ? 'custom' : selectionKind(layer.keys, geom)
  const n = expandKeys(layer.keys, geom).length
  const choose = (id: string) => {
    if (active) editor.stopPicking()
    editor.update(layer.id, { keys: id === 'all' ? null : id })
  }
  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap gap-1">
        {groups.map((g) => (
          <Chip key={g.id} on={kind === g.id} onClick={() => choose(g.id)}>
            {tx(g.name)}
          </Chip>
        ))}
        <Chip on={kind === 'custom'} onClick={() => (active ? editor.stopPicking() : editor.startPicking(layer.id))}>
          <SelectionIcon size={12} weight="light" />
          {kind === 'custom' ? `${t('Özel')} · ${n}` : t('Özel…')}
        </Chip>
      </div>
      {active ? (
        <div className="flex items-center justify-between gap-2 rounded-md border border-tally/40 bg-tally/5 px-2 py-1.5">
          <span className="text-xs text-dim">{t('Klavyede tıkla ya da kutuyla seç.')}</span>
          <Button primary icon={CheckIcon} onClick={() => editor.stopPicking()}>
            {t('Bitti')}
          </Button>
        </div>
      ) : (
        kind === 'custom' &&
        n === 0 && <span className="text-xs text-muted">{t('Hiç tuş seçili değil: katman görünmez.')}</span>
      )}
    </div>
  )
}

// ---- ayar satırı -----------------------------------------------------------------------------------------

const WIDE = new Set(['palette', 'point', 'groups'])

export function ParamRow({
  label,
  hint,
  wide,
  modified,
  onReset,
  children,
}: {
  label: string
  hint?: string
  wide?: boolean
  modified?: boolean
  onReset?: () => void
  children: ReactNode
}) {
  const text = (
    <span className={`truncate text-sm text-muted ${hint ? 'underline decoration-faint decoration-dotted underline-offset-[3px]' : ''}`}>
      {label}
    </span>
  )
  return (
    <div className={wide ? 'flex flex-col gap-1.5 py-1.5' : 'flex min-h-[32px] items-center gap-3 py-[3px]'}>
      <div className={`flex min-w-0 items-center gap-1 ${wide ? '' : 'w-[96px] shrink-0'}`}>
        {hint ? (
          <Tip label={hint} side="left">
            {text}
          </Tip>
        ) : (
          text
        )}
        {modified && onReset && (
          <Tip label={t('Varsayılana döndür')} side="top">
            <button aria-label={t('Varsayılana döndür')} onClick={onReset} className="shrink-0 rounded-xs p-0.5 text-faint hover:text-tally">
              <ArrowCounterClockwiseIcon size={11} />
            </button>
          </Tip>
        )}
      </div>
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  )
}

/** Şemadan alan: türüne göre doğru kontrol */
export function ParamField({
  p,
  value,
  layer,
  onChange,
}: {
  p: ParamSchema
  value: ParamValue
  layer: LayerSpec
  onChange: (v: ParamValue) => void
}) {
  let control: ReactNode
  switch (p.kind) {
    case 'color':
      control = <ColorField value={value as string} onChange={onChange} />
      break
    case 'palette':
      control = <PaletteField value={value as string[]} min={p.minLen ?? 1} max={p.maxLen ?? 8} onChange={onChange} />
      break
    case 'number':
    case 'int':
      control = <NumberField p={p} value={value as number} onChange={onChange} />
      break
    case 'enum':
      control = <EnumField options={(p.options ?? []).map((o) => ({ ...o, label: tx(o.label) }))} value={value as string} onChange={onChange} />
      break
    case 'bool':
      control = (
        <div className="flex h-[26px] items-center">
          <Toggle checked={Boolean(value)} onChange={onChange} />
        </div>
      )
      break
    case 'angle':
      control = <AngleField value={value as number} unit={p.unit} onChange={onChange} />
      break
    case 'point':
      control = <PointField value={value as number[]} onChange={onChange} />
      break
    case 'groups':
      control = <GroupsField layer={layer} value={value as KeyGroup[]} onChange={onChange} />
      break
  }
  return (
    <ParamRow
      label={tx(p.label)}
      hint={p.hint ? tx(p.hint) : undefined}
      wide={WIDE.has(p.kind)}
      modified={!sameValue(value, p.default)}
      onReset={() => onChange(structuredClone(p.default))}
    >
      {control}
    </ParamRow>
  )
}

export { sameValue }

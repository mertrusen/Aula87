/** Küçük yapı taşları. Davranış Radix'ten, görünüş tamamen bizim. */
import type { Icon } from '@phosphor-icons/react'
import { DropdownMenu, Switch, Tooltip } from 'radix-ui'
import { forwardRef, useRef, useState, type ComponentPropsWithoutRef, type ReactNode } from 'react'
import { getLang } from '../i18n'
import { fmt } from '../lib/format'

/** adımın ondalık basamağı: 0.01 -> 2, 0.5 -> 1, 1 -> 0 */
export function decimals(step: number): number {
  if (step >= 1) return 0
  return Math.min(4, Math.max(0, Math.ceil(-Math.log10(step) - 1e-9)))
}

/** Seçeneklerden biri (ör. karışım modu). Etkin seçenek yükseltilmiş yüzeyle ayrılır, renkle değil. */
export function Segmented<T extends string>({
  value,
  options,
  onChange,
  className = '',
}: {
  value: T
  options: { value: T; label: string }[]
  onChange: (v: T) => void
  className?: string
}) {
  return (
    <div role="radiogroup" className={`flex h-[26px] rounded-md border border-line bg-base p-[2px] ${className}`}>
      {options.map((o) => {
        const on = o.value === value
        return (
          <button
            key={o.value}
            role="radio"
            aria-checked={on}
            onClick={() => onChange(o.value)}
            className={`min-w-0 flex-1 truncate rounded-sm px-1.5 text-sm transition-colors duration-100 ${
              on ? 'bg-hover text-text shadow-[inset_0_0_0_1px_var(--color-line-strong)]' : 'text-muted hover:text-dim'
            }`}
          >
            {o.label}
          </button>
        )
      })}
    </div>
  )
}

type IconButtonProps = ComponentPropsWithoutRef<'button'> & { icon: Icon; label: string; tip?: boolean; active?: boolean; size?: number }

/** Simgeli düğme; adı ipucunda ve erişilebilirlik etiketinde */
export const IconButton = forwardRef<HTMLButtonElement, IconButtonProps>(function IconButton(
  { icon: I, label, tip = true, active = false, size = 16, className = '', ...rest },
  ref,
) {
  const btn = (
    <button
      ref={ref}
      aria-label={label}
      className={`grid size-[26px] shrink-0 place-items-center rounded-md transition-colors duration-100 disabled:pointer-events-none disabled:opacity-35 ${
        active ? 'bg-hover text-text' : 'text-muted hover:bg-hover hover:text-text'
      } ${className}`}
      {...rest}
    >
      <I size={size} weight="light" />
    </button>
  )
  return tip ? (
    <Tip label={label} side="bottom">
      {btn}
    </Tip>
  ) : (
    btn
  )
})

/** Yazılı düğme (ikincil); `primary` tek vurgu rengini kullanır */
export const Button = forwardRef<
  HTMLButtonElement,
  ComponentPropsWithoutRef<'button'> & { icon?: Icon; primary?: boolean; danger?: boolean }
>(function Button({ icon: I, primary = false, danger = false, className = '', children, ...rest }, ref) {
  const tone = primary
    ? 'border-tally/60 bg-tally/15 text-text hover:bg-tally/25'
    : danger
      ? 'border-line-strong text-dim hover:border-[#c98a6b]/70 hover:text-text'
      : 'border-line-strong text-dim hover:bg-hover hover:text-text'
  return (
    <button
      ref={ref}
      className={`inline-flex h-[26px] shrink-0 items-center gap-1.5 rounded-md border px-2.5 text-sm transition-colors duration-100 disabled:pointer-events-none disabled:opacity-40 ${tone} ${className}`}
      {...rest}
    >
      {I && <I size={14} weight="light" />}
      {children}
    </button>
  )
})

/** Seçilebilir çip (tuş grupları, kategoriler). Etkin: amber çerçeve + yazı. */
export function Chip({
  on,
  onClick,
  children,
  title,
}: {
  on: boolean
  onClick: () => void
  children: ReactNode
  title?: string
}) {
  return (
    <button
      aria-pressed={on}
      title={title}
      onClick={onClick}
      className={`inline-flex h-[22px] items-center gap-1 rounded-sm border px-1.5 text-sm transition-colors duration-100 ${
        on ? 'border-tally/70 bg-tally/10 text-text' : 'border-line text-muted hover:border-line-strong hover:text-dim'
      }`}
    >
      {children}
    </button>
  )
}

/** Küçük durum etiketi (Hazır, Düzenlendi, Tepki…) */
export function Badge({ children, tone = 'muted' }: { children: ReactNode; tone?: 'muted' | 'tally' | 'info' }) {
  const c =
    tone === 'tally' ? 'border-tally/50 text-tally' : tone === 'info' ? 'border-info/50 text-info' : 'border-line-strong text-muted'
  return <span className={`label inline-flex h-[16px] items-center rounded-xs border px-1 text-[9px] ${c}`}>{children}</span>
}

// ---- menüler: Radix DropdownMenu, bizim görünüşümüzle ------------------------------------------------

export const menuContent = 'z-50 min-w-[180px] rounded-lg bg-raised p-1 shadow-pop outline-none'
export const menuItem =
  'flex h-[28px] cursor-default items-center gap-2 rounded-md px-2 text-sm text-dim outline-none data-[disabled]:pointer-events-none data-[disabled]:opacity-40 data-[highlighted]:bg-hover data-[highlighted]:text-text'

export function MenuItem({
  icon: I,
  children,
  onSelect,
  disabled,
  hint,
}: {
  icon?: Icon
  children: ReactNode
  onSelect: () => void
  disabled?: boolean
  hint?: string
}) {
  return (
    <DropdownMenu.Item className={menuItem} onSelect={onSelect} disabled={disabled}>
      {I ? <I size={15} weight="light" className="shrink-0 text-muted" /> : <span className="w-[15px]" />}
      <span className="flex-1 truncate">{children}</span>
      {hint && <span className="num text-[10px] text-faint">{hint}</span>}
    </DropdownMenu.Item>
  )
}

export const MenuSeparator = () => <DropdownMenu.Separator className="my-1 h-px bg-line" />

/** sayı biçimi: birim ve ölçekle ("%80", "1,00×", "3,0 sn", "90°") */
export function formatValue(v: number, digits: number, unit?: string): string {
  const n = fmt(v, digits)
  if (!unit) return n
  if (unit === '%') return getLang() === 'en' ? `${n}%` : `%${n}`
  if (unit === '×' || unit === '°') return `${n}${unit}`
  return `${n} ${unit}`
}

export function Label({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <div className={`label ${className}`}>{children}</div>
}

export function Section({
  title,
  aside,
  children,
  className = '',
}: {
  title: string
  aside?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section className={`border-b border-line px-4 pb-4 pt-3 ${className}`}>
      <header className="mb-3 flex h-4 items-center justify-between">
        <Label>{title}</Label>
        {aside}
      </header>
      {children}
    </section>
  )
}

export function Row({ k, children, mono = false }: { k: string; children: ReactNode; mono?: boolean }) {
  return (
    <div className="flex items-center justify-between py-[3px] text-sm">
      <span className="text-muted">{k}</span>
      <span className={mono ? 'num text-xs text-dim' : 'text-dim'}>{children}</span>
    </div>
  )
}

/** Büyük okuma: değer + birim, altında mikro etiket */
export function Readout({ value, unit, caption }: { value: string; unit?: string; caption: string }) {
  return (
    <div className="min-w-0">
      <div className="flex items-baseline gap-1">
        <span className="num text-xl font-medium text-text">{value}</span>
        {unit && <span className="num text-xs text-muted">{unit}</span>}
      </div>
      <div className="label mt-1 text-faint">{caption}</div>
    </div>
  )
}

export type Tone = 'live' | 'sleep' | 'off'

const TONE: Record<Tone, string> = {
  live: 'var(--color-tally)',
  sleep: 'var(--color-info)',
  off: 'var(--color-faint)',
}

/** Durum ışığı: renk tek başına anlam taşımaz, her zaman yazıyla gelir. */
export function Tally({ tone, children, blink = false }: { tone: Tone; children: ReactNode; blink?: boolean }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span
        className="size-[7px] shrink-0 rounded-full"
        style={{
          background: TONE[tone],
          boxShadow: tone === 'live' ? '0 0 0 3px rgb(242 169 59 / 0.14)' : undefined,
          animation: blink ? 'tally-blink 2s ease-in-out infinite' : undefined,
        }}
      />
      <span className="label" style={{ color: tone === 'off' ? 'var(--color-muted)' : TONE[tone] }}>
        {children}
      </span>
    </span>
  )
}

export function Tip({
  label,
  side = 'right',
  children,
}: {
  label: ReactNode
  side?: 'right' | 'left' | 'top' | 'bottom'
  children: ReactNode
}) {
  return (
    <Tooltip.Root>
      <Tooltip.Trigger asChild>{children}</Tooltip.Trigger>
      <Tooltip.Portal>
        <Tooltip.Content
          side={side}
          sideOffset={8}
          className="z-50 rounded-md bg-raised px-2 py-1 text-xs text-text shadow-pop"
        >
          {label}
        </Tooltip.Content>
      </Tooltip.Portal>
    </Tooltip.Root>
  )
}

export function Toggle({
  checked,
  onChange,
  label,
}: {
  checked: boolean
  onChange: (v: boolean) => void
  label?: string
}) {
  return (
    <label className="inline-flex items-center gap-2">
      <Switch.Root
        checked={checked}
        onCheckedChange={onChange}
        className="relative h-[16px] w-[28px] shrink-0 rounded-full border border-line-strong bg-raised transition-colors duration-150 data-[state=checked]:border-tally/70 data-[state=checked]:bg-tally/20"
      >
        <Switch.Thumb className="block size-[10px] translate-x-[2px] rounded-full bg-muted transition-transform duration-150 ease-(--ease-snap) data-[state=checked]:translate-x-[14px] data-[state=checked]:bg-tally" />
      </Switch.Root>
      {label && <span className="text-sm text-dim">{label}</span>}
    </label>
  )
}

/** Sürüklenebilir sayı alanı (Premiere/AE "scrubby"): yatay sürükle = değiştir (Shift: ince ayar),
 *  tıkla = yaz, ok tuşları = adım. */
export function Scrub({
  value,
  min,
  max,
  step = 1,
  format,
  onChange,
  label,
  pxPerStep = 2,
  className = '',
}: {
  value: number
  min: number
  max: number
  step?: number
  format: (v: number) => string
  onChange: (v: number) => void
  label?: string
  pxPerStep?: number
  className?: string
}) {
  const [editing, setEditing] = useState(false)
  const [text, setText] = useState('')
  const drag = useRef<{ x: number; v: number; moved: boolean } | null>(null)
  const digits = decimals(step)
  const clamp = (v: number) => Math.min(max, Math.max(min, Number((Math.round(v / step) * step).toFixed(digits))))
  const frac = (value - min) / (max - min)

  const commit = () => {
    const v = parseFloat(text.replace(',', '.').replace('%', ''))
    if (!Number.isNaN(v)) onChange(clamp(v))
    setEditing(false)
  }

  return (
    <div
      role="slider"
      tabIndex={0}
      aria-valuemin={min}
      aria-valuemax={max}
      aria-valuenow={value}
      aria-label={label}
      className={`relative flex h-[26px] min-w-[112px] items-center justify-between gap-3 overflow-hidden rounded-md border border-line bg-raised px-2 hover:border-line-strong ${className}`}
      style={{ cursor: editing ? 'text' : 'ew-resize' }}
      onPointerDown={(e) => {
        if (editing) return
        e.currentTarget.setPointerCapture(e.pointerId)
        drag.current = { x: e.clientX, v: value, moved: false }
      }}
      onPointerMove={(e) => {
        const d = drag.current
        if (!d) return
        const dx = e.clientX - d.x
        if (Math.abs(dx) > 2) d.moved = true
        if (d.moved) onChange(clamp(d.v + (dx / pxPerStep) * step * (e.shiftKey ? 0.2 : 1)))
      }}
      onPointerUp={() => {
        const d = drag.current
        drag.current = null
        if (d && !d.moved) {
          setText(fmt(value, digits).replace(/\./g, ''))
          setEditing(true)
        }
      }}
      onKeyDown={(e) => {
        if (editing) return
        const k = e.shiftKey ? 10 : 1
        if (e.key === 'ArrowRight' || e.key === 'ArrowUp') onChange(clamp(value + step * k))
        else if (e.key === 'ArrowLeft' || e.key === 'ArrowDown') onChange(clamp(value - step * k))
        else return
        e.preventDefault()
      }}
    >
      {label && <span className="label shrink-0">{label}</span>}
      {editing ? (
        <input
          autoFocus
          className="num w-12 bg-transparent text-right text-sm text-text outline-none"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onBlur={commit}
          onKeyDown={(e) => {
            if (e.key === 'Enter') commit()
            if (e.key === 'Escape') setEditing(false)
          }}
          onFocus={(e) => e.target.select()}
        />
      ) : (
        <span className="num text-sm text-text">{format(value)}</span>
      )}
      <span className="pointer-events-none absolute bottom-0 left-0 h-[2px] bg-tally/80" style={{ width: `${frac * 100}%` }} />
    </div>
  )
}

export function Sparkline({
  values,
  min,
  max,
  length = 120,
  height = 30,
}: {
  values: number[]
  min: number
  max: number
  length?: number
  height?: number
}) {
  const w = 240
  const pts = values.map((v, i) => {
    const x = w - (values.length - 1 - i) * (w / (length - 1))
    const y = height - 2 - ((Math.min(max, Math.max(min, v)) - min) / (max - min)) * (height - 4)
    return `${x.toFixed(1)},${y.toFixed(1)}`
  })
  return (
    <svg viewBox={`0 0 ${w} ${height}`} preserveAspectRatio="none" className="block w-full" style={{ height }}>
      {[0.25, 0.5, 0.75].map((f) => (
        <line key={f} x1={0} x2={w} y1={height * f} y2={height * f} stroke="var(--color-line)" strokeWidth={1} vectorEffect="non-scaling-stroke" />
      ))}
      {pts.length > 1 && (
        <polyline points={pts.join(' ')} fill="none" stroke="var(--color-dim)" strokeWidth={1.25} vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
      )}
      {pts.length > 0 && (
        <circle cx={pts[pts.length - 1].split(',')[0]} cy={pts[pts.length - 1].split(',')[1]} r={2} fill="var(--color-tally)" />
      )}
    </svg>
  )
}

/** Uygulama işareti: tuş kapağı silueti ve altından vuran amber ışık (simge: tools/gen_icons.py, aynı çizim). */
export function BrandMark({ size = 26 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 26 26" fill="none" aria-label="Aula87">
      <path
        d="M6.4 3H19.6L23.4 18.4H2.6Z"
        fill="#232321"
        stroke="#ECEAE4"
        strokeWidth="1.2"
        strokeLinejoin="round"
      />
      <rect x="7.9" y="4.9" width="10.2" height="9.3" rx="1.9" fill="#3E3E39" />
      <rect x="4.6" y="20.6" width="16.8" height="2.4" rx="1.2" fill="#F2A93B" />
    </svg>
  )
}

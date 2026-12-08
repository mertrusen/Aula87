/** Tuş Atama: tuş atamaları (aula87/input/keymap.py). Aula87 açıkken (tepside de) çalışır. İki katman: "Her zaman"
 *  ve "Num Lock açıkken" (ör. sağ blok = numpad; F87'de Num Lock tuşu yok, Win + End açıp kapatır). "Klavyeye yaz" açıkken her zaman katmanındaki atamaların
 *  (medya, tuş kapatma, makro dahil) yazılabilenleri klavyenin hafızasına gider (device/hwkeymap.py, hwmacro.py):
 *  Aula87 kapalıyken de çalışır.
 *
 *  Klavyede bir tuşa tıkla -> sağdaki listeden hedefini seç (tuş, numpad, F13–F24, medya ya da makro). Atanmış
 *  tuşun üstünde hedefi amber yazıyla görünür (yalnızca renkle değil: yazı ve köşe işareti de var; makroda şimşek). */
import {
  ArrowCounterClockwiseIcon,
  CheckIcon,
  CpuIcon,
  KeyboardIcon,
  LightningIcon,
  MagnifyingGlassIcon,
  ProhibitIcon,
  XIcon,
} from '@phosphor-icons/react'
import { memo, useEffect, useMemo, useState } from 'react'
import type { KeyMapping, Macro } from '../bridge/types'
import { TopBar } from '../components/TopBar'
import { Button, Segmented, Tally, Toggle } from '../components/ui'
import { t, tx } from '../i18n'
import type { Geometry } from '../lib/geometry'
import { keyName, LOCKED, MACRO, targetName, TRANSLATED, VIRTUAL_GROUPS, type Target } from '../lib/keynames'
import { resolveLegends, type LegendSet } from '../lib/legends'
import { actions, useApp } from '../store/app'

type LayerId = 'base' | 'num'

const WIN_KEYS = new Set(['MetaLeft', 'MetaRight'])
const EMPTY = new Set<string>()

/** hazır ayar: Num Lock açıkken sağ blok numpad (arka uçtaki keymap.NUMPAD_LAYER ile aynı) */
const NUMPAD_LAYER: KeyMapping = {
  PrintScreen: 'Numpad7',
  ScrollLock: 'Numpad8',
  Pause: 'Numpad9',
  Insert: 'Numpad4',
  Home: 'Numpad5',
  PageUp: 'Numpad6',
  Delete: 'Numpad1',
  End: 'Numpad2',
  PageDown: 'Numpad3',
  ArrowUp: 'Numpad0',
  ArrowLeft: 'NumpadDecimal',
  ArrowDown: 'NumpadAdd',
  ArrowRight: 'NumpadEnter',
}

// ---- klavye ------------------------------------------------------------------------------------------------

const U = 60
const PAD = 0.3

const KeymapBoard = memo(function KeymapBoard({
  geom,
  set,
  mapping,
  macros,
  layer,
  selected,
  onSelect,
}: {
  geom: Geometry
  set: LegendSet
  mapping: KeyMapping
  macros: Macro[]
  layer: LayerId
  selected: string | null
  onSelect: (id: string | null) => void
}) {
  const [hover, setHover] = useState<string | null>(null)
  return (
    <svg
      viewBox={`${-PAD * U} ${-PAD * U} ${(geom.width + PAD * 2) * U} ${(geom.height + PAD * 2) * U}`}
      className="block w-full select-none"
      onPointerLeave={() => setHover(null)}
    >
      <rect
        x={-PAD * U}
        y={-PAD * U}
        width={(geom.width + PAD * 2) * U}
        height={(geom.height + PAD * 2) * U}
        rx={0.3 * U}
        fill="#1A1A19"
        stroke="#33332F"
        strokeWidth={1.5}
      />
      {geom.keys.map((k) => {
        const locked = LOCKED.has(k.id)
        const trigger = layer === 'num' && WIN_KEYS.has(k.id)
        const mapped = k.id in mapping
        const off = mapped && mapping[k.id] === ''
        const sel = selected === k.id
        const hov = hover === k.id && !locked && !trigger
        const x = (k.x + 0.05) * U
        const y = (k.y + 0.05) * U
        const w = (k.w - 0.1) * U
        const h = (k.h - 0.1) * U
        const own = keyName(k, set)
        const stroke = sel ? '#F2A93B' : trigger ? '#6FA8DC' : mapped ? 'rgb(242 169 59 / 0.55)' : hov ? '#4A4A44' : '#0B0B0A'
        const fill = trigger ? 'rgb(111 168 220 / 0.10)' : mapped && !off ? 'rgb(242 169 59 / 0.10)' : '#262624'
        return (
          <g
            key={k.id}
            onPointerEnter={() => setHover(k.id)}
            onClick={() => !locked && !trigger && onSelect(sel ? null : k.id)}
            style={{ cursor: locked || trigger ? 'default' : 'pointer' }}
            opacity={locked ? 0.35 : 1}
          >
            <rect x={x} y={y} width={w} height={h} rx={0.1 * U} fill={fill} stroke={stroke} strokeWidth={sel ? 3 : 1.5} />
            {mapped || trigger ? (
              <>
                {/* asıl tuşun adı köşede küçük, hedef ortada */}
                <text
                  x={x + 0.1 * U}
                  y={y + 0.17 * U}
                  style={{ font: `500 ${0.15 * U}px Barlow` }}
                  fill="#8E8B84"
                  dominantBaseline="central"
                >
                  {own.length > 6 ? own.slice(0, 6) : own}
                </text>
                {trigger ? (
                  // Win + End = Num Lock: iki satır (tuşa sığsın)
                  <text
                    x={x + w / 2}
                    y={y + h / 2 + 0.02 * U}
                    textAnchor="middle"
                    style={{ font: `600 ${0.13 * U}px "Barlow Semi Condensed"`, letterSpacing: '0.02em' }}
                    fill="#6FA8DC"
                  >
                    <tspan x={x + w / 2}>+ END</tspan>
                    <tspan x={x + w / 2} dy={0.15 * U}>
                      NUM LOCK
                    </tspan>
                  </text>
                ) : (
                  <text
                    x={x + w / 2}
                    y={y + h / 2 + 0.07 * U}
                    textAnchor="middle"
                    dominantBaseline="central"
                    style={{ font: `600 ${0.2 * U}px "Barlow Semi Condensed"`, letterSpacing: '0.02em' }}
                    fill={off ? '#8E8B84' : '#F2A93B'}
                  >
                    {off ? '⦸' : targetName(mapping[k.id], geom, set, macros, true)}
                  </text>
                )}
                {mapped && !off && !mapping[k.id].startsWith(MACRO) && (
                  <circle cx={x + w - 0.13 * U} cy={y + 0.13 * U} r={0.05 * U} fill="#F2A93B" />
                )}
                {/* makro: köşede şimşek (yalnızca renkle değil, biçimle de ayrılsın) */}
                {mapped && mapping[k.id].startsWith(MACRO) && (
                  <path
                    d={`M${x + w - 0.1 * U} ${y + 0.06 * U} l${-0.08 * U} ${0.11 * U} h${0.06 * U} l${-0.03 * U} ${0.09 * U} l${0.09 * U} ${-0.12 * U} h${-0.06 * U} z`}
                    fill="#F2A93B"
                  />
                )}
              </>
            ) : (
              <text
                x={x + w / 2}
                y={y + h / 2}
                textAnchor="middle"
                dominantBaseline="central"
                style={{ font: `500 ${(own.length > 2 ? 0.16 : 0.24) * U}px Barlow` }}
                fill={sel ? '#ECEAE4' : '#77746C'}
              >
                {own}
              </text>
            )}
          </g>
        )
      })}
    </svg>
  )
})

// ---- hedef seçici ------------------------------------------------------------------------------------------

function TargetButton({ label, on, onClick }: { label: string; on: boolean; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      aria-pressed={on}
      className={`flex h-[28px] min-w-0 items-center justify-between gap-1 rounded-md border px-2 text-left text-sm transition-colors duration-100 ${
        on ? 'border-tally/70 bg-tally/10 text-text' : 'border-line text-dim hover:border-line-strong hover:text-text'
      }`}
    >
      <span className="truncate">{label}</span>
      {on && <CheckIcon size={12} weight="bold" className="shrink-0 text-tally" />}
    </button>
  )
}

function TargetPicker({
  geom,
  set,
  macros,
  source,
  current,
  layer,
  onPick,
}: {
  geom: Geometry
  set: LegendSet
  macros: Macro[]
  source: string
  current: string | undefined
  layer: LayerId
  onPick: (target: string | null) => void
}) {
  const [query, setQuery] = useState('')
  useEffect(() => setQuery(''), [source])
  const q = query.trim().toLocaleLowerCase()
  const match = (it: Target) => !q || it.label.toLocaleLowerCase().includes(q) || it.id.toLocaleLowerCase().includes(q)

  const physical: Target[] = useMemo(
    () => geom.keys.filter((k) => !LOCKED.has(k.id) && k.id !== source).map((k) => ({ id: k.id, label: keyName(k, set) })),
    [geom, set, source],
  )
  const groups = [
    // makrolar en üstte: adları uzun, iki sütun
    { title: t('Makrolar'), wide: true, items: macros.map((m) => ({ id: MACRO + m.id, label: m.name })).filter(match) },
    ...VIRTUAL_GROUPS.map((g, i) => ({
      title: t(g.title),
      wide: i === 2, // medya adları uzun: iki sütun
      items: g.items.map((it) => ({ ...it, label: TRANSLATED.has(it.id) ? t(it.label) : it.label })).filter(match),
    })),
    { title: t('Klavye tuşları'), wide: false, items: physical.filter(match) },
  ].filter((g) => g.items.length)

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex gap-2 px-4 pb-3">
        <Button icon={ArrowCounterClockwiseIcon} disabled={current === undefined} onClick={() => onPick(null)}>
          {t('Atamayı kaldır')}
        </Button>
        {layer === 'base' && (
          <Button icon={ProhibitIcon} disabled={current === ''} onClick={() => onPick('')}>
            {t('Tuşu kapat')}
          </Button>
        )}
      </div>
      <div className="px-4 pb-2">
        <label className="flex h-[28px] items-center gap-2 rounded-md border border-line bg-base px-2 focus-within:border-line-strong">
          <MagnifyingGlassIcon size={14} weight="light" className="text-faint" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t('Hedef tuş ara')}
            className="min-w-0 flex-1 bg-transparent text-sm text-text outline-none placeholder:text-faint"
          />
        </label>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-4 pb-4">
        {groups.map((g) => (
          <div key={g.title} className="mt-3 first:mt-1">
            <div className="label mb-1.5 text-faint">{g.title}</div>
            <div className={`grid gap-1.5 ${g.wide ? 'grid-cols-2' : 'grid-cols-3'}`}>
              {g.items.map((it) => (
                <TargetButton key={it.id} label={it.label} on={current === it.id} onClick={() => onPick(it.id)} />
              ))}
            </div>
          </div>
        ))}
        {!groups.length && <div className="mt-4 text-sm text-muted">{t('Eşleşen tuş yok.')}</div>}
        {!macros.length && !q && (
          <button
            onClick={() => actions.setPage('macros')}
            className="mt-4 flex items-center gap-1.5 text-left text-xs text-muted hover:text-text"
          >
            <LightningIcon size={13} weight="light" />
            {t('Bu tuşa makro atamak için önce Makrolar sayfasında bir makro oluştur.')}
          </button>
        )}
      </div>
    </div>
  )
}

/** seçim yokken: bu katmandaki atamaların listesi */
function MappingList({
  geom,
  set,
  mapping,
  macros,
  onKeyboard,
  onSelect,
  onRemove,
}: {
  geom: Geometry
  set: LegendSet
  mapping: KeyMapping
  macros: Macro[]
  /** klavyenin hafızasındaki atamalar (yazılmıyorsa boş) */
  onKeyboard: Set<string>
  onSelect: (id: string) => void
  onRemove: (id: string) => void
}) {
  const rows = geom.keys.filter((k) => k.id in mapping)
  if (!rows.length)
    return (
      <div className="px-4 py-2 text-sm leading-[19px] text-muted">
        {t('Bu katmanda atama yok. Klavyede bir tuşa tıkla, sonra yerine ne yazacağını seç.')}
      </div>
    )
  return (
    <div className="min-h-0 flex-1 overflow-y-auto px-4 pb-4">
      {rows.map((k) => (
        <div key={k.id} className="group flex h-[30px] items-center gap-2 border-b border-line text-sm">
          <button onClick={() => onSelect(k.id)} className="flex min-w-0 flex-1 items-center gap-2 text-left">
            <span className="w-[86px] truncate text-dim">{keyName(k, set)}</span>
            <span className="text-faint">→</span>
            {mapping[k.id].startsWith(MACRO) && <LightningIcon size={12} weight="fill" className="shrink-0 text-tally" />}
            <span className="truncate text-tally">{targetName(mapping[k.id], geom, set, macros)}</span>
            {onKeyboard.has(k.id) && (
              <span className="ml-auto flex shrink-0 items-center gap-1 pr-1 text-xs text-info" title={t('Klavyenin hafızasında')}>
                <CpuIcon size={12} weight="light" />
                {t('klavyede')}
              </span>
            )}
          </button>
          <button
            onClick={() => onRemove(k.id)}
            aria-label={t('Atamayı kaldır')}
            className="grid size-[22px] place-items-center rounded-sm text-faint hover:bg-hover hover:text-text"
          >
            <XIcon size={12} weight="bold" />
          </button>
        </div>
      ))}
    </div>
  )
}

// ---- sayfa -------------------------------------------------------------------------------------------------

export function Keymap() {
  const geom = useApp((s) => s.geom)
  const km = useApp((s) => s.keymap)
  const macros = useApp((s) => s.macros.macros)
  const set = useApp((s) => resolveLegends(s.settings))
  const [layer, setLayer] = useState<LayerId>('num')
  const [selected, setSelected] = useState<string | null>(null)
  const field = layer === 'num' ? 'winLayer' : 'remap'
  const mapping = km[field]

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setSelected(null)
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const save = (next: KeyMapping) => void actions.setKeymap({ [field]: next })
  const assign = (src: string, dst: string | null) => {
    const next = { ...mapping }
    if (dst === null || dst === src) delete next[src]
    else next[src] = dst
    save(next)
  }
  const switchLayer = (l: LayerId) => {
    setLayer(l)
    if (l === 'num' && selected && WIN_KEYS.has(selected)) setSelected(null)
  }

  const total = Object.keys(km.remap).length + Object.keys(km.winLayer).length
  const onKeyboard = useMemo(() => new Set(km.keyboard.keys), [km.keyboard.keys])
  // hepsi klavyedeyse kanca hiç kurulmaz: bu da çalışıyor demek
  const allOnKeyboard = km.enabled && total > 0 && onKeyboard.size === total && !km.keyboard.offline
  const status = km.active || allOnKeyboard ? (
    <Tally tone="live">{allOnKeyboard ? t('Klavyede') : t('Çalışıyor')}</Tally>
  ) : !km.available ? (
    <Tally tone="sleep">{t('Önizleme: kanca yok')}</Tally>
  ) : (
    <Tally tone="off">{!km.enabled ? t('Kapalı') : total ? t('Başlatılamadı') : t('Atama yok')}</Tally>
  )
  const hw = km.keyboard
  const hwNote = !km.onKeyboard
    ? t('Klavyeye yaz açılırsa bu atamalar (makrolar dahil) klavyenin hafızasına yazılır ve Aula87 kapalıyken de çalışır. Resmi uygulamayla klavyeye yazdığın atamaların ve makroların yerine geçer.')
    : !hw.supported
      ? t('Kablolu bağlantıda klavyeye yazılamıyor: bu komutun kablolu karşılığı bilinmiyor. Alıcıyla bağlanınca yazılır.')
      : hw.error
        ? tx(hw.error)
        : hw.pending
          ? t('Klavyeye yazılıyor…')
          : t('Klavyede olanlar Aula87 kapalıyken de çalışır. Num Lock katmanında da kullanılan tuşlar, End (Win + End) ve klavyeye yazılamayan makrolar (aç/kapat kipi, metin, medya tuşu) yazılımda kalır.')
  const selKey = selected ? geom.byId.get(selected) : undefined

  return (
    <>
      <TopBar title={t('Tuş Atama')} />
      <div className="flex min-h-0 flex-1 bg-stage">
        <div className="flex min-w-0 flex-1 flex-col overflow-y-auto">
          <div className="flex flex-wrap items-center gap-3 border-b border-line px-5 py-3">
            <Segmented<LayerId>
              className="w-[300px]"
              value={layer}
              options={[
                { value: 'num', label: t('Num Lock açıkken') },
                { value: 'base', label: t('Her zaman') },
              ]}
              onChange={switchLayer}
            />
            {layer === 'num' ? (
              <Button icon={KeyboardIcon} onClick={() => save({ ...mapping, ...NUMPAD_LAYER })}>
                {t('Sağ blok numpad olsun')}
              </Button>
            ) : null}
            <Button icon={ArrowCounterClockwiseIcon} disabled={!Object.keys(mapping).length} onClick={() => save({})}>
              {t('Bu katmanı temizle')}
            </Button>
            {layer === 'base' && (
              <Toggle
                checked={km.onKeyboard}
                onChange={(onKeyboard) => void actions.setKeymap({ onKeyboard })}
                label={t('Klavyeye yaz')}
              />
            )}
            <div className="flex-1" />
            {status}
            <Toggle checked={km.enabled} onChange={(enabled) => void actions.setKeymap({ enabled })} label={t('Atamalar açık')} />
          </div>

          <div className="px-8 pb-4 pt-6">
            <div className="mx-auto max-w-[1100px]">
              <KeymapBoard
                geom={geom}
                set={set}
                mapping={mapping}
                macros={macros}
                layer={layer}
                selected={selected}
                onSelect={setSelected}
              />
              <p className="mt-3 text-sm text-muted">
                {layer === 'num'
                  ? t('Win + End Num Lock’u açar ve kapatır (F87’de Num Lock tuşu yok). Num Lock açıkken atanmış tuşlar hedefini yazar ve klavyede amber yanar, kapalıyken kendi işini yapar. Win ile birlikte basılınca da kendi işini yapar: Win+ok ile pencere yerleştirme çalışır.')
                  : t('Bu atamalar her zaman geçerli: tuş basıldığında yerine hedefi yazılır. Tuşu kapatırsan hiçbir şey yazmaz.')}
              </p>
              {layer === 'base' && (
                <p className={`mt-1.5 flex items-start gap-1.5 text-sm ${km.onKeyboard && hw.error ? 'text-tally' : 'text-muted'}`}>
                  <CpuIcon size={15} weight="light" className={`mt-0.5 shrink-0 ${km.onKeyboard ? 'text-info' : 'text-faint'}`} />
                  <span>{hwNote}</span>
                </p>
              )}
            </div>
          </div>

          <div className="mt-auto px-8 pb-6">
            <div className="mx-auto grid max-w-[1100px] grid-cols-2 gap-x-8 gap-y-1.5 border-t border-line pt-4 text-xs leading-[17px] text-muted">
              <p>{t('Aula87 açıkken çalışır, tepsideyken de. Klavyeye yazılanlar dışındakiler uygulama kapanınca çalışmaz.')}</p>
              <p>{t('Num rakamlarına yapılan atamalar (klavyedekiler dahil) yalnızca Num Lock açıkken rakam yazar: Win + End ile aç.')}</p>
              <p>{t('Yönetici olarak açılmış pencerelerde atamalar çalışmaz, tuşlar normal yazar. Fn tuşu klavyenin içinde işlenir, atanamaz.')}</p>
              <p>{t('Acil kapatma: Ctrl+Alt+Shift+Pause bütün atamaları kapatır.')}</p>
            </div>
          </div>
        </div>

        <aside className="flex w-[340px] shrink-0 flex-col border-l border-line bg-panel">
          {selKey ? (
            <>
              <header className="px-4 pb-3 pt-4">
                <div className="label text-faint">{layer === 'num' ? t('Num Lock açıkken bu tuş') : t('Bu tuş')}</div>
                <div className="mt-1.5 flex items-baseline gap-2">
                  <span className="text-xl font-medium text-text">{keyName(selKey, set)}</span>
                  <span className="text-faint">→</span>
                  <span className={`text-xl font-medium ${selKey.id in mapping ? 'text-tally' : 'text-muted'}`}>
                    {selKey.id in mapping ? targetName(mapping[selKey.id], geom, set, macros) : t('normal')}
                  </span>
                </div>
              </header>
              <TargetPicker
                geom={geom}
                set={set}
                macros={macros}
                source={selKey.id}
                current={mapping[selKey.id]}
                layer={layer}
                onPick={(dst) => assign(selKey.id, dst)}
              />
            </>
          ) : (
            <>
              <header className="px-4 pb-2 pt-4">
                <div className="label text-faint">{layer === 'num' ? t('Num Lock katmanı') : t('Her zaman geçerli')}</div>
                <div className="mt-1 text-sm text-dim">
                  {t('{n} atama', { n: Object.keys(mapping).length })}
                </div>
              </header>
              <MappingList
                geom={geom}
                set={set}
                mapping={mapping}
                macros={macros}
                onKeyboard={layer === 'base' ? onKeyboard : EMPTY}
                onSelect={setSelected}
                onRemove={(id) => assign(id, null)}
              />
            </>
          )}
        </aside>
      </div>
    </>
  )
}

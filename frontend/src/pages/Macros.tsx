/** Makrolar (aula87/input/macros.py). Kaydet ya da adım adım yaz, sonra Tuş Atama'da bir tuşa ata. Aula87 açıkken
 *  çalışır (tepside de); "Klavyeye yaz" açıksa yazılabilenler klavyenin hafızasına gider (device/hwmacro.py).
 *
 *  Kayıt sayfanın içinde yapılır (KeyboardEvent.code = tuş kimliği, arka uçla aynı ad): bastığın tuşlar başka bir
 *  programa gitmez, kayıt sırasında sayfa da onlara tepki vermez. */
import {
  ArrowCounterClockwiseIcon,
  ArrowDownIcon,
  ArrowUpIcon,
  CaretDownIcon,
  CpuIcon,
  HourglassMediumIcon,
  InfoIcon,
  KeyboardIcon,
  LightningIcon,
  PlayIcon,
  PlusIcon,
  RecordIcon,
  StopIcon,
  TextTIcon,
  TrashIcon,
  WarningIcon,
} from '@phosphor-icons/react'
import { DropdownMenu } from 'radix-ui'
import { useEffect, useRef, useState } from 'react'
import type { KeymapState, Macro, MacroMode, MacroStep } from '../bridge/types'
import { TopBar } from '../components/TopBar'
import { Button, IconButton, Label, Segmented, Tally, Toggle, menuContent, menuItem, Scrub } from '../components/ui'
import { t, tk, tx } from '../i18n'
import type { Geometry } from '../lib/geometry'
import { anyKeyName, isMacroKey, keyName, MACRO, TRANSLATED, VIRTUAL_GROUPS } from '../lib/keynames'
import { resolveLegends, type LegendSet } from '../lib/legends'
import { actions, useApp } from '../store/app'

const MAX_STEPS = 400 // arka uçtaki macros.MAX_STEPS
const MAX_WAIT = 60000

const MODES: { value: MacroMode; label: string; hint: string }[] = [
  { value: 'once', label: tk('Bir kez'), hint: tk('Tuşa basınca bir kez oynar (tekrar sayısı kadar).') },
  { value: 'hold', label: tk('Basılı tuttukça'), hint: tk('Tuş basılı kaldıkça baştan tekrarlar; bırakınca o tur bitince durur.') },
  { value: 'toggle', label: tk('Aç / kapat'), hint: tk('Basınca tekrarlamaya başlar; bir daha basınca o tur bitince durur.') },
]

// ---- kayıt ---------------------------------------------------------------------------------------------------

type KeyEv = { code: string; down: boolean; t: number }

/** Kaydedilen tuş olaylarını adımlara çevirir. Art arda bas-bırak tek adım ("tap") olur; gecikmeler istenirse
 *  10 ms'ye yuvarlanıp "wait" olarak girer. Kayıt bitince basılı kalan tuşlar bırakılır. */
export function toSteps(evs: KeyEv[], delays: boolean): MacroStep[] {
  const raw: MacroStep[] = []
  let prev: number | null = null
  for (const ev of evs) {
    if (delays && prev !== null) {
      const ms = Math.min(MAX_WAIT, Math.round((ev.t - prev) / 10) * 10)
      if (ms > 0) raw.push({ t: 'wait', ms })
    }
    raw.push({ t: ev.down ? 'down' : 'up', key: ev.code })
    prev = ev.t
  }
  const out: MacroStep[] = []
  const held = new Set<string>()
  for (let i = 0; i < raw.length; i++) {
    const s = raw[i]
    if (s.t === 'down') {
      const [a, b] = [raw[i + 1], raw[i + 2]]
      const skip = a?.t === 'up' && a.key === s.key ? 1 : a?.t === 'wait' && b?.t === 'up' && b.key === s.key ? 2 : 0
      if (skip) {
        out.push({ t: 'tap', key: s.key })
        i += skip
        continue
      }
      held.add(s.key)
    } else if (s.t === 'up') held.delete(s.key)
    out.push(s)
  }
  for (const key of held) out.push({ t: 'up', key })
  return out
}

type RecMode = 'record' | 'chord' | 'single'

/** Sayfanın içinde tuş kaydı. record: "bitir"e kadar; chord: bir kısayol (bütün tuşlar bırakılınca biter);
 *  single: tek tuş (adımın tuşunu değiştirmek için). Pencere odağı kaybedince kayıt biter. */
function useRecorder(valid: (code: string) => boolean, onDone: (evs: KeyEv[], mode: RecMode) => void) {
  const [mode, setMode] = useState<RecMode | null>(null)
  const [count, setCount] = useState(0)
  const finish = useRef<() => void>(() => {})
  const done = useRef(onDone)
  done.current = onDone
  const validRef = useRef(valid)
  validRef.current = valid

  useEffect(() => {
    if (!mode) return
    const evs: KeyEv[] = []
    const held = new Set<string>()
    let closed = false
    setCount(0)
    ;(document.activeElement as HTMLElement | null)?.blur()
    finish.current = () => {
      if (closed) return
      closed = true
      setMode(null)
      done.current(evs, mode)
    }
    const onKey = (e: KeyboardEvent) => {
      e.preventDefault()
      e.stopPropagation()
      if (e.repeat || !validRef.current(e.code)) return
      const down = e.type === 'keydown'
      if (down) held.add(e.code)
      else if (!held.delete(e.code)) return // kayıttan önce basılmış tuşun bırakılışı
      evs.push({ code: e.code, down, t: performance.now() })
      setCount(evs.length)
      if ((mode === 'single' && down) || (mode === 'chord' && !down && !held.size) || evs.length >= MAX_STEPS * 2)
        finish.current()
    }
    const onBlur = () => finish.current()
    window.addEventListener('keydown', onKey, true)
    window.addEventListener('keyup', onKey, true)
    window.addEventListener('blur', onBlur)
    return () => {
      closed = true
      window.removeEventListener('keydown', onKey, true)
      window.removeEventListener('keyup', onKey, true)
      window.removeEventListener('blur', onBlur)
    }
  }, [mode])

  return { mode, count, start: setMode, stop: () => finish.current(), cancel: () => setMode(null) }
}

// ---- yardımcılar -------------------------------------------------------------------------------------------

/** makronun atandığı tuşlar: "Win + Ins", "CapsLock" */
function bindings(id: string, km: KeymapState, geom: Geometry, set: LegendSet): string[] {
  const name = (src: string) => {
    const k = geom.byId.get(src)
    return k ? keyName(k, set) : src
  }
  return [
    ...Object.entries(km.winLayer)
      .filter(([, dst]) => dst === MACRO + id)
      .map(([src]) => `Win + ${name(src)}`),
    ...Object.entries(km.remap)
      .filter(([, dst]) => dst === MACRO + id)
      .map(([src]) => name(src)),
  ]
}

function stuckKeys(steps: MacroStep[]): string[] {
  const held: string[] = []
  for (const s of steps) {
    if (s.t === 'down' && !held.includes(s.key)) held.push(s.key)
    else if (s.t === 'up' && held.includes(s.key)) held.splice(held.indexOf(s.key), 1)
  }
  return held
}

function nextName(macros: Macro[]): string {
  const names = new Set(macros.map((m) => m.name))
  for (let n = 1; ; n++) {
    const name = t('Makro {n}', { n })
    if (!names.has(name)) return name
  }
}

// ---- adımlar -----------------------------------------------------------------------------------------------

function StepRow({
  step,
  index,
  count,
  geom,
  set,
  capturing,
  autoFocus,
  onChange,
  onMove,
  onRemove,
  onCapture,
}: {
  step: MacroStep
  index: number
  count: number
  geom: Geometry
  set: LegendSet
  capturing: boolean
  autoFocus: boolean
  onChange: (s: MacroStep) => void
  onMove: (dir: -1 | 1) => void
  onRemove: () => void
  onCapture: () => void
}) {
  let body
  if (step.t === 'wait') {
    body = (
      <>
        <HourglassMediumIcon size={15} weight="light" className="shrink-0 text-muted" />
        <span className="w-[88px] shrink-0 text-sm text-dim">{t('Bekle')}</span>
        <Scrub
          className="w-[150px]"
          value={step.ms}
          min={0}
          max={MAX_WAIT}
          step={10}
          pxPerStep={1}
          format={(v) => `${v} ms`}
          onChange={(ms) => onChange({ t: 'wait', ms })}
          label={t('Süre')}
        />
      </>
    )
  } else if (step.t === 'text') {
    body = (
      <>
        <TextTIcon size={15} weight="light" className="shrink-0 text-muted" />
        <span className="w-[88px] shrink-0 text-sm text-dim">{t('Yaz')}</span>
        <input
          autoFocus={autoFocus}
          value={step.text}
          maxLength={1000}
          onChange={(e) => onChange({ t: 'text', text: e.target.value })}
          placeholder={t('Yazılacak metin')}
          className="h-[26px] min-w-0 flex-1 rounded-md border border-line bg-base px-2 text-sm text-text outline-none placeholder:text-faint focus:border-line-strong"
        />
      </>
    )
  } else {
    body = (
      <>
        <KeyboardIcon size={15} weight="light" className="shrink-0 text-muted" />
        <Segmented<'tap' | 'down' | 'up'>
          className="w-[210px] shrink-0"
          value={step.t}
          options={[
            { value: 'tap', label: t('Bas-bırak') },
            { value: 'down', label: t('Bas') },
            { value: 'up', label: t('Bırak') },
          ]}
          onChange={(kind) => onChange({ t: kind, key: step.key })}
        />
        <button
          onClick={onCapture}
          title={t('Tuşu değiştirmek için tıkla, sonra yeni tuşa bas')}
          className={`flex h-[26px] min-w-[64px] items-center justify-center rounded-md border px-2.5 text-sm transition-colors duration-100 ${
            capturing
              ? 'border-tally bg-tally/10 text-tally'
              : 'border-line-strong bg-raised text-text shadow-[0_1px_0_#0B0B0A] hover:border-tally/60'
          }`}
        >
          {capturing ? t('Tuşa bas…') : anyKeyName(step.key, geom, set)}
        </button>
      </>
    )
  }
  return (
    <div className="group flex h-[40px] items-center gap-3 border-b border-line px-6">
      <span className="num w-6 shrink-0 text-right text-xs text-faint">{index + 1}</span>
      {body}
      <div className="flex-1" />
      <div className="flex opacity-60 transition-opacity group-hover:opacity-100">
        <IconButton icon={ArrowUpIcon} label={t('Yukarı taşı')} size={14} disabled={index === 0} onClick={() => onMove(-1)} />
        <IconButton icon={ArrowDownIcon} label={t('Aşağı taşı')} size={14} disabled={index === count - 1} onClick={() => onMove(1)} />
        <IconButton icon={TrashIcon} label={t('Adımı sil')} size={14} onClick={onRemove} />
      </div>
    </div>
  )
}

function SpecialKeyMenu({ onPick }: { onPick: (id: string) => void }) {
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <Button icon={PlusIcon}>
          {t('Özel tuş')}
          <CaretDownIcon size={11} className="text-faint" />
        </Button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content className={`${menuContent} max-h-[380px] w-[260px] overflow-y-auto`} sideOffset={4} align="start">
          {VIRTUAL_GROUPS.map((g) => (
            <div key={g.title}>
              <div className="label px-2 pb-1 pt-2 text-faint">{t(g.title)}</div>
              <div className="grid grid-cols-2">
                {g.items.map((it) => (
                  <DropdownMenu.Item key={it.id} className={menuItem} onSelect={() => onPick(it.id)}>
                    <span className="truncate">{TRANSLATED.has(it.id) ? t(it.label) : it.label}</span>
                  </DropdownMenu.Item>
                ))}
              </div>
            </div>
          ))}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  )
}

// ---- düzenleyici -------------------------------------------------------------------------------------------

/** Makro klavyenin hafızasında mı, değilse neden (durum yalnız renkle değil, simge ve yazıyla). */
function HwNote({ hw, bound, onKeyboard }: { hw?: MacroHw; bound: boolean; onKeyboard: boolean }) {
  let text: string
  let on = false
  if (hw?.on) {
    on = true
    text = t('Klavyenin hafızasında: Aula87 kapalıyken de çalışır.')
  } else if (hw?.why) {
    text = t('Klavyeye yazılamaz ({why}): yalnızca Aula87 açıkken çalışır.', { why: tx(hw.why) })
  } else if (!bound) {
    text = t('Bir tuşa atanıp Tuş Atama’da “Klavyeye yaz” açılırsa klavyenin hafızasına yazılır.')
  } else if (!onKeyboard) {
    text = t('Tuş Atama’da “Klavyeye yaz” açılırsa klavyenin hafızasına yazılır ve Aula87 kapalıyken de çalışır.')
  } else {
    text = t('Bu tuşta yazılımda kalıyor (Num Lock katmanı ya da yazılımdaki bir atamayla çakışıyor): yalnızca Aula87 açıkken çalışır.')
  }
  const I = on ? CpuIcon : InfoIcon
  return (
    <p className={`mt-2 flex max-w-[460px] items-start gap-1.5 text-xs leading-[16px] ${on ? 'text-info' : 'text-muted'}`}>
      <I size={13} weight="light" className="mt-px shrink-0" />
      <span>{text}</span>
    </p>
  )
}

type MacroHw = { on: boolean; why: string | null }

function Editor({ macro, running, available }: { macro: Macro; running: boolean; available: boolean }) {
  const geom = useApp((s) => s.geom)
  const km = useApp((s) => s.keymap)
  const hw = useApp((s) => s.macros.keyboard?.[macro.id])
  const set = useApp((s) => resolveLegends(s.settings))
  const [delays, setDelays] = useState(true)
  const [confirm, setConfirm] = useState(false)
  const [focusLast, setFocusLast] = useState(false)
  const target = useRef<number | null>(null)
  const area = useRef<HTMLTextAreaElement>(null)
  const steps = macro.steps
  const save = (next: MacroStep[]) => actions.editMacro(macro.id, { steps: next.slice(0, MAX_STEPS) })

  const rec = useRecorder(
    (code) => isMacroKey(code, geom),
    (evs, mode) => {
      if (mode === 'single') {
        const i = target.current
        target.current = null
        const s = i !== null ? steps[i] : undefined
        if (evs.length && s && s.t !== 'wait' && s.t !== 'text')
          save(steps.map((x, j) => (j === i ? { t: s.t, key: evs[0].code } : x)))
        return
      }
      const add = toSteps(evs, mode === 'record' && delays)
      if (add.length) save([...steps, ...add])
    },
  )
  const recording = rec.mode === 'record'
  const bound = bindings(macro.id, km, geom, set)
  const stuck = stuckKeys(steps)
  const mode = MODES.find((m) => m.value === macro.mode) ?? MODES[0]

  const tryIt = async () => {
    area.current?.focus()
    await actions.playMacro(macro.id)
  }

  return (
    <div className="flex min-w-0 flex-1 flex-col overflow-y-auto">
      {/* başlık */}
      <div className="flex items-center gap-3 border-b border-line px-6 py-3">
        <input
          value={macro.name}
          maxLength={60}
          aria-label={t('Makro adı')}
          onChange={(e) => actions.editMacro(macro.id, { name: e.target.value })}
          onBlur={(e) => {
            if (e.target.value.trim()) return
            const others = useApp.getState().macros.macros.filter((m) => m.id !== macro.id)
            actions.editMacro(macro.id, { name: nextName(others) })
          }}
          className="h-[32px] min-w-0 flex-1 rounded-md border border-transparent bg-transparent px-1.5 text-xl font-medium text-text outline-none hover:border-line focus:border-line-strong"
        />
        {running && (
          <Tally tone="live" blink>
            {t('Oynuyor')}
          </Tally>
        )}
        {confirm ? (
          <>
            <span className="text-sm text-dim">{t('Makro silinsin mi?')}</span>
            <Button danger icon={TrashIcon} onClick={() => void actions.deleteMacro(macro.id)}>
              {t('Sil')}
            </Button>
            <Button onClick={() => setConfirm(false)}>{t('Vazgeç')}</Button>
          </>
        ) : (
          <IconButton icon={TrashIcon} label={t('Makroyu sil')} onClick={() => setConfirm(true)} />
        )}
      </div>

      {/* oynatma ve atama */}
      <div className="flex flex-wrap items-start gap-x-8 gap-y-4 border-b border-line px-6 py-4">
        <div>
          <Label className="mb-1.5 text-faint">{t('Oynatma')}</Label>
          <Segmented<MacroMode>
            className="w-[340px]"
            value={macro.mode}
            options={MODES.map((m) => ({ value: m.value, label: t(m.label) }))}
            onChange={(v) => actions.editMacro(macro.id, { mode: v })}
          />
          <p className="mt-1.5 max-w-[340px] text-xs leading-[16px] text-muted">{t(mode.hint)}</p>
        </div>
        {macro.mode === 'once' && (
          <div>
            <Label className="mb-1.5 text-faint">{t('Tekrar')}</Label>
            <Scrub
              className="w-[110px]"
              value={macro.repeat}
              min={1}
              max={99}
              step={1}
              pxPerStep={6}
              format={(v) => `${v}×`}
              onChange={(repeat) => actions.editMacro(macro.id, { repeat })}
            />
          </div>
        )}
        <div className="min-w-0">
          <Label className="mb-1.5 text-faint">{t('Atandığı tuş')}</Label>
          <div className="flex flex-wrap items-center gap-1.5">
            {bound.map((b) => (
              <span key={b} className="inline-flex h-[26px] items-center gap-1 rounded-md border border-tally/50 bg-tally/10 px-2 text-sm text-text">
                <LightningIcon size={12} weight="fill" className="text-tally" />
                {b}
              </span>
            ))}
            {!bound.length && <span className="text-sm text-muted">{t('Henüz bir tuşa atanmadı')}</span>}
            <Button icon={KeyboardIcon} onClick={() => actions.setPage('keymap')}>
              {bound.length ? t('Tuş Atama') : t('Tuşa ata')}
            </Button>
          </div>
          <HwNote hw={hw} bound={bound.length > 0} onKeyboard={km.onKeyboard} />
        </div>
      </div>

      {/* araçlar */}
      <div className="flex flex-wrap items-center gap-2 border-b border-line px-6 py-2.5">
        {recording ? (
          <Button primary icon={StopIcon} onClick={rec.stop}>
            {t('Kaydı bitir')}
          </Button>
        ) : (
          <Button primary icon={RecordIcon} disabled={!!rec.mode} onClick={() => rec.start('record')}>
            {t('Kaydet')}
          </Button>
        )}
        <Toggle checked={delays} onChange={setDelays} label={t('Gecikmeleri kaydet')} />
        <div className="mx-2 h-4 w-px bg-line" />
        <Button icon={KeyboardIcon} disabled={!!rec.mode && rec.mode !== 'chord'} onClick={() => (rec.mode === 'chord' ? rec.cancel() : rec.start('chord'))}>
          {rec.mode === 'chord' ? t('Kısayola bas…') : t('Kısayol ekle')}
        </Button>
        <Button icon={HourglassMediumIcon} disabled={!!rec.mode} onClick={() => save([...steps, { t: 'wait', ms: 100 }])}>
          {t('Bekleme')}
        </Button>
        <Button
          icon={TextTIcon}
          disabled={!!rec.mode}
          onClick={() => {
            setFocusLast(true)
            save([...steps, { t: 'text', text: '' }])
          }}
        >
          {t('Metin')}
        </Button>
        <SpecialKeyMenu onPick={(key) => save([...steps, { t: 'tap', key }])} />
        <div className="flex-1" />
        <IconButton
          icon={ArrowCounterClockwiseIcon}
          label={t('Adımları temizle')}
          disabled={!steps.length || !!rec.mode}
          onClick={() => save([])}
        />
      </div>

      {recording && (
        <div className="flex items-center gap-3 border-b border-line bg-tally/[0.06] px-6 py-2.5 text-sm text-dim">
          <Tally tone="live" blink>
            {t('Kaydediliyor')}
          </Tally>
          <span>
            {t('Bastığın tuşlar adım olarak eklenir ({n} olay). Bitirmek için “Kaydı bitir”e tıkla.', { n: rec.count })}
          </span>
        </div>
      )}

      {/* adımlar */}
      <div>
        {steps.map((s, i) => (
          <StepRow
            key={i}
            step={s}
            index={i}
            count={steps.length}
            geom={geom}
            set={set}
            capturing={rec.mode === 'single' && target.current === i}
            autoFocus={focusLast && i === steps.length - 1}
            onChange={(next) => save(steps.map((x, j) => (j === i ? next : x)))}
            onMove={(dir) => {
              const next = steps.slice()
              ;[next[i], next[i + dir]] = [next[i + dir], next[i]]
              save(next)
            }}
            onRemove={() => save(steps.filter((_, j) => j !== i))}
            onCapture={() => {
              if (rec.mode === 'single') {
                target.current = null
                rec.cancel()
              } else if (!rec.mode) {
                target.current = i
                rec.start('single')
              }
            }}
          />
        ))}
        {!steps.length && !recording && (
          <p className="px-6 py-4 text-sm leading-[19px] text-muted">
            {t('Henüz adım yok. “Kaydet”e basıp tuşlara bas ya da adımları tek tek ekle: kısayol, bekleme, metin.')}
          </p>
        )}
        {stuck.length > 0 && (
          <p className="flex items-center gap-2 px-6 py-2.5 text-xs text-muted">
            <WarningIcon size={14} weight="light" className="shrink-0 text-tally" />
            {t('Bırakılmayan tuş: {keys}. Makro bitince Aula87 bırakır.', {
              keys: stuck.map((k) => anyKeyName(k, geom, set)).join(', '),
            })}
          </p>
        )}
      </div>

      {/* dene */}
      <div className="mt-6 border-t border-line px-6 py-4">
        <Label className="mb-2 text-faint">{t('Dene')}</Label>
        <div className="flex gap-3">
          <textarea
            ref={area}
            placeholder={t('Makro buraya yazar')}
            className="h-[68px] min-w-0 flex-1 resize-none rounded-md border border-line bg-base p-2 text-sm text-text outline-none placeholder:text-faint focus:border-line-strong"
          />
          <div className="flex w-[120px] flex-col gap-1.5">
            {running ? (
              <Button icon={StopIcon} onClick={actions.stopMacros}>
                {t('Durdur')}
              </Button>
            ) : (
              <Button primary icon={PlayIcon} disabled={!available || !steps.length || !!rec.mode} onClick={() => void tryIt()}>
                {t('Dene')}
              </Button>
            )}
            <Button
              icon={ArrowCounterClockwiseIcon}
              onClick={() => {
                if (area.current) area.current.value = ''
              }}
            >
              {t('Temizle')}
            </Button>
          </div>
        </div>
        <p className="mt-2 text-xs leading-[16px] text-muted">
          {available
            ? t('“Dene” makroyu bir tur oynatır ve bu kutuya yazar. Kısayollar Aula87 penceresine de gider.')
            : t('Önizlemede makro oynatılmaz; Aula87 uygulamasında dene.')}
        </p>
      </div>

      <div className="mt-auto px-6 pb-6 pt-4">
        <div className="grid grid-cols-2 gap-x-8 gap-y-1.5 border-t border-line pt-4 text-xs leading-[17px] text-muted">
          <p>{t('Tuş Atama’da “Klavyeye yaz” açıksa tuşa atanan makrolar klavyenin hafızasına yazılır ve Aula87 kapalıyken de çalışır. Aç/kapat kipi, metin ve medya tuşu olan makrolar yalnızca Aula87 açıkken çalışır.')}</p>
          <p>{t('Metin adımı klavye düzeninden bağımsız yazar: Türkçe harfler de olduğu gibi çıkar.')}</p>
          <p>{t('Yönetici olarak açılmış pencerelere makro yazamaz.')}</p>
          <p>{t('Acil durdurma: Ctrl+Alt+Shift+Pause oynayan makroları ve bütün atamaları kapatır.')}</p>
        </div>
      </div>
    </div>
  )
}

// ---- sayfa -------------------------------------------------------------------------------------------------

function ModeTag({ mode }: { mode: MacroMode }) {
  const m = MODES.find((x) => x.value === mode) ?? MODES[0]
  return <>{t(m.label)}</>
}

export function Macros() {
  const state = useApp((s) => s.macros)
  const selected = useApp((s) => s.selectedMacro)
  const km = useApp((s) => s.keymap)
  const geom = useApp((s) => s.geom)
  const set = useApp((s) => resolveLegends(s.settings))
  const macros = state.macros
  const current = macros.find((m) => m.id === selected) ?? macros[0]
  const create = () => void actions.createMacro({ name: nextName(macros), mode: 'once', repeat: 1, steps: [] })

  return (
    <>
      <TopBar title={t('Makrolar')} />
      <div className="flex min-h-0 flex-1 bg-stage">
        <aside className="flex w-[250px] shrink-0 flex-col border-r border-line bg-panel">
          <header className="flex items-center justify-between px-4 pb-2 pt-4">
            <Label className="text-faint">{t('{n} makro', { n: macros.length })}</Label>
          </header>
          <div className="min-h-0 flex-1 overflow-y-auto">
            {macros.map((m) => {
              const active = m.id === current?.id
              const bound = bindings(m.id, km, geom, set)
              return (
                <button
                  key={m.id}
                  onClick={() => actions.selectMacro(m.id)}
                  aria-current={active || undefined}
                  className={`flex w-full flex-col gap-0.5 border-l-2 px-4 py-2.5 text-left transition-colors duration-100 ${
                    active ? 'border-tally bg-hover' : 'border-transparent hover:bg-hover/50'
                  }`}
                >
                  <span className="flex w-full items-center gap-2">
                    <span className="min-w-0 flex-1 truncate text-base text-text">{m.name}</span>
                    {state.keyboard?.[m.id]?.on && (
                      <CpuIcon size={12} weight="light" className="shrink-0 text-info" aria-label={t('Klavyenin hafızasında')} />
                    )}
                    {state.running.includes(m.id) && <PlayIcon size={12} weight="fill" className="shrink-0 text-tally" aria-label={t('Oynuyor')} />}
                  </span>
                  <span className="truncate text-xs text-faint">
                    {t('{n} adım', { n: m.steps.length })} · <ModeTag mode={m.mode} />
                    {bound.length ? ` · ${bound[0]}` : ''}
                  </span>
                </button>
              )
            })}
          </div>
          <div className="border-t border-line p-3">
            <Button icon={PlusIcon} className="w-full justify-center" onClick={create}>
              {t('Yeni makro')}
            </Button>
          </div>
        </aside>

        {current ? (
          <Editor key={current.id} macro={current} running={state.running.includes(current.id)} available={state.available} />
        ) : (
          <div className="grid min-w-0 flex-1 place-items-center">
            <div className="w-[460px]">
              <LightningIcon size={34} weight="light" className="text-faint" />
              <h2 className="mt-4 text-xl font-medium text-text">{t('Makrolar')}</h2>
              <p className="mt-1.5 text-base leading-[21px] text-muted">
                {t('Bir tuşa basınca kısayol, metin ya da tuş dizisi gönderen makrolar. Kaydet ya da adım adım yaz, sonra Tuş Atama sayfasında bir tuşa ata.')}
              </p>
              <ul className="mt-5 flex flex-col gap-2 border-l border-line pl-4 text-sm leading-[19px] text-dim">
                <li>{t('Aula87 açıkken çalışır, tepsideyken de.')}</li>
                <li>{t('Tuş Atama’da “Klavyeye yaz” açıksa klavyenin hafızasına yazılır: Aula87 kapalıyken de çalışır.')}</li>
              </ul>
              <Button primary icon={PlusIcon} className="mt-6" onClick={create}>
                {t('Yeni makro')}
              </Button>
            </div>
          </div>
        )}
      </div>
    </>
  )
}

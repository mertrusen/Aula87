/** Klavyenin kendi efekti: sol panelde efekt listesi, sağ panelde seçili efektin ayarları.
 *  Klavyenin hafızasına yazılır; uygulama kapalıyken ya da yazılım ışığı kapalıyken klavye bunu oynatır. */
import {
  ArrowClockwiseIcon,
  CheckIcon,
  CircleNotchIcon,
  CpuIcon,
  EyeSlashIcon,
  InfoIcon,
  MoonIcon,
  WarningIcon,
} from '@phosphor-icons/react'
import type { HwEffect } from '../../bridge/types'
import { t, tx } from '../../i18n'
import { actions, useApp } from '../../store/app'
import { Badge, Button, Section, Segmented } from '../ui'
import { ColorField, ParamRow } from './fields'

const LEVELS = ['0', '1', '2', '3', '4'] as const
const levelOptions = LEVELS.map((v) => ({ value: v, label: String(Number(v) + 1) }))
/** resmi uygulamadaki Self-define: tuş tuş renkler klavyenin hafızasında */
const SELF_DEFINE = 19

/** Kendi deseni: sahnenin görüntüsünü tuş tuş klavyenin hafızasına kaydet */
function SelfDefine() {
  const preset = useApp((s) => s.presets.find((p) => p.id === s.lighting.preset))
  const software = useApp((s) => s.lighting.enabled)
  const pending = useApp((s) => s.hardware.pending)
  const name = preset ? tx(preset.name) : '—'
  return (
    <Section title={t('Tuş renkleri')}>
      <p className="text-xs leading-[16px] text-muted">
        {software
          ? t('Klavyede oynayan sahnenin şu anki görüntüsü tuş tuş klavyenin hafızasına kaydedilir. Hareketli sahnelerde o anın karesi kalır.')
          : t('Seçili sahnenin görüntüsü tuş tuş klavyenin hafızasına kaydedilir.')}
      </p>
      <div className="mt-3 flex items-center gap-2">
        <Button primary icon={CpuIcon} disabled={pending} onClick={() => void actions.saveHardwareKeys()}>
          {t('Sahneyi klavyeye kaydet')}
        </Button>
        <span className="min-w-0 truncate text-xs text-dim">{name}</span>
      </div>
      <p className="mt-3 text-xs leading-[16px] text-faint">
        {t('Kaydedince yazılım ışığı kapanır: klavye kaydedilen renklerle yanar, Aula87 kapalıyken de.')}
      </p>
    </Section>
  )
}

function useActiveEffect(): HwEffect | undefined {
  return useApp((s) => s.hardware.effects.find((e) => e.id === s.hardware.effect))
}

/** okunuyor / yazılıyor / cevap yok: simge + yazı (renk tek başına anlam taşımaz) */
function HardwareStatus() {
  const hw = useApp((s) => s.hardware)
  const device = useApp((s) => s.device)
  if (hw.offline) return null
  let icon = CircleNotchIcon
  let text: string | null = null
  let tone = 'text-muted'
  if (!device.connected) {
    icon = InfoIcon
    text = t('Klavye bağlı değil.')
  } else if (!hw.supported) {
    icon = InfoIcon
    text = tx(hw.note)
  } else if (hw.error) {
    icon = WarningIcon
    text = tx(hw.error)
    tone = 'text-tally'
  } else if (!hw.known) {
    icon = device.awake === false ? MoonIcon : CircleNotchIcon
    text = device.awake === false ? t('Klavye uyuyor: bir tuşa basınca ayarları okunur.') : t('Klavyeden okunuyor…')
  } else if (hw.pending) {
    text = t('Klavyeye yazılıyor…')
  }
  if (!text) return null
  const Icon = icon
  return (
    <div className={`mx-3 mb-1 mt-2 flex items-start gap-1.5 text-xs leading-[16px] ${tone}`}>
      <Icon size={14} weight="light" className={`mt-px shrink-0 ${Icon === CircleNotchIcon ? 'animate-spin' : ''}`} />
      <span className="min-w-0 flex-1">{text}</span>
      {!hw.known && device.connected && hw.supported && (
        <button className="shrink-0 text-muted hover:text-text" aria-label={t('Yeniden oku')} onClick={actions.refreshHardware}>
          <ArrowClockwiseIcon size={13} />
        </button>
      )}
    </div>
  )
}

function EffectRow({ e, active, disabled }: { e: HwEffect; active: boolean; disabled: boolean }) {
  return (
    <button
      aria-current={active ? 'true' : undefined}
      disabled={disabled}
      onClick={() => !active && actions.setHardware({ effect: e.id })}
      title={e.official}
      className={`relative mx-1.5 flex h-[32px] w-[calc(100%-12px)] items-center gap-2 rounded-md pl-3 pr-2 text-left outline-none transition-colors duration-100 focus-visible:outline-1 focus-visible:outline-tally disabled:opacity-40 ${
        active ? 'bg-raised' : 'hover:bg-raised/50'
      }`}
    >
      {active && <span className="absolute inset-y-2 left-0 w-[2px] rounded-full bg-tally" />}
      <span className={`min-w-0 flex-1 truncate text-base ${active ? 'text-text' : 'text-dim'}`}>{tx(e.name)}</span>
      {active && (
        <span className="label flex items-center gap-1 text-tally">
          <CheckIcon size={11} weight="bold" />
          {t('Klavyede')}
        </span>
      )}
    </button>
  )
}

export function HardwareList() {
  const hw = useApp((s) => s.hardware)
  const visible = hw.effects.filter((e) => !e.hidden)
  const hidden = hw.effects.filter((e) => e.hidden)
  const disabled = !hw.known || !hw.supported
  return (
    <div className="min-h-0 flex-1 overflow-y-auto pb-3">
      <p className="mx-3.5 mt-3 text-xs leading-[16px] text-muted">
        {t('Klavyenin hafızasındaki efekt. Uygulama kapalıyken ya da yazılım ışığı kapalıyken çalışır.')}
      </p>
      <HardwareStatus />
      <section className="pb-1">
        <div className="label flex h-8 items-end px-3.5 pb-1.5">
          {t('Efektler')}<span className="num ml-1.5 text-faint">{visible.length}</span>
        </div>
        {visible.map((e) => (
          <EffectRow key={e.id} e={e} active={e.id === hw.effect} disabled={disabled} />
        ))}
      </section>
      {hidden.length > 0 && (
        <section>
          <div className="label flex h-8 items-end gap-1.5 px-3.5 pb-1.5">
            <EyeSlashIcon size={12} className="mb-px text-faint" />
            {t('Gizli efektler')}<span className="num text-faint">{hidden.length}</span>
          </div>
          <p className="mx-3.5 mb-1.5 text-xs leading-[16px] text-muted">
            {t('Resmi uygulamanın listede göstermediği efektler. Klavyede var ama denenmedi.')}
          </p>
          {hidden.map((e) => (
            <EffectRow key={e.id} e={e} active={e.id === hw.effect} disabled={disabled} />
          ))}
        </section>
      )}
    </div>
  )
}

export function HardwareInspector() {
  const active = useActiveEffect()
  const known = useApp((s) => s.hardware.known)
  const offline = useApp((s) => s.hardware.offline)
  const supported = useApp((s) => s.hardware.supported)
  const note = useApp((s) => s.hardware.note)
  const software = useApp((s) => s.lighting.enabled)
  // kabloluda ayarlar gösterilmez (yazılamaz); efektin adı yine görünür
  const e = active
  const s = supported ? e?.settings : undefined

  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <header className="border-b border-line px-4 pb-3.5 pt-3">
        <div className="label mb-2">{t('Klavyenin kendi efekti')}</div>
        <div className="flex items-start gap-2.5">
          <div className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-md border border-line bg-raised text-dim">
            <CpuIcon size={17} weight="light" />
          </div>
          <div className="min-w-0 flex-1">
            <div className="truncate text-lg font-medium text-text">{e ? tx(e.name) : known ? t('Efekt seçilmedi') : '—'}</div>
            <div className="flex items-center gap-1.5 text-xs text-muted">
              {e ? <span className="num text-faint">{e.official}</span> : t('Soldaki listeden seç')}
              {e?.hidden && <Badge>{t('Gizli')}</Badge>}
              {offline && <Badge tone="info">{t('Önizleme')}</Badge>}
            </div>
          </div>
        </div>
      </header>

      {e && s && (e.brightness || e.speed || e.color || e.colorful) && (
        <Section title={t('Ayarlar')}>
          {e.brightness && (
            <ParamRow label={t('Parlaklık')}>
              <Segmented
                value={String(s.brightness) as (typeof LEVELS)[number]}
                options={levelOptions}
                onChange={(v) => actions.setHardware({ brightness: Number(v) })}
              />
            </ParamRow>
          )}
          {e.speed && (
            <ParamRow label={t('Hız')} hint={t('1 en yavaş, 5 en hızlı')}>
              <Segmented
                value={String(s.speed) as (typeof LEVELS)[number]}
                options={levelOptions}
                onChange={(v) => actions.setHardware({ speed: Number(v) })}
              />
            </ParamRow>
          )}
          {e.colorful && e.color && (
            <ParamRow label={t('Renk modu')}>
              <Segmented
                value={s.colorful ? 'colorful' : 'single'}
                options={[
                  { value: 'single', label: t('Tek renk') },
                  { value: 'colorful', label: t('Renkli') },
                ]}
                onChange={(v) => actions.setHardware({ colorful: v === 'colorful' })}
              />
            </ParamRow>
          )}
          {e.color && !s.colorful && (
            <ParamRow label={t('Renk')}>
              <ColorField value={s.color} onChange={(color) => actions.setHardware({ color })} />
            </ParamRow>
          )}
          {s.colorful && <p className="mt-1.5 text-xs leading-[16px] text-muted">{t('Renkli modda renkleri klavye kendisi seçer.')}</p>}
        </Section>
      )}
      {e?.id === SELF_DEFINE && supported && <SelfDefine />}
      {e && supported && !(e.brightness || e.speed || e.color || e.colorful) && (
        <Section title={t('Ayarlar')}>
          <p className="text-xs leading-[16px] text-muted">{t('Bu efektin ayarı yok.')}</p>
        </Section>
      )}
      {!supported && note && (
        <Section title={t('Ayarlar')}>
          <p className="flex items-start gap-1.5 text-xs leading-[16px] text-muted">
            <InfoIcon size={14} weight="light" className="mt-px shrink-0" />
            {tx(note)}
          </p>
        </Section>
      )}

      <Section title={t('Klavyede')} className="border-b-0">
        <p className="text-xs leading-[16px] text-muted">
          {software
            ? t('Yazılım ışığı açık: klavyede şu an sahne görünüyor. Bu efekt uygulama kapanınca ya da yazılım ışığı kapanınca çalışır.')
            : t('Yazılım ışığı kapalı: klavyede bu efekt çalışıyor. Uygulama kapanınca da bu kalır.')}
        </p>
        <div className="mt-3">
          {software ? (
            <Button onClick={() => void actions.setEnabled(false)}>{t('Klavyede göster')}</Button>
          ) : (
            <Button primary onClick={() => void actions.setEnabled(true)}>
              {t('Sahneye dön')}
            </Button>
          )}
        </div>
        <p className="mt-3 text-xs leading-[16px] text-faint">
          {t('Değişiklikler yarım saniye sonra klavyenin hafızasına yazılır. Ayarlar her efekt için ayrı saklanır.')}
        </p>
      </Section>
    </div>
  )
}

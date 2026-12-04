import { CursorClickIcon, KeyboardIcon } from '@phosphor-icons/react'
import { t } from '../i18n'
import { fmt, hex2, pct } from '../lib/format'
import { keyName } from '../lib/geometry'
import { useApp } from '../store/app'
import { deviceStatus, linkName } from './TopBar'
import { Readout, Row, Section, Sparkline, Tally } from './ui'

function DeviceSection() {
  const device = useApp((s) => s.device)
  const st = deviceStatus(device)
  return (
    <Section title={t('Cihaz')}>
      <div className="mb-3 flex items-center gap-3">
        <div className="grid size-10 shrink-0 place-items-center rounded-md border border-line bg-raised text-dim">
          <KeyboardIcon size={22} weight="light" />
        </div>
        <div className="min-w-0">
          <div className="text-md font-medium text-text">{device.model ?? 'AULA F87 Pro'}</div>
          <div className="text-xs text-muted">{t('87 tuş')} · {device.connected ? linkName(device) : t('alıcı ya da USB kablosu')}</div>
        </div>
      </div>
      <Row k={t('Durum')}>
        <Tally tone={st.tone}>{st.text}</Tally>
      </Row>
      <Row k={t('Model kimliği')} mono>
        {device.modelId != null ? hex2(device.modelId) : '—'}
      </Row>
    </Section>
  )
}

function LinkSection() {
  const link = useApp((s) => s.link)
  const history = useApp((s) => s.spacingHistory)
  const wired = useApp((s) => s.device.link === 'wired')
  if (wired)
    return (
      <Section title={t('Bağlantı')}>
        <Row k={t('Yol')}>{t('USB kablosu')}</Row>
        <p className="mt-2 text-xs leading-[16px] text-muted">
          {t('Kabloda paket kaybı yok: bütün klavye tek raporda gider, renk sınırı yok, kare hızı sabit.')}
        </p>
      </Section>
    )
  return (
    <Section title={t('Kablosuz hat')} aside={<span className="num text-[10px] text-faint">{t('son 2 dk')}</span>}>
      <div className="mb-3 grid grid-cols-2 gap-3">
        <Readout value={fmt(link.spacingMs, 1)} unit="ms" caption={t('Paket aralığı')} />
        <Readout value={pct(link.lossPct)} caption={t('Kayıp')} />
      </div>
      <div className="relative pr-9">
        <Sparkline values={history} min={6.5} max={14.5} />
        <span className="num absolute right-0 top-[-3px] text-[10px] text-faint">14 ms</span>
        <span className="num absolute bottom-[-3px] right-0 text-[10px] text-faint">7 ms</span>
      </div>
      <p className="mt-2 text-xs leading-[16px] text-muted">
        {t('Kayıp artınca paketler seyrekleşir, hat temizlenince yeniden sıklaşır. Sorgu {probes}, kayıp {lost}.', { probes: link.probes, lost: link.lost })}
      </p>
    </Section>
  )
}

function StreamSection() {
  const stream = useApp((s) => s.stream)
  const enabled = useApp((s) => s.lighting.enabled)
  return (
    <Section title={t('Işık akışı')}>
      <div className="grid grid-cols-3 gap-3">
        <Readout value={enabled ? fmt(stream.fps, 1) : '—'} caption={t('Kare/sn')} />
        <Readout value={enabled ? String(stream.colors) : '—'} caption={t('Renk sayısı')} />
        <Readout value={enabled ? `${stream.packets}/${stream.budget}` : '—'} caption={t('Paket')} />
      </div>
    </Section>
  )
}

function KeySection() {
  const id = useApp((s) => s.hoverKey)
  const color = useApp((s) => s.hoverColor)
  const geom = useApp((s) => s.geom)
  const k = id ? geom.byId.get(id) : undefined
  return (
    <Section title={t('Tuş')} className="border-b-0">
      {k ? (
        <div className="flex items-start gap-3">
          <div className="grid h-10 min-w-10 place-items-center rounded-md border border-line-strong bg-raised px-2 text-md font-medium text-text">
            {k.label || '␣'}
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-base text-text">{keyName(k)}</div>
            <div className="num mt-0.5 text-xs text-muted">
              LED {k.led} · VK {hex2(k.vk)}
            </div>
            <div className="mt-2 flex items-center gap-2">
              <span
                className="size-3.5 rounded-xs border border-line-strong"
                style={{ background: color ? `#${color}` : 'transparent' }}
              />
              <span className="num text-xs text-dim">{color ? `#${color}` : t('sönük')}</span>
            </div>
          </div>
        </div>
      ) : (
        <div className="flex items-center gap-2 text-xs text-muted">
          <CursorClickIcon size={16} weight="light" className="text-faint" />
          {t('Klavyede bir tuşun üstüne gel.')}
        </div>
      )}
    </Section>
  )
}

export function OverviewInspector() {
  return (
    <aside className="row-span-2 flex min-h-0 flex-col overflow-y-auto border-l border-line bg-panel">
      <DeviceSection />
      <LinkSection />
      <StreamSection />
      <KeySection />
    </aside>
  )
}

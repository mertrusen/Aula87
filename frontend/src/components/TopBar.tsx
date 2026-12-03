import { BroadcastIcon, MoonIcon, PlugsIcon } from '@phosphor-icons/react'
import type { DeviceState } from '../bridge/types'
import { actions, useApp } from '../store/app'
import { Scrub, Tip, Toggle } from './ui'

export function deviceStatus(d: DeviceState) {
  if (!d.connected)
    return { icon: PlugsIcon, text: 'Alıcı yok', tip: '2.4 GHz alıcı (dongle) bulunamadı. Takınca kendiliğinden bağlanır.', tone: 'off' as const }
  if (d.awake === false)
    return { icon: MoonIcon, text: 'Uykuda', tip: 'Klavye uyuyor. Bir tuşa basınca uyanır, ışık kaldığı yerden devam eder.', tone: 'sleep' as const }
  return { icon: BroadcastIcon, text: 'Bağlı', tip: 'Klavye 2.4 GHz alıcı üzerinden bağlı ve cevap veriyor.', tone: 'live' as const }
}

function DeviceChip() {
  const device = useApp((s) => s.device)
  const st = deviceStatus(device)
  const color = st.tone === 'live' ? 'text-tally' : st.tone === 'sleep' ? 'text-info' : 'text-muted'
  return (
    <Tip label={st.tip} side="bottom">
      <div className="flex h-[26px] items-center gap-2 rounded-md border border-line bg-raised/50 px-2.5">
        <st.icon size={15} weight="light" className={color} />
        <span className="text-sm text-dim">{device.model ?? 'AULA F87'}</span>
        <span className={`label ${color}`}>{st.text}</span>
      </div>
    </Tip>
  )
}

export function TopBar({ title }: { title: string }) {
  const lighting = useApp((s) => s.lighting)
  const mock = useApp((s) => s.mock)
  return (
    <header className="flex h-11 shrink-0 items-center gap-4 border-b border-line bg-base pl-4 pr-3">
      <h1 className="text-md font-semibold tracking-[0.01em] text-text">{title}</h1>
      {mock && (
        <Tip label="Tarayıcıda açık: klavye yerine sahte arka uç çalışıyor." side="bottom">
          <span className="label rounded-sm border border-info/40 px-1.5 py-[3px] text-info">Sahte veri</span>
        </Tip>
      )}
      <div className="flex-1" />
      <Tip label="Kapatınca klavye kendi donanım efektine döner." side="bottom">
        <div>
          <Toggle checked={lighting.enabled} onChange={(v) => void actions.setEnabled(v)} label="Yazılım ışığı" />
        </div>
      </Tip>
      <Scrub
        label="Parlaklık"
        value={Math.round(lighting.brightness * 100)}
        min={0}
        max={100}
        format={(v) => `%${v}`}
        onChange={(v) => actions.setBrightness(v / 100)}
      />
      <div className="h-5 w-px bg-line" />
      <DeviceChip />
    </header>
  )
}

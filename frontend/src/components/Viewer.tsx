/** Viewer: kurgu programındaki program monitörü gibi. Koyu sahne, köşe işaretleri, üstte durum, altta ölçümler. */
import type { ReactNode } from 'react'
import { fmt, pct } from '../lib/format'
import { useApp } from '../store/app'
import { KeyboardView, type PickProps } from './KeyboardView'
import { Tally, type Tone } from './ui'

function CropMarks() {
  const c = 'absolute size-3 border-line-strong'
  return (
    <div className="pointer-events-none absolute inset-3.5">
      <span className={`${c} left-0 top-0 border-l border-t`} />
      <span className={`${c} right-0 top-0 border-r border-t`} />
      <span className={`${c} bottom-0 left-0 border-b border-l`} />
      <span className={`${c} bottom-0 right-0 border-b border-r`} />
    </div>
  )
}

/** Köşe yazıları: üstte durum ve sahne, altta akış ve hat ölçümleri */
function Chrome() {
  const lighting = useApp((s) => s.lighting)
  const device = useApp((s) => s.device)
  const stream = useApp((s) => s.stream)
  const link = useApp((s) => s.link)
  const preset = useApp((s) => s.presets.find((p) => p.id === s.lighting.preset))

  let tone: Tone = 'live'
  let status = 'Canlı'
  if (!lighting.enabled) [tone, status] = ['off', 'Donanım efekti']
  else if (!device.connected) [tone, status] = ['off', 'Önizleme · alıcı yok']
  else if (device.awake === false) [tone, status] = ['sleep', 'Klavye uykuda']
  const live = lighting.enabled && device.connected && device.awake !== false

  return (
    <>
      <div className="absolute left-7 top-6 flex items-center gap-3">
        <Tally tone={tone} blink={tone === 'live'}>
          {status}
        </Tally>
        {lighting.enabled && preset && (
          <>
            <span className="h-3 w-px bg-line-strong" />
            <span className="text-sm text-dim">{preset.name}</span>
          </>
        )}
      </div>
      <div className="label absolute right-7 top-6 text-faint">AULA F87 · 87 tuş</div>

      <div className="num absolute bottom-6 left-7 flex gap-4 text-xs text-muted">
        {live ? (
          <>
            <span>
              <span className="text-dim">{fmt(stream.fps, 1)}</span> kare/sn
            </span>
            <span>
              <span className="text-dim">{stream.colors}</span> renk
            </span>
            <span>
              <span className="text-dim">
                {stream.packets}/{stream.budget}
              </span>{' '}
              paket
            </span>
          </>
        ) : (
          <span>akış yok</span>
        )}
      </div>
      <div className="num absolute bottom-6 right-7 flex gap-4 text-xs text-muted">
        <span>
          aralık <span className="text-dim">{fmt(link.spacingMs, 1)} ms</span>
        </span>
        <span>
          kayıp <span className="text-dim">{pct(link.lossPct)}</span>
        </span>
      </div>
    </>
  )
}

/** pick: klavyede tuş seçimi açık; chrome: köşe yazıları (seçim sırasında gizlenir); children: üstteki araçlar */
export function Viewer({ pick = null, chrome = true, children }: { pick?: PickProps | null; chrome?: boolean; children?: ReactNode }) {
  const geom = useApp((s) => s.geom)
  const aspect = (geom.width + 1) / (geom.height + 1)
  return (
    <div className="relative min-h-0 min-w-0 overflow-hidden bg-stage [container-type:size]">
      <CropMarks />
      <div
        className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-[53%]"
        style={{ width: `min(86cqw, calc((100cqh - 132px) * ${aspect.toFixed(3)}))` }}
      >
        <KeyboardView geom={geom} pick={pick} />
      </div>
      {chrome && <Chrome />}
      {children}
    </div>
  )
}

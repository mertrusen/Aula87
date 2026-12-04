/** Klavye: üstten, gerçekçi çizim + canlı LED ışığı.
 *
 *  Üç katman üst üste: kasa ve plaka (SVG) -> LED ışığı (canvas, bulanık) -> tuş kapakları (SVG).
 *  Işık tuş kapaklarının arasından ve kenarlarından görünür, harfler LED rengini alır.
 *  Kareler React'ten geçmez: köprüden gelen her kare doğrudan DOM'a ve canvas'a yazılır.
 *
 *  Kareler arası geçiş: alıcıyla akışta klavyeye saniyede ~11 kare gider; önizleme her yeni kareye bir kare aralığı
 *  boyunca (ölçülen aralığın ortalaması) yumuşakça geçer, ekran tazelemesinde (60 Hz) çizilir. Hareket kesintisiz
 *  görünür, renkler aynı kalır; gecikme en fazla bir kare. Fare altındaki tuşun rengi her zaman karenin kendisi. */
import { memo, useEffect, useMemo, useRef } from 'react'
import { bridge } from '../bridge/api'
import { css, ledToScreen, mix, parseFrame, type RGB } from '../lib/color'
import type { Geometry, KeyGeom } from '../lib/geometry'
import { legendFor, resolveLegends, type LegendSet } from '../lib/legends'
import { actions, useApp } from '../store/app'

const U = 64 // SVG birimi / klavye birimi
const PAD = 0.5 // kasa kenarı (birim)
const PLATE = 0.08 // plakanın tuş alanından taşması
const LEGEND_OFF = '#77746C'
const SKIRT_STROKE = '#0B0B0A'
const HOVER_STROKE = '#F2A93B'
const INFO_STROKE = '#6FA8DC'
const ZONE = '#2C2C29'
const WHITE: RGB = [255, 255, 255]

const ARROWS: Record<string, number> = { ArrowUp: 0, ArrowRight: 90, ArrowDown: 180, ArrowLeft: 270 }

const hexAt = (buf: Uint8Array, i: number) =>
  [buf[i * 3], buf[i * 3 + 1], buf[i * 3 + 2]].map((v) => v.toString(16).padStart(2, '0')).join('').toUpperCase()

/** Tuş seçimi: tıkla = ekle/çıkar, sürükle = kutudaki tuşları ekle (Alt: çıkar) */
export type PickProps = { keys: ReadonlySet<string>; onChange: (ids: string[]) => void }

/** Kutunun (birim) değdiği tuşlar; kenarlardan biraz içeride ölçülür ki komşu tuşa sürtmek saymasın */
function keysInBox(geom: Geometry, x0: number, y0: number, x1: number, y1: number): string[] {
  const [l, r] = x0 < x1 ? [x0, x1] : [x1, x0]
  const [t, b] = y0 < y1 ? [y0, y1] : [y1, y0]
  const m = 0.18
  return geom.keys.filter((k) => k.x + m < r && k.x + k.w - m > l && k.y + m < b && k.y + k.h - m > t).map((k) => k.id)
}

const PickMarks = memo(function PickMarks({ geom, keys }: { geom: Geometry; keys: ReadonlySet<string> }) {
  return (
    <g pointerEvents="none">
      {geom.keys
        .filter((k) => keys.has(k.id))
        .map((k) => (
          <g key={k.id}>
            <rect
              x={(k.x + 0.04) * U}
              y={(k.y + 0.04) * U}
              width={(k.w - 0.08) * U}
              height={(k.h - 0.08) * U}
              rx={0.11 * U}
              fill="rgb(242 169 59 / 0.13)"
              stroke={HOVER_STROKE}
              strokeWidth={2.6}
            />
            {/* köşe işareti: seçim yalnızca renkle anlatılmasın */}
            <circle cx={(k.x + k.w - 0.2) * U} cy={(k.y + 0.2) * U} r={0.065 * U} fill={HOVER_STROKE} />
          </g>
        ))}
    </g>
  )
})

export const KeyboardView = memo(function KeyboardView({ geom, pick = null }: { geom: Geometry; pick?: PickProps | null }) {
  const W = geom.width + PAD * 2
  const H = geom.height + PAD * 2
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const ambientRef = useRef<HTMLDivElement>(null)
  const legends = useRef<(SVGGElement | null)[]>([])
  const tints = useRef<(SVGRectElement | null)[]>([])
  const skirts = useRef<(SVGRectElement | null)[]>([])
  const hover = useRef(-1)
  const frame = useRef<Uint8Array | null>(null)
  const capsRef = useRef<SVGSVGElement>(null)
  const bandRef = useRef<SVGRectElement>(null)
  const drag = useRef<{ x: number; y: number; cx: number; cy: number; moved: boolean; remove: boolean; key: number } | null>(null)
  const legendSet = useApp((s) => resolveLegends(s.settings))
  // baskı takımı değişince tuş kapakları yeniden kurulur: harf renkleri sıradaki çizimde yeniden yazılsın
  const legendEpoch = useRef(0)

  useEffect(() => {
    const cv = canvasRef.current!
    const g = cv.getContext('2d')!
    const n = geom.keys.length
    let raf = 0
    let from = new Float32Array(n * 3) // geçişin başında ekrandaki
    let to: Uint8Array | null = null // en yeni kare (hedef)
    const shown = new Float32Array(n * 3) // şu an çizili
    let start = 0
    let dur = 0
    let lastAt = 0
    let interval = 90 // kare aralığı ortalaması (ms)
    // DOM'a yalnızca değişen değer yazılır (60 Hz'de 87 tuş)
    const legendFill: string[] = new Array(n).fill('')
    const tintFill: string[] = new Array(n).fill('')
    let epoch = legendEpoch.current

    const paint = (vals: Float32Array) => {
      if (epoch !== legendEpoch.current) {
        epoch = legendEpoch.current
        legendFill.fill('')
        tintFill.fill('')
      }
      g.clearRect(0, 0, cv.width, cv.height)
      const s = cv.width / (geom.width + PLATE * 2)
      let sr = 0
      let sg = 0
      let sb = 0
      let lit = 0
      for (const k of geom.keys) {
        const i = k.index
        const r = Math.round(vals[i * 3])
        const gr = Math.round(vals[i * 3 + 1])
        const b = Math.round(vals[i * 3 + 2])
        const legend = legends.current[i]
        const tint = tints.current[i]
        if (!(r | gr | b)) {
          if (legendFill[i] !== LEGEND_OFF) {
            legend?.setAttribute('fill', LEGEND_OFF)
            tint?.setAttribute('opacity', '0')
            legendFill[i] = LEGEND_OFF
            tintFill[i] = ''
          }
          continue
        }
        const sc = ledToScreen(r, gr, b)
        const col = css(sc)
        g.fillStyle = col
        g.fillRect((k.x + PLATE) * s, (k.y + PLATE) * s, k.w * s, k.h * s)
        const lf = css(mix(sc, WHITE, 0.22))
        if (legendFill[i] !== lf) {
          legend?.setAttribute('fill', lf)
          legendFill[i] = lf
        }
        if (tint && tintFill[i] !== col) {
          tint.setAttribute('fill', col)
          tint.setAttribute('opacity', '0.055')
          tintFill[i] = col
        }
        sr += sc[0]
        sg += sc[1]
        sb += sc[2]
        lit++
      }
      const amb = ambientRef.current
      if (amb) {
        if (lit) {
          amb.style.background = css([sr / lit, sg / lit, sb / lit])
          amb.style.opacity = String(0.08 + (0.16 * lit) / n)
        } else amb.style.opacity = '0'
      }
    }

    const step = (now: number) => {
      raf = 0
      const p = dur > 0 ? Math.min(1, (now - start) / dur) : 1
      const e = p * p * (3 - 2 * p) // yumuşak başla, yumuşak dur
      const tgt = to
      for (let j = 0; j < n * 3; j++) shown[j] = from[j] + ((tgt ? tgt[j] : 0) - from[j]) * e
      paint(shown)
      if (p < 1) raf = requestAnimationFrame(step)
    }

    const push = (next: Uint8Array | null, animate: boolean) => {
      const now = performance.now()
      if (lastAt) {
        const dt = now - lastAt
        if (dt < 400) interval = interval * 0.8 + dt * 0.2 // duraklamalar ortalamayı bozmasın
      }
      lastAt = now
      frame.current = next
      from = shown.slice() // geçişin ortasında gelse de ekrandakinden başlar: zıplama yok
      to = next
      start = now
      dur = animate ? Math.min(140, interval) : 0
      const h = hover.current
      if (h >= 0) {
        const hex = next && (next[h * 3] | next[h * 3 + 1] | next[h * 3 + 2]) ? hexAt(next, h) : null
        if (useApp.getState().hoverColor !== hex) actions.setHoverColor(hex)
      }
      if (!raf) raf = requestAnimationFrame(step)
    }

    // ilk çizim son kareyle (geçişsiz): sabit sahnede yeni kare gelmeyebilir
    const last = bridge.last('frame')
    push(last?.colors ? parseFrame(last.colors) : null, false)

    const ro = new ResizeObserver(() => {
      const r = cv.getBoundingClientRect()
      const scale = 0.5 * (window.devicePixelRatio || 1) // ışık bulanık, yarım çözünürlük yeter
      cv.width = Math.max(1, Math.round(r.width * scale))
      cv.height = Math.max(1, Math.round(r.height * scale))
      const pxPerU = r.width / (geom.width + PLATE * 2)
      cv.style.filter = `blur(${(pxPerU * 0.085).toFixed(1)}px) saturate(1.1)`
      paint(shown)
    })
    ro.observe(cv)

    const off = bridge.on('frame', (f) => push(f.colors ? parseFrame(f.colors) : null, true))
    const repaint = () => {
      legendEpoch.current++
      paint(shown)
    }
    window.addEventListener('aula:legends', repaint)
    return () => {
      off()
      ro.disconnect()
      cancelAnimationFrame(raf)
      window.removeEventListener('aula:legends', repaint)
    }
  }, [geom])

  // baskı takımı değişti: yeni kapaklar çizildikten sonra harf renkleri yeniden yazılsın
  useEffect(() => {
    window.dispatchEvent(new Event('aula:legends'))
  }, [legendSet])

  const setHover = (i: number) => {
    const prev = hover.current
    if (prev === i) return
    if (prev >= 0) skirts.current[prev]?.setAttribute('stroke', SKIRT_STROKE)
    hover.current = i
    if (i >= 0) skirts.current[i]?.setAttribute('stroke', HOVER_STROKE)
    const buf = frame.current
    const lit = i >= 0 && buf && buf[i * 3] | buf[i * 3 + 1] | buf[i * 3 + 2]
    actions.setHover(i >= 0 ? geom.keys[i].id : null, lit && buf ? hexAt(buf, i) : null)
  }

  // ---- tuş seçimi: kutu sürükleme React'ten geçmez, kutu doğrudan DOM'a çizilir --------------------------
  const toSvg = (e: React.PointerEvent): [number, number] => {
    const m = capsRef.current?.getScreenCTM()
    if (!m) return [0, 0]
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(m.inverse())
    return [p.x, p.y]
  }

  const showBand = (x0: number, y0: number, x1: number, y1: number, remove: boolean) => {
    const r = bandRef.current
    if (!r) return
    r.setAttribute('x', String(Math.min(x0, x1)))
    r.setAttribute('y', String(Math.min(y0, y1)))
    r.setAttribute('width', String(Math.abs(x1 - x0)))
    r.setAttribute('height', String(Math.abs(y1 - y0)))
    // çıkarma kutusu hem renkle hem çizgi düzeniyle ayrılır
    r.setAttribute('stroke', remove ? INFO_STROKE : HOVER_STROKE)
    r.setAttribute('fill', remove ? 'rgb(111 168 220 / 0.08)' : 'rgb(242 169 59 / 0.08)')
    r.setAttribute('stroke-dasharray', remove ? '3 6' : '10 6')
    r.style.display = ''
  }

  const hideBand = () => {
    if (bandRef.current) bandRef.current.style.display = 'none'
  }

  const onPickDown = (e: React.PointerEvent<SVGSVGElement>) => {
    if (!pick || e.button !== 0) return
    e.currentTarget.setPointerCapture(e.pointerId)
    const [x, y] = toSvg(e)
    const el = (e.target as Element).closest('[data-i]')
    drag.current = { x, y, cx: e.clientX, cy: e.clientY, moved: false, remove: e.altKey, key: el ? Number(el.getAttribute('data-i')) : -1 }
    e.preventDefault()
  }

  const onPickUp = (e: React.PointerEvent<SVGSVGElement>) => {
    const d = drag.current
    drag.current = null
    hideBand()
    if (!d || !pick) return
    const next = new Set(pick.keys)
    if (!d.moved) {
      if (d.key < 0) return
      const id = geom.keys[d.key].id
      if (next.has(id)) next.delete(id)
      else next.add(id)
    } else {
      const [x, y] = toSvg(e)
      const remove = d.remove || e.altKey
      for (const id of keysInBox(geom, d.x / U - PAD, d.y / U - PAD, x / U - PAD, y / U - PAD)) {
        if (remove) next.delete(id)
        else next.add(id)
      }
    }
    pick.onChange([...next])
  }

  // tuş kapakları seçim değişince yeniden çizilmesin (87 tuş, ref'ler sabit kalsın)
  const caps = useMemo(
    () =>
      geom.keys.map((k) => (
        <Cap
          key={k.id}
          k={k}
          set={legendSet}
          skirtRef={(el) => (skirts.current[k.index] = el)}
          tintRef={(el) => (tints.current[k.index] = el)}
          legendRef={(el) => (legends.current[k.index] = el)}
        />
      )),
    [geom, legendSet],
  )

  const plate = { x: PAD - PLATE, y: PAD - PLATE, w: geom.width + PLATE * 2, h: geom.height + PLATE * 2 }
  const pct = (v: number, of: number) => `${(v / of) * 100}%`

  return (
    <div className="relative w-full" style={{ aspectRatio: `${W} / ${H}` }}>
      {/* masaya vuran ışık: kasanın altından taşar */}
      <div
        ref={ambientRef}
        className="pointer-events-none absolute rounded-[50%] opacity-0 transition-[opacity,background] duration-700"
        style={{ left: '6%', right: '6%', top: '38%', bottom: '-16%', filter: 'blur(56px)' }}
      />
      <svg
        className="absolute inset-0 h-full w-full"
        viewBox={`0 0 ${W * U} ${H * U}`}
        style={{ filter: 'drop-shadow(0 24px 30px rgb(0 0 0 / 0.6))' }}
        aria-hidden
      >
        <defs>
          <linearGradient id="kb-case" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#262624" />
            <stop offset="1" stopColor="#1A1A19" />
          </linearGradient>
        </defs>
        <rect width={W * U} height={H * U} rx={0.36 * U} fill="url(#kb-case)" />
        <rect x={0.75} y={0.75} width={W * U - 1.5} height={H * U - 1.5} rx={0.36 * U} fill="none" stroke="#3A3A35" strokeWidth={1.5} />
        <rect x={plate.x * U} y={plate.y * U} width={plate.w * U} height={plate.h * U} rx={0.1 * U} fill="#080807" />
        {/* donanım bölgeleri: yan barlar ve ok tuşlarının üstündeki bar (şimdilik kontrol edilemiyor) */}
        <rect x={0.14 * U} y={1.1 * U} width={0.07 * U} height={(H - 2.2) * U} rx={0.035 * U} fill={ZONE} />
        <rect x={(W - 0.21) * U} y={1.1 * U} width={0.07 * U} height={(H - 2.2) * U} rx={0.035 * U} fill={ZONE} />
        <rect x={(PAD + 15.4) * U} y={(PAD + 3.64) * U} width={2.7 * U} height={0.09 * U} rx={0.045 * U} fill={ZONE} />
      </svg>
      <canvas
        ref={canvasRef}
        className="pointer-events-none absolute"
        style={{
          left: pct(plate.x, W),
          top: pct(plate.y, H),
          width: pct(plate.w, W),
          height: pct(plate.h, H),
          clipPath: 'inset(0 round 6px)',
        }}
      />
      <svg
        ref={capsRef}
        className="absolute inset-0 h-full w-full"
        viewBox={`0 0 ${W * U} ${H * U}`}
        style={pick ? { cursor: 'crosshair', touchAction: 'none' } : undefined}
        onPointerDown={onPickDown}
        onPointerMove={(e) => {
          const d = drag.current
          if (d) {
            if (!d.moved && Math.hypot(e.clientX - d.cx, e.clientY - d.cy) > 4) d.moved = true
            if (d.moved) {
              const [x, y] = toSvg(e)
              showBand(d.x, d.y, x, y, d.remove || e.altKey)
            }
            return
          }
          const el = (e.target as Element).closest('[data-i]')
          setHover(el ? Number(el.getAttribute('data-i')) : -1)
        }}
        onPointerUp={onPickUp}
        onPointerCancel={() => {
          drag.current = null
          hideBand()
        }}
        onPointerLeave={() => setHover(-1)}
      >
        <defs>
          <linearGradient id="kb-skirt" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#21211F" />
            <stop offset="1" stopColor="#121211" />
          </linearGradient>
          <linearGradient id="kb-dish" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#2D2D2B" />
            <stop offset="1" stopColor="#242422" />
          </linearGradient>
        </defs>
        <g transform={`translate(${PAD * U} ${PAD * U})`}>
          {caps}
          {pick && <PickMarks geom={geom} keys={pick.keys} />}
        </g>
        <rect ref={bandRef} rx={4} strokeWidth={2} pointerEvents="none" style={{ display: 'none' }} />
      </svg>
    </div>
  )
})

type Box = { x: number; y: number; w: number; h: number }

function Cap({
  k,
  set,
  skirtRef,
  tintRef,
  legendRef,
}: {
  k: KeyGeom
  set: LegendSet
  skirtRef: (el: SVGRectElement | null) => void
  tintRef: (el: SVGRectElement | null) => void
  legendRef: (el: SVGGElement | null) => void
}) {
  const x = k.x * U
  const y = k.y * U
  const w = k.w * U
  const h = k.h * U
  const top: Box = { x: x + 0.14 * U, y: y + 0.075 * U, w: w - 0.28 * U, h: h - 0.29 * U }
  return (
    <g data-i={k.index}>
      <rect
        ref={skirtRef}
        x={x + 0.045 * U}
        y={y + 0.045 * U}
        width={w - 0.09 * U}
        height={h - 0.09 * U}
        rx={0.1 * U}
        fill="url(#kb-skirt)"
        stroke={SKIRT_STROKE}
        strokeWidth={1.4}
      />
      <rect x={top.x} y={top.y} width={top.w} height={top.h} rx={0.075 * U} fill="url(#kb-dish)" stroke="rgba(255,255,255,0.045)" strokeWidth={1} />
      <rect ref={tintRef} x={top.x} y={top.y} width={top.w} height={top.h} rx={0.075 * U} fill="#000" opacity={0} />
      <Legend k={k} set={set} top={top} refCb={legendRef} />
    </g>
  )
}

/** Tuş baskısı. Rengi kapsayan grupta (fill): LED rengi tek yerden yazılır, alt öğeler devralır. */
function Legend({ k, set, top, refCb }: { k: KeyGeom; set: LegendSet; top: Box; refCb: (el: SVGGElement | null) => void }) {
  const cx = top.x + top.w / 2
  const cy = top.y + top.h / 2
  if (k.id in ARROWS) {
    const s = 0.1 * U
    const d =
      `M ${cx} ${cy - s} L ${cx + s * 0.85} ${cy + s * 0.05} L ${cx + s * 0.3} ${cy + s * 0.05} ` +
      `L ${cx + s * 0.3} ${cy + s} L ${cx - s * 0.3} ${cy + s} L ${cx - s * 0.3} ${cy + s * 0.05} ` +
      `L ${cx - s * 0.85} ${cy + s * 0.05} Z`
    return (
      <g ref={refCb} fill={LEGEND_OFF}>
        <path d={d} transform={`rotate(${ARROWS[k.id]} ${cx} ${cy})`} />
      </g>
    )
  }
  if (!k.label) return <g ref={refCb} fill={LEGEND_OFF} />
  const l = legendFor(set, k.id, k.label)
  if (l.main.length === 1) {
    const small = { font: `500 ${0.15 * U}px Barlow` }
    return (
      <g ref={refCb} fill={LEGEND_OFF}>
        {l.shift && (
          <text x={cx} y={cy - 0.1 * U} textAnchor="middle" dominantBaseline="central" style={small} opacity={0.75}>
            {l.shift}
          </text>
        )}
        {l.corner && (
          <text x={top.x + 0.07 * U} y={top.y + 0.1 * U} dominantBaseline="central" style={small} opacity={0.6}>
            {l.corner}
          </text>
        )}
        <text
          x={cx}
          y={cy + (l.shift ? 0.1 : 0.01) * U}
          textAnchor="middle"
          dominantBaseline="central"
          style={{ font: `500 ${(l.shift ? 0.22 : 0.3) * U}px Barlow` }}
        >
          {l.main}
        </text>
      </g>
    )
  }
  const wide = k.w > 1.01
  return (
    <g ref={refCb} fill={LEGEND_OFF}>
      <text
        x={wide ? top.x + 0.13 * U : cx}
        y={cy + 0.01 * U}
        textAnchor={wide ? 'start' : 'middle'}
        dominantBaseline="central"
        style={{ font: `600 ${0.165 * U}px "Barlow Semi Condensed"`, letterSpacing: '0.06em' }}
      >
        {l.main.toUpperCase()}
      </text>
    </g>
  )
}

/** Hazır sahne küçük resmi: düz, sade. */
export const MiniBoard = memo(function MiniBoard({ geom, colors }: { geom: Geometry; colors: string }) {
  const buf = parseFrame(colors)
  const pad = 0.32
  return (
    <svg viewBox={`${-pad} ${-pad} ${geom.width + pad * 2} ${geom.height + pad * 2}`} className="block w-full" aria-hidden>
      <rect x={-pad} y={-pad} width={geom.width + pad * 2} height={geom.height + pad * 2} rx={0.36} fill="#1D1D1C" />
      {geom.keys.map((k) => {
        const i = k.index
        const on = buf[i * 3] | buf[i * 3 + 1] | buf[i * 3 + 2]
        return (
          <rect
            key={k.id}
            x={k.x + 0.08}
            y={k.y + 0.08}
            width={k.w - 0.16}
            height={k.h - 0.16}
            rx={0.12}
            fill={on ? css(ledToScreen(buf[i * 3], buf[i * 3 + 1], buf[i * 3 + 2])) : '#282826'}
          />
        )
      })}
    </svg>
  )
})

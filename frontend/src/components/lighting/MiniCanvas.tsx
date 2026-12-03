/** Küçük klavye çizimi (canvas): efekt listesi ve önizleme kartı. Kareler React'ten geçmez, oynatma rAF ile. */
import { memo, useEffect, useRef } from 'react'
import { css, ledToScreen, parseFrame } from '../../lib/color'
import type { Geometry } from '../../lib/geometry'

const PAD = 0.3
const OFF = '#262624'

function draw(cv: HTMLCanvasElement, geom: Geometry, frame: string | null) {
  const g = cv.getContext('2d')
  if (!g) return
  const W = geom.width + PAD * 2
  const s = cv.width / W
  g.clearRect(0, 0, cv.width, cv.height)
  g.fillStyle = '#1A1A19'
  g.beginPath()
  g.roundRect(0, 0, cv.width, cv.height, 0.3 * s)
  g.fill()
  const buf = frame ? parseFrame(frame) : null
  const r = 0.12 * s
  for (const k of geom.keys) {
    const i = k.index
    const on = buf && buf[i * 3] | buf[i * 3 + 1] | buf[i * 3 + 2]
    g.fillStyle = on ? css(ledToScreen(buf[i * 3], buf[i * 3 + 1], buf[i * 3 + 2])) : OFF
    g.beginPath()
    g.roundRect((k.x + PAD + 0.07) * s, (k.y + PAD + 0.07) * s, (k.w - 0.14) * s, (k.h - 0.14) * s, r)
    g.fill()
  }
}

/** poster: durağan kare; frames verilirse fps ile döngüde oynar */
export const MiniCanvas = memo(function MiniCanvas({
  geom,
  poster,
  frames,
  fps = 15,
  className = '',
}: {
  geom: Geometry
  poster: string | null
  frames?: string[] | null
  fps?: number
  className?: string
}) {
  const ref = useRef<HTMLCanvasElement>(null)
  const W = geom.width + PAD * 2
  const H = geom.height + PAD * 2

  useEffect(() => {
    const cv = ref.current!
    const fit = () => {
      const r = cv.getBoundingClientRect()
      const dpr = window.devicePixelRatio || 1
      cv.width = Math.max(1, Math.round(r.width * dpr))
      cv.height = Math.max(1, Math.round(r.height * dpr))
    }
    fit()
    if (!frames || frames.length === 0) {
      draw(cv, geom, poster)
      return
    }
    let raf = 0
    const t0 = performance.now()
    let last = -1
    const tick = () => {
      const i = Math.floor(((performance.now() - t0) / 1000) * fps) % frames.length
      if (i !== last) {
        draw(cv, geom, frames[i])
        last = i
      }
      raf = requestAnimationFrame(tick)
    }
    tick()
    return () => cancelAnimationFrame(raf)
  }, [geom, poster, frames, fps])

  return <canvas ref={ref} className={`block w-full ${className}`} style={{ aspectRatio: `${W} / ${H}` }} />
})

/** Köprü: arayüzün arka uçla tek konuşma yolu. `call()` istek, `on()` olay. Üç taşıyıcı, bu sırayla:
 *  1. uygulama penceresi (pywebview): gerçek Python
 *  2. tarayıcı + geliştirme köprüsü (python -m aula87 --serve, Vite /api'yi yönlendirir): gerçek Python, HTTP/SSE
 *  3. tarayıcı tek başına: sahte arka uç (mock.ts) */
import type { Events, Methods } from './types'

type Handler<T> = (data: T) => void
export type Dispatch = (event: string, data: unknown) => void
export interface Transport {
  call(method: string, params: unknown): Promise<unknown>
}

type PyResult = { ok: boolean; result?: unknown; error?: string }

declare global {
  interface Window {
    pywebview?: { api: { call(method: string, params: unknown): Promise<PyResult> } }
    __aulaEmit?: (batch: [string, unknown][]) => void
  }
}

function waitForPywebview(): Promise<void> {
  return new Promise((resolve) => {
    if (window.pywebview?.api?.call) return resolve()
    window.addEventListener('pywebviewready', () => resolve(), { once: true })
  })
}

async function devServerUp(): Promise<boolean> {
  try {
    const res = await fetch('/api/ping', { signal: AbortSignal.timeout(500) })
    return res.ok && (await res.json()).ok === true
  } catch {
    return false
  }
}

function unwrap(res: PyResult | null | undefined): unknown {
  if (!res || !res.ok) throw new Error(res?.error ?? 'bilinmeyen hata')
  return res.result
}

export type BridgeKind = 'app' | 'dev' | 'mock'

class Bridge {
  kind: BridgeKind = 'mock'
  private transport: Transport | null = null
  private handlers = new Map<string, Set<Handler<never>>>()
  private latest = new Map<string, unknown>()

  get mock() {
    return this.kind === 'mock'
  }

  async init(): Promise<void> {
    const emit = (batch: [string, unknown][]) => {
      for (const [event, data] of batch) this.dispatch(event, data)
    }
    // Uygulama penceresi kendini kullanıcı ajanına "Aula87/x" ekleyerek tanıtır
    if (navigator.userAgent.includes('Aula87/')) {
      await waitForPywebview()
      this.kind = 'app'
      this.transport = { call: async (method, params) => unwrap(await window.pywebview!.api.call(method, params ?? null)) }
      window.__aulaEmit = emit
    } else if (await devServerUp()) {
      this.kind = 'dev'
      this.transport = {
        call: async (method, params) => {
          const res = await fetch('/api/call', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ method, params: params ?? null }),
          })
          return unwrap(await res.json())
        },
      }
      const events = new EventSource('/api/events')
      let opened = false
      // köprü yeniden başlatılınca (Python kodu değişti) sayfa da baştan yüklensin: durum taze gelsin
      events.onopen = () => (opened ? location.reload() : (opened = true))
      events.onmessage = (e) => emit(JSON.parse(e.data))
    } else {
      const { createMock } = await import('./mock')
      this.kind = 'mock'
      this.transport = createMock((event, data) => this.dispatch(event, data))
    }
  }

  call<K extends keyof Methods>(
    method: K,
    ...params: Methods[K][0] extends void ? [] : [Methods[K][0]]
  ): Promise<Methods[K][1]> {
    return this.transport!.call(method, params[0] ?? null) as Promise<Methods[K][1]>
  }

  on<K extends keyof Events>(event: K, fn: Handler<Events[K]>): () => void {
    let set = this.handlers.get(event)
    if (!set) this.handlers.set(event, (set = new Set()))
    set.add(fn as Handler<never>)
    return () => {
      set.delete(fn as Handler<never>)
    }
  }

  /** Bir olayın en son verisi. Sonradan açılan bileşen boş başlamasın diye: arka uç aynı kareyi tekrar
   *  göndermez, sabit bir sahnede sayfa değişince yeni klavye çizimi başka kare görmezdi. */
  last<K extends keyof Events>(event: K): Events[K] | undefined {
    return this.latest.get(event) as Events[K] | undefined
  }

  private dispatch(event: string, data: unknown) {
    this.latest.set(event, data)
    const set = this.handlers.get(event)
    if (!set) return
    for (const fn of set) (fn as Handler<unknown>)(data)
  }
}

export const bridge = new Bridge()

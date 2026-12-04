// Arayüzün ekran görüntüsü: başsız Edge'i CDP ile sürer (Node 22+'nın yerleşik WebSocket'i yeter, kurulum yok).
// Önce geliştirme köprüsü (backend: python -m aula87 --serve) ve Vite (npm --prefix frontend run dev) açık olmalı.
//
//   node tools/ui_shot.mjs <çıktı.png> [sayfa=Aydınlatma] [sahne adı | -] [genişlik=1440] [yükseklik=900]
//
// Sayfa adresle seçilemiyor: betik soldaki raydan sayfanın düğmesine, verilirse sonra sahne satırına tıklar.
// Sahneye tıklamak onu köprüde etkin yapar (köprünün ayarları ayrı: %APPDATA%\Aula87\dev). Görüntü 2x çözünürlükte.
// Sahne seçmeden boyut vermek için sahne yerine "-" (PowerShell boş metni yutar).
import { spawn } from 'node:child_process'
import { writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const [, , outPath, pageName = 'Aydınlatma', rawScene = '', W = '1440', H = '900', ...clicks] = process.argv
const sceneName = rawScene === '-' ? '' : rawScene
if (!outPath) {
  console.error('kullanım: node tools/ui_shot.mjs <çıktı.png> [sayfa] [sahne adı] [genişlik] [yükseklik] [tıklanacak yazı ...]')
  process.exit(2)
}
const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
const PORT = 9333
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const edge = spawn(
  EDGE,
  [
    '--headless=new',
    `--remote-debugging-port=${PORT}`,
    `--user-data-dir=${join(tmpdir(), 'aula87-ui-shot')}`,
    '--no-first-run',
    '--no-default-browser-check',
    '--disable-extensions',
    '--hide-scrollbars',
    'about:blank',
  ],
  { stdio: 'ignore' },
)

async function pageTarget() {
  for (let i = 0; i < 60; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json()
      const page = list.find((t) => t.type === 'page')
      if (page) return page
    } catch {}
    await sleep(250)
  }
  throw new Error('Edge açılmadı')
}

try {
  const ws = new WebSocket((await pageTarget()).webSocketDebuggerUrl)
  await new Promise((ok, fail) => {
    ws.onopen = ok
    ws.onerror = fail
  })
  let seq = 0
  const waiting = new Map()
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data)
    if (m.id && waiting.has(m.id)) {
      waiting.get(m.id)(m)
      waiting.delete(m.id)
    }
  }
  const send = (method, params = {}) =>
    new Promise((ok) => {
      const id = ++seq
      waiting.set(id, ok)
      ws.send(JSON.stringify({ id, method, params }))
    })
  const js = async (expr) => {
    const m = await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true })
    if (m.result?.exceptionDetails) throw new Error(m.result.exceptionDetails.text)
    return m.result?.result?.value
  }

  await send('Emulation.setDeviceMetricsOverride', { width: Number(W), height: Number(H), deviceScaleFactor: 2, mobile: false })
  await send('Page.enable')
  await send('Page.navigate', { url: 'http://localhost:5173/' })
  await sleep(3000)
  const page = await js(`(() => {
    const b = [...document.querySelectorAll('nav button')].find((b) => (b.getAttribute('aria-label') || b.textContent).trim() === ${JSON.stringify(pageName)})
    b?.click()
    return !!b
  })()`)
  if (!page) throw new Error(`sayfa bulunamadı: ${pageName} (köprü ve Vite açık mı?)`)
  await sleep(1500)
  if (sceneName) {
    const scene = await js(`(() => {
      const el = [...document.querySelectorAll('[role=button] *')].find((e) => e.children.length === 0 && e.textContent.trim() === ${JSON.stringify(sceneName)})
      el?.closest('[role=button]')?.click()
      return !!el
    })()`)
    if (!scene) throw new Error(`sahne bulunamadı: ${sceneName}`)
    await sleep(3000)
  }
  // sonra verilen yazılara sırayla tıklanır (sekme, katman satırı…): yazısı tam eşleşen en içteki görünür öğe.
  // Gerçek fare olayıyla (CDP): Radix sekmeleri click'e değil mousedown'a bakar, el.click() onları değiştirmez.
  for (const text of clicks) {
    const at = await js(`(() => {
      const el = [...document.querySelectorAll('body *')].find((e) => {
        if (e.children.length !== 0 || e.textContent.trim() !== ${JSON.stringify(text)}) return false
        const r = e.getBoundingClientRect()
        return r.width > 0 && r.height > 0
      })
      if (!el) return null
      const r = el.getBoundingClientRect()
      return { x: r.left + r.width / 2, y: r.top + r.height / 2 }
    })()`)
    if (!at) throw new Error(`tıklanacak yazı bulunamadı: ${text}`)
    await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: at.x, y: at.y })
    await send('Input.dispatchMouseEvent', { type: 'mousePressed', x: at.x, y: at.y, button: 'left', clickCount: 1 })
    await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: at.x, y: at.y, button: 'left', clickCount: 1 })
    await sleep(1500)
  }
  // başsız Edge, CDP tıklamasından sonra odak çerçevesini gösteriyor (gerçek farede görünmez): görüntüye girmesin
  if (clicks.length) {
    await js('document.activeElement?.blur?.()')
    await sleep(300)
  }
  const shot = await send('Page.captureScreenshot', { format: 'png' })
  writeFileSync(outPath, Buffer.from(shot.result.data, 'base64'))
  console.log('kaydedildi:', outPath)
  ws.close()
} finally {
  edge.kill()
}

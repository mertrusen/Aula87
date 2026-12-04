/** Tuş atama ve makrolar: klavyenin donanım komutu henüz çözülmedi. Ne olduğunu ve ne yapılabileceğini dürüstçe anlatır. */
import { KeyboardIcon, LightningIcon, type Icon } from '@phosphor-icons/react'
import { TopBar } from '../components/TopBar'
import { t, tk } from '../i18n'
import type { Page } from '../store/app'

type Pending = Extract<Page, 'keymap' | 'macros'>

const PAGES: Record<Pending, { title: string; icon: Icon; text: string; items: string[] }> = {
  keymap: {
    title: tk('Tuş Atama'),
    icon: KeyboardIcon,
    text: tk('Klavyenin kendi hafızasına tuş atama komutu henüz çözülmedi. Yanlış bir komut tuşları bozabileceği için Aula87 tahminle yazmıyor.'),
    items: [
      tk('Resmi uygulamayla yaptığın atamalar (ör. numpad) klavyede durur; Aula87 onlara dokunmaz.'),
      tk('Komut çözülünce atamalar buradan yapılacak ve uygulama kapalıyken de klavyede kalacak.'),
      tk('Çözmek için resmi uygulamada bir atama yapılırken USB kaydı alınması gerekiyor (PROTOCOL.md).'),
    ],
  },
  macros: {
    title: tk('Makrolar'),
    icon: LightningIcon,
    text: tk('Makrolar da klavyenin hafızasına yazılıyor ve o komut da henüz çözülmedi.'),
    items: [
      tk('Resmi uygulamayla kaydettiğin makrolar klavyede durur; Aula87 onları silmez.'),
      tk('Komut çözülünce makro kaydedici ve düzenleyici buraya gelecek.'),
    ],
  },
}

export function Placeholder({ page }: { page: Exclude<Page, 'overview' | 'lighting' | 'profiles' | 'settings'> }) {
  const p = PAGES[page]
  return (
    <>
      <TopBar title={t(p.title)} />
      <div className="grid min-h-0 flex-1 place-items-center bg-stage">
        <div className="w-[460px]">
          <p.icon size={34} weight="light" className="text-faint" />
          <h2 className="mt-4 text-xl font-medium text-text">{t(p.title)}</h2>
          <p className="mt-1.5 text-base leading-[21px] text-muted">{t(p.text)}</p>
          <ul className="mt-5 flex flex-col gap-2 border-l border-line pl-4 text-sm leading-[19px] text-dim">
            {p.items.map((it) => (
              <li key={it}>{t(it)}</li>
            ))}
          </ul>
          <div className="label mt-6 text-faint">{t('Protokol bekleniyor')}</div>
        </div>
      </div>
    </>
  )
}

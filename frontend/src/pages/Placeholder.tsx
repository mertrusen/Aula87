import { GearSixIcon, KeyboardIcon, LightningIcon, StackIcon, type Icon } from '@phosphor-icons/react'
import { TopBar } from '../components/TopBar'
import type { Page } from '../store/app'

const PAGES: Record<Exclude<Page, 'overview' | 'lighting'>, { title: string; icon: Icon; text: string; items: string[] }> = {
  keymap: {
    title: 'Tuş Atama',
    icon: KeyboardIcon,
    text: 'Tuşları yeniden ata, katman kur.',
    items: [
      'Tek tuş atama (ör. Caps Lock → Esc)',
      'Win basılıyken numpad katmanı',
      'Katman açıkken tuşlar kendi renginde yanar',
      'Panik kısayolu: Ctrl + Alt + Shift + Pause',
    ],
  },
  macros: {
    title: 'Makrolar',
    icon: LightningIcon,
    text: 'Kaydet, düzenle, bir tuşa ata.',
    items: ['Makro kaydedici', 'Zaman çizelgesinde düzenleme: gecikme, tekrar, basılı tutma'],
  },
  profiles: {
    title: 'Profiller',
    icon: StackIcon,
    text: 'Öne gelen programa göre kendiliğinden değişen profiller.',
    items: [
      'Premiere Pro, DaVinci Resolve, After Effects hazır profilleri',
      'Program öne gelince ~300 ms içinde geçiş',
      'Her profilde ışık ve tuş atama birlikte',
    ],
  },
  settings: {
    title: 'Ayarlar',
    icon: GearSixIcon,
    text: 'Uygulama tercihleri.',
    items: ['Windows ile başlat (tepside)', 'Kapatınca tepside çalışmaya devam et', 'Çıkışta klavyede kalacak efekt'],
  },
}

export function Placeholder({ page }: { page: Exclude<Page, 'overview' | 'lighting'> }) {
  const p = PAGES[page]
  return (
    <>
      <TopBar title={p.title} />
      <div className="grid min-h-0 flex-1 place-items-center bg-stage">
        <div className="w-[420px]">
          <p.icon size={34} weight="light" className="text-faint" />
          <h2 className="mt-4 text-xl font-medium text-text">{p.title}</h2>
          <p className="mt-1.5 text-base text-muted">{p.text}</p>
          <ul className="mt-5 flex flex-col gap-2 border-l border-line pl-4 text-sm text-dim">
            {p.items.map((it) => (
              <li key={it}>{it}</li>
            ))}
          </ul>
          <div className="label mt-6 text-faint">Hazırlanıyor</div>
        </div>
      </div>
    </>
  )
}

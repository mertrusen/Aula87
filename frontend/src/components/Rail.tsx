import {
  GearSixIcon,
  KeyboardIcon,
  LightbulbIcon,
  LightningIcon,
  SquaresFourIcon,
  StackIcon,
  type Icon,
} from '@phosphor-icons/react'
import { t, tk } from '../i18n'
import { actions, useApp, type Page } from '../store/app'
import { BrandMark, Tip } from './ui'

const NAV: { id: Page; label: string; icon: Icon }[] = [
  { id: 'overview', label: tk('Genel Bakış'), icon: SquaresFourIcon },
  { id: 'lighting', label: tk('Aydınlatma'), icon: LightbulbIcon },
  { id: 'keymap', label: tk('Tuş Atama'), icon: KeyboardIcon },
  { id: 'macros', label: tk('Makrolar'), icon: LightningIcon },
  { id: 'profiles', label: tk('Profiller'), icon: StackIcon },
]

function RailButton({ id, label, icon: I }: { id: Page; label: string; icon: Icon }) {
  const active = useApp((s) => s.page === id)
  return (
    <Tip label={t(label)}>
      <button
        aria-label={t(label)}
        aria-current={active ? 'page' : undefined}
        onClick={() => actions.setPage(id)}
        className={`relative grid size-10 place-items-center rounded-md transition-colors duration-150 ${
          active ? 'bg-panel text-text' : 'text-muted hover:bg-panel/60 hover:text-dim'
        }`}
      >
        {active && <span className="absolute -left-[6px] top-[11px] h-[18px] w-[2px] rounded-full bg-tally" />}
        <I size={21} weight="light" />
      </button>
    </Tip>
  )
}

export function Rail() {
  return (
    <nav className="flex w-[52px] shrink-0 flex-col items-center gap-1 border-r border-line bg-base pb-2 pt-3">
      <div className="mb-3 grid size-10 place-items-center">
        <BrandMark />
      </div>
      {NAV.map((n) => (
        <RailButton key={n.id} {...n} />
      ))}
      <div className="flex-1" />
      <RailButton id="settings" label={tk('Ayarlar')} icon={GearSixIcon} />
    </nav>
  )
}

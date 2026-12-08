import { Tooltip } from 'radix-ui'
import { Rail } from './components/Rail'
import { Toast } from './components/Toast'
import { resolveLang, setLang } from './i18n'
import { Keymap } from './pages/Keymap'
import { Lighting } from './pages/Lighting'
import { Macros } from './pages/Macros'
import { Overview } from './pages/Overview'
import { Profiles } from './pages/Profiles'
import { Settings } from './pages/Settings'
import { useApp } from './store/app'

export function App() {
  const page = useApp((s) => s.page)
  const lang = useApp((s) => resolveLang(s.settings))
  // dil, çocuklar çizilmeden önce ayarlanır; key değişince bütün ağaç yeni dille yeniden kurulur
  setLang(lang)
  return (
    <Tooltip.Provider delayDuration={350} skipDelayDuration={150}>
      <div key={lang} className="flex h-full">
        <Rail />
        <main className="relative flex min-w-0 flex-1 flex-col">
          {page === 'overview' ? (
            <Overview />
          ) : page === 'lighting' ? (
            <Lighting />
          ) : page === 'profiles' ? (
            <Profiles />
          ) : page === 'settings' ? (
            <Settings />
          ) : page === 'keymap' ? (
            <Keymap />
          ) : (
            <Macros />
          )}
          {/* Aydınlatma sayfası bildirimi kendi önizlemesinin altında gösterir */}
          {page !== 'lighting' && <Toast className="absolute bottom-6" />}
        </main>
      </div>
    </Tooltip.Provider>
  )
}

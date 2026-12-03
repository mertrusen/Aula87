import { Tooltip } from 'radix-ui'
import { Rail } from './components/Rail'
import { Lighting } from './pages/Lighting'
import { Overview } from './pages/Overview'
import { Placeholder } from './pages/Placeholder'
import { useApp } from './store/app'

export function App() {
  const page = useApp((s) => s.page)
  return (
    <Tooltip.Provider delayDuration={350} skipDelayDuration={150}>
      <div className="flex h-full">
        <Rail />
        <main className="flex min-w-0 flex-1 flex-col">
          {page === 'overview' ? <Overview /> : page === 'lighting' ? <Lighting /> : <Placeholder page={page} />}
        </main>
      </div>
    </Tooltip.Provider>
  )
}

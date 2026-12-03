import { BottomPanel } from '../components/BottomPanel'
import { OverviewInspector } from '../components/OverviewInspector'
import { TopBar } from '../components/TopBar'
import { Viewer } from '../components/Viewer'

/** Kurgu programı düzeni: ortada viewer, sağda Inspector (tam boy), altta panel. */
export function Overview() {
  return (
    <>
      <TopBar title="Genel Bakış" />
      <div className="grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)_300px] grid-rows-[minmax(0,1fr)_224px]">
        <Viewer />
        <OverviewInspector />
        <BottomPanel />
      </div>
    </>
  )
}

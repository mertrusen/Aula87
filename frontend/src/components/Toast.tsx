import { WarningIcon } from '@phosphor-icons/react'
import { tx } from '../i18n'
import { useApp } from '../store/app'

/** Kısa uyarı (işlem yapılamadı vb.): 4 sn görünür. Konumu çağıran verir (absolute bottom-…). */
export function Toast({ className = '' }: { className?: string }) {
  const toast = useApp((s) => s.toast)
  if (!toast) return null
  return (
    <div
      key={toast.id}
      role="status"
      className={`${className} left-1/2 z-20 flex max-w-[80%] -translate-x-1/2 items-center gap-2 rounded-lg border border-line-strong bg-raised px-3 py-2 shadow-pop`}
    >
      <WarningIcon size={15} weight="light" className="shrink-0 text-tally" />
      <span className="text-sm text-text">{tx(toast.text)}</span>
    </div>
  )
}

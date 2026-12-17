import { CheckCircle2, AlertTriangle, Info, X, XCircle } from 'lucide-react'

export interface ToastMessage {
  id: number
  kind: 'success' | 'error' | 'warn' | 'info'
  text: string
}

export function ToastContainer({
  toasts,
  onDismiss,
}: {
  toasts: ToastMessage[]
  onDismiss: (id: number) => void
}) {
  if (!toasts.length) return null
  return (
    <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 max-w-sm pointer-events-none">
      {toasts.map((t) => {
        const styles = {
          success: 'border-emerald-500/40 bg-emerald-950/90 text-emerald-100',
          error: 'border-rose-500/40 bg-rose-950/90 text-rose-100',
          warn: 'border-amber-500/40 bg-amber-950/90 text-amber-100',
          info: 'border-indigo-500/40 bg-slate-900/95 text-slate-100',
        }[t.kind]
        const Icon = {
          success: CheckCircle2,
          error: XCircle,
          warn: AlertTriangle,
          info: Info,
        }[t.kind]
        return (
          <div
            key={t.id}
            className={`pointer-events-auto flex items-start gap-2.5 rounded-xl border px-3.5 py-2.5 text-sm shadow-2xl backdrop-blur-md animate-fadeSlideUp ${styles}`}
          >
            <Icon className="w-4 h-4 mt-0.5 shrink-0" />
            <span className="leading-snug flex-1">{t.text}</span>
            <button onClick={() => onDismiss(t.id)} className="opacity-60 hover:opacity-100">
              <X className="w-4 h-4" />
            </button>
          </div>
        )
      })}
    </div>
  )
}

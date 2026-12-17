import { useState } from 'react'
import { ArrowRight, BookOpen, Plus, ShieldAlert, Trash2 } from 'lucide-react'
import { api } from '../lib/api'
import type { AppSettings, BannedWordRule, PronunciationRule } from '../lib/types'

interface Props {
  pronunciations: PronunciationRule[]
  bannedWords: BannedWordRule[]
  settings: AppSettings
  onRefresh: () => Promise<void>
  onUpdateSettings: (values: Record<string, any>) => Promise<void>
  onNotify: (kind: 'success' | 'error' | 'warn' | 'info', text: string) => void
}

export function SpeechGuardPage({ pronunciations, bannedWords, settings, onRefresh, onUpdateSettings, onNotify }: Props) {
  const [pPat, setPPat] = useState('')
  const [pRep, setPRep] = useState('')
  const [pNote, setPNote] = useState('')
  const [bPat, setBPat] = useState('')
  const [bAct, setBAct] = useState<'replace' | 'block'>('replace')
  const [bRep, setBRep] = useState('')
  const [bReason, setBReason] = useState('')
  const [sample, setSample] = useState('TOPGIA sale 119k fs HN, giao 1-2 ngày! Ai cao 1m60 52kg ib zalo hoặc shopee nhé.')
  const [guardRes, setGuardRes] = useState<any>(null)

  const addPron = async () => {
    if (!pPat.trim() || !pRep.trim()) return
    try {
      await api.post('/api/pronunciations', { pattern: pPat.trim(), replacement: pRep.trim(), note: pNote.trim() })
      setPPat('')
      setPRep('')
      setPNote('')
      await onRefresh()
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  const addBanned = async () => {
    if (!bPat.trim()) return
    try {
      await api.post('/api/banned-words', { pattern: bPat.trim(), action: bAct, replacement: bRep.trim(), reason: bReason.trim() })
      setBPat('')
      setBRep('')
      setBReason('')
      await onRefresh()
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  const testGuard = async () => {
    try {
      setGuardRes(await api.post('/api/test/text-guard', { text: sample }))
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  return (
    <div className="space-y-4 h-full overflow-y-auto pr-1">
      {/* Sandbox Tester */}
      <div className="rounded-2xl bg-studio-panel border border-studio-border p-4 space-y-2.5">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <h3 className="text-sm font-bold text-white">Sandbox kiểm tra phát âm & lọc từ cấm</h3>
          <label className="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={Boolean(settings.auto_number_normalize)}
              onChange={(e) => onUpdateSettings({ auto_number_normalize: e.target.checked })}
              className="accent-indigo-500"
            />
            Tự đổi số & đơn vị tiếng Việt (119k, 1m60, 52kg, 100%, 1-2)
          </label>
        </div>
        <div className="flex gap-2">
          <input
            value={sample}
            onChange={(e) => setSample(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && testGuard()}
            className="flex-1 rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-xs text-white"
          />
          <button onClick={testGuard} className="rounded-xl bg-indigo-600 hover:bg-indigo-500 px-4 py-2 text-xs font-bold text-white">
            Chạy thử
          </button>
        </div>
        {guardRes && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 text-xs">
            <div className={`rounded-xl border p-3 ${guardRes.blocked ? 'bg-rose-950/50 border-rose-500/40' : 'bg-studio-card border-studio-border'}`}>
              <p className="text-[10px] font-bold uppercase text-amber-300 mb-1">
                1. Sau lọc từ cấm {guardRes.blocked ? '(BỊ CHẶN HOÀN TOÀN)' : `(${guardRes.matches.length} khớp)`}
              </p>
              <p className="text-slate-100">{guardRes.after_guard}</p>
            </div>
            <div className="rounded-xl bg-studio-card border border-studio-border p-3">
              <p className="text-[10px] font-bold uppercase text-emerald-400 mb-1">2. Văn bản gửi vào TTS</p>
              <p className="text-emerald-100">{guardRes.after_tts_normalize}</p>
            </div>
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Pronunciation Dictionary */}
        <div className="rounded-2xl bg-studio-panel border border-studio-border p-4 space-y-3">
          <div className="flex items-center gap-2">
            <BookOpen className="w-4 h-4 text-emerald-400" />
            <h3 className="text-sm font-bold text-white">Từ điển phát âm TTS ({pronunciations.length})</h3>
          </div>
          <div className="grid grid-cols-12 gap-1.5 text-xs">
            <input
              value={pPat}
              onChange={(e) => setPPat(e.target.value)}
              placeholder="Từ gốc (TOPGIA)"
              className="col-span-4 rounded-lg bg-studio-card border border-studio-border px-2.5 py-1.5 text-white"
            />
            <input
              value={pRep}
              onChange={(e) => setPRep(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && addPron()}
              placeholder="Cách đọc (Tốp Gia)"
              className="col-span-4 rounded-lg bg-studio-card border border-studio-border px-2.5 py-1.5 text-white"
            />
            <input
              value={pNote}
              onChange={(e) => setPNote(e.target.value)}
              placeholder="Ghi chú"
              className="col-span-3 rounded-lg bg-studio-card border border-studio-border px-2 py-1.5 text-white"
            />
            <button onClick={addPron} className="col-span-1 rounded-lg bg-emerald-600 hover:bg-emerald-500 flex items-center justify-center text-white">
              <Plus className="w-4 h-4" />
            </button>
          </div>
          <div className="max-h-[420px] overflow-y-auto divide-y divide-studio-border/60 text-xs">
            {pronunciations.map((r) => (
              <div key={r.id} className="flex items-center gap-2 py-2">
                <span className="font-mono font-semibold text-indigo-300 bg-indigo-500/10 px-2 py-0.5 rounded">{r.pattern}</span>
                <ArrowRight className="w-3 h-3 text-slate-500 shrink-0" />
                <span className="font-medium text-emerald-200">{r.replacement}</span>
                {r.note && <span className="text-[10px] text-slate-500 truncate flex-1">({r.note})</span>}
                <button onClick={() => api.del(`/api/pronunciations/${r.id}`).then(onRefresh)} className="ml-auto text-slate-500 hover:text-rose-400">
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>

        {/* Banned Words */}
        <div className="rounded-2xl bg-studio-panel border border-studio-border p-4 space-y-3">
          <div className="flex items-center gap-2">
            <ShieldAlert className="w-4 h-4 text-rose-400" />
            <h3 className="text-sm font-bold text-white">Bộ lọc từ cấm TikTok Shop ({bannedWords.length})</h3>
          </div>
          <div className="grid grid-cols-12 gap-1.5 text-xs">
            <input
              value={bPat}
              onChange={(e) => setBPat(e.target.value)}
              placeholder="Từ cấm (zalo)"
              className="col-span-3 rounded-lg bg-studio-card border border-studio-border px-2.5 py-1.5 text-white"
            />
            <select
              value={bAct}
              onChange={(e) => setBAct(e.target.value as any)}
              className="col-span-2 rounded-lg bg-studio-card border border-studio-border px-1.5 py-1.5 text-white"
            >
              <option value="replace">Thay</option>
              <option value="block">Chặn</option>
            </select>
            <input
              value={bRep}
              onChange={(e) => setBRep(e.target.value)}
              placeholder="Cụm thay thế an toàn"
              className="col-span-4 rounded-lg bg-studio-card border border-studio-border px-2 py-1.5 text-white"
            />
            <input
              value={bReason}
              onChange={(e) => setBReason(e.target.value)}
              placeholder="Lý do"
              className="col-span-2 rounded-lg bg-studio-card border border-studio-border px-2 py-1.5 text-white"
            />
            <button onClick={addBanned} className="col-span-1 rounded-lg bg-rose-600 hover:bg-rose-500 flex items-center justify-center text-white">
              <Plus className="w-4 h-4" />
            </button>
          </div>
          <div className="max-h-[420px] overflow-y-auto divide-y divide-studio-border/60 text-xs">
            {bannedWords.map((r) => (
              <div key={r.id} className="flex items-center gap-2 py-2">
                <span className="font-semibold text-rose-300 bg-rose-500/10 px-2 py-0.5 rounded">{r.pattern}</span>
                <span className={`text-[9px] font-bold uppercase px-1.5 py-0.5 rounded ${r.action === 'block' ? 'bg-rose-600/30 text-rose-200' : 'bg-amber-500/20 text-amber-200'}`}>
                  {r.action === 'block' ? 'CHẶN' : 'THAY'}
                </span>
                {r.replacement && <span className="text-slate-200 truncate">→ {r.replacement}</span>}
                {r.reason && <span className="text-[10px] text-slate-500 truncate ml-auto">{r.reason}</span>}
                <button onClick={() => api.del(`/api/banned-words/${r.id}`).then(onRefresh)} className="text-slate-500 hover:text-rose-400 shrink-0">
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}

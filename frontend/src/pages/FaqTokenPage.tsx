import { useState } from 'react'
import { Coins, FlaskConical, Plus, RotateCcw, Save, ShieldCheck, Trash2, Zap } from 'lucide-react'
import { api, formatNum, formatUsd, formatVnd } from '../lib/api'
import type { EngineStats, FaqItem } from '../lib/types'

interface Props {
  stats: EngineStats
  faqs: FaqItem[]
  onRefreshFaqs: () => Promise<void>
  onNotify: (kind: 'success' | 'error' | 'warn' | 'info', text: string) => void
}

const EMPTY_FAQ = {
  title: '',
  keywords: '',
  samples: '',
  spoken_reply: '',
  text_reply: '',
  priority: 1,
  cache_audio: 1,
  enabled: 1,
}

export function FaqTokenPage({ stats, faqs, onRefreshFaqs, onNotify }: Props) {
  const [editing, setEditing] = useState<any>(null)
  const [testNick, setTestNick] = useState('Mia Store Store 💗')
  const [testCmt, setTestCmt] = useState('Giá sao e')
  const [testRes, setTestRes] = useState<any>(null)

  const handleSave = async () => {
    if (!editing?.title?.trim() || !editing?.spoken_reply?.trim()) {
      return onNotify('warn', 'Nhập tiêu đề và câu trả lời giọng nói.')
    }
    try {
      const payload = { ...editing, priority: Number(editing.priority), cache_audio: editing.cache_audio ? 1 : 0, enabled: editing.enabled ? 1 : 0 }
      delete payload.id
      delete payload.hit_count
      delete payload.created_at
      if (editing.id) {
        await api.put(`/api/faqs/${editing.id}`, payload)
      } else {
        await api.post('/api/faqs', payload)
      }
      setEditing(null)
      await onRefreshFaqs()
      onNotify('success', 'Đã lưu FAQ vào bộ đệm Tầng 2.')
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  const runTest = async () => {
    try {
      const r = await api.post('/api/test/pipeline', { nickname: testNick, comment: testCmt })
      setTestRes(r)
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  const total = Math.max(1, stats.comments_total)
  const p1 = (stats.comments_t1_filtered / total) * 100
  const p2 = (stats.comments_t2_faq / total) * 100
  const p3 = (stats.comments_t3_llm / total) * 100

  return (
    <div className="space-y-4 h-full overflow-y-auto pr-1">
      {/* KPI Row */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="rounded-2xl bg-studio-panel border border-studio-border p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Tỷ lệ xử lý 0 token</span>
            <ShieldCheck className="w-4 h-4 text-emerald-400" />
          </div>
          <p className="mt-1.5 text-2xl font-extrabold text-emerald-400">{stats.zero_token_pct}%</p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            {stats.comments_t1_filtered} lọc rác + {stats.comments_t2_faq} FAQ / {stats.comments_total} cmt
          </p>
        </div>

        <div className="rounded-2xl bg-studio-panel border border-studio-border p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Chi phí phiên live</span>
            <Coins className="w-4 h-4 text-indigo-400" />
          </div>
          <p className="mt-1.5 text-2xl font-extrabold text-white">{formatVnd(stats.cost_vnd)}</p>
          <p className="text-[11px] text-slate-400 mt-0.5">
            {formatUsd(stats.cost_usd)} • Tiết kiệm{' '}
            <span className="text-emerald-400 font-semibold">{stats.money_saved_pct}%</span> so với {formatVnd(stats.naive_cost_vnd)}
          </p>
        </div>

        <div className="rounded-2xl bg-studio-panel border border-studio-border p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Prompt Cache Hit</span>
            <Zap className="w-4 h-4 text-amber-400" />
          </div>
          <p className="mt-1.5 text-2xl font-extrabold text-amber-300">{stats.prompt_cache_hit_pct}%</p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            In: {formatNum(stats.prompt_tokens)} ({formatNum(stats.cached_tokens)} hit) • Out: {formatNum(stats.completion_tokens)}
          </p>
        </div>

        <div className="rounded-2xl bg-studio-panel border border-studio-border p-4 flex flex-col justify-between">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Khung giờ DeepSeek</span>
            <button
              onClick={() => api.post('/api/stats/reset').then(() => onNotify('info', 'Đã reset bộ đếm token.'))}
              className="text-slate-500 hover:text-white"
              title="Reset thống kê"
            >
              <RotateCcw className="w-3.5 h-3.5" />
            </button>
          </div>
          <p className={`mt-1 text-lg font-extrabold ${stats.deepseek_is_peak ? 'text-amber-300' : 'text-emerald-400'}`}>
            {stats.deepseek_is_peak ? 'Giờ Peak (×2)' : 'Off-Peak (-50%)'}
          </p>
          <p className="text-[10px] text-slate-500">
            {stats.llm_calls} lượt LLM • {stats.tts_cache_hits}/{stats.tts_calls} TTS cache hit
          </p>
        </div>
      </div>

      {/* Funnel Bar */}
      <div className="rounded-2xl bg-studio-panel border border-studio-border p-4">
        <div className="flex items-center justify-between mb-2">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300">Phân bổ Phễu lọc 3 tầng</h3>
          <div className="flex gap-3 text-[11px]">
            <span className="text-slate-400">● T1 Lọc rác: {stats.comments_t1_filtered}</span>
            <span className="text-emerald-400">● T2 FAQ (0đ): {stats.comments_t2_faq}</span>
            <span className="text-violet-400">● T3 LLM Batch: {stats.comments_t3_llm}</span>
          </div>
        </div>
        <div className="h-3.5 w-full rounded-full bg-studio-card overflow-hidden flex">
          <div className="bg-slate-500 transition-all" style={{ width: `${p1}%` }} />
          <div className="bg-emerald-500 transition-all" style={{ width: `${p2}%` }} />
          <div className="bg-violet-500 transition-all" style={{ width: `${p3}%` }} />
        </div>
      </div>

      {/* Pipeline Dry-Run Tester */}
      <div className="rounded-2xl bg-studio-panel border border-studio-border p-4 space-y-2.5">
        <h3 className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-slate-200">
          <FlaskConical className="w-4 h-4 text-indigo-400" /> Test phễu 4 tầng (không tốn token)
        </h3>
        <div className="flex flex-wrap gap-2">
          <input
            value={testNick}
            onChange={(e) => setTestNick(e.target.value)}
            placeholder="Nickname gốc"
            className="w-52 rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-xs text-white"
          />
          <input
            value={testCmt}
            onChange={(e) => setTestCmt(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && runTest()}
            placeholder="Nội dung comment..."
            className="flex-1 min-w-[200px] rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-xs text-white"
          />
          <button
            onClick={runTest}
            className="rounded-xl bg-indigo-600 hover:bg-indigo-500 px-4 py-2 text-xs font-bold text-white"
          >
            Kiểm tra
          </button>
        </div>
        {testRes && (
          <div className="rounded-xl bg-studio-card border border-studio-border p-3 text-xs space-y-1">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="font-bold text-indigo-300">{testRes.tier}</span>
              <span className="text-slate-400">
                Tên sạch: <b className="text-white">{testRes.clean_nickname}</b> (gọi: {testRes.call_name})
              </span>
              <span className="text-slate-400">• Score FAQ: {testRes.faq_score}</span>
              <span className={testRes.tokens_saved ? 'text-emerald-400 font-semibold' : 'text-violet-300'}>
                • {testRes.tokens_saved ? '0 TOKEN' : 'Gọi LLM batch'}
              </span>
            </div>
            <p className="text-slate-300">{testRes.reason}</p>
            {testRes.preview_spoken && <p className="text-emerald-200">Giọng nói: “{testRes.preview_spoken}”</p>}
            {testRes.preview_tts && <p className="text-slate-400 text-[11px]">TTS chuẩn hóa: {testRes.preview_tts}</p>}
          </div>
        )}
      </div>

      {/* FAQ Repository */}
      <div className="rounded-2xl bg-studio-panel border border-studio-border p-4 space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-sm font-bold text-white">Kho FAQ Tầng 2 ({faqs.length} mẫu)</h3>
            <p className="text-[11px] text-slate-400">
              Hỗ trợ biến: <code className="text-indigo-300">{'{call_name}'}</code>,{' '}
              <code className="text-indigo-300">{'{sale_price}'}</code>,{' '}
              <code className="text-indigo-300">{'{cart_index}'}</code>,{' '}
              <code className="text-indigo-300">{'{product_name}'}</code>
            </p>
          </div>
          <button
            onClick={() => setEditing({ ...EMPTY_FAQ })}
            className="inline-flex items-center gap-1 rounded-xl bg-emerald-600 hover:bg-emerald-500 px-3 py-1.5 text-xs font-bold text-white"
          >
            <Plus className="w-3.5 h-3.5" /> Thêm FAQ
          </button>
        </div>

        {editing && (
          <div className="rounded-xl bg-studio-card border border-indigo-500/40 p-3.5 space-y-2.5 text-xs">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
              <input
                value={editing.title}
                onChange={(e) => setEditing({ ...editing, title: e.target.value })}
                placeholder="Tiêu đề (vd: Hỏi size)"
                className="rounded-lg bg-studio-bg border border-studio-border px-3 py-2 text-white"
              />
              <input
                value={editing.keywords}
                onChange={(e) => setEditing({ ...editing, keywords: e.target.value })}
                placeholder="Từ khóa cách nhau dấu phẩy (vd: size, sz, nặng, cao)"
                className="rounded-lg bg-studio-bg border border-studio-border px-3 py-2 text-white"
              />
              <select
                value={editing.priority}
                onChange={(e) => setEditing({ ...editing, priority: Number(e.target.value) })}
                className="rounded-lg bg-studio-bg border border-studio-border px-3 py-2 text-white"
              >
                <option value={0}>Ưu tiên P0 (Chốt đơn/khẩn)</option>
                <option value={1}>Ưu tiên P1 (Tư vấn thường)</option>
              </select>
            </div>
            <textarea
              rows={2}
              value={editing.samples}
              onChange={(e) => setEditing({ ...editing, samples: e.target.value })}
              placeholder="Các câu hỏi mẫu (mỗi dòng 1 câu)..."
              className="w-full rounded-lg bg-studio-bg border border-studio-border px-3 py-2 text-white"
            />
            <textarea
              rows={2}
              value={editing.spoken_reply}
              onChange={(e) => setEditing({ ...editing, spoken_reply: e.target.value })}
              placeholder="Câu trả lời giọng nói (AI sẽ đọc)..."
              className="w-full rounded-lg bg-studio-bg border border-studio-border px-3 py-2 text-white"
            />
            <input
              value={editing.text_reply}
              onChange={(e) => setEditing({ ...editing, text_reply: e.target.value })}
              placeholder="Câu trả lời text chat (ngắn gọn)..."
              className="w-full rounded-lg bg-studio-bg border border-studio-border px-3 py-2 text-white"
            />
            <div className="flex justify-end gap-2">
              <button onClick={() => setEditing(null)} className="rounded-lg bg-studio-elevated px-3 py-1.5 text-slate-300">
                Hủy
              </button>
              <button onClick={handleSave} className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3.5 py-1.5 font-bold text-white">
                <Save className="w-3.5 h-3.5" /> Lưu FAQ
              </button>
            </div>
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
          {faqs.map((f) => (
            <div key={f.id} className="rounded-xl bg-studio-card border border-studio-border p-3 text-xs space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 min-w-0">
                  <span className={`rounded px-1.5 py-0.5 text-[9px] font-bold ${f.priority === 0 ? 'bg-rose-500/20 text-rose-300' : 'bg-indigo-500/20 text-indigo-300'}`}>
                    P{f.priority}
                  </span>
                  <span className="font-bold text-white truncate">{f.title}</span>
                  <span className="text-[10px] text-emerald-400 font-mono">{f.hit_count} hit</span>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <button onClick={() => setEditing({ ...f })} className="text-[11px] text-indigo-400 hover:text-indigo-300">
                    Sửa
                  </button>
                  <button
                    onClick={() => api.del(`/api/faqs/${f.id}`).then(onRefreshFaqs)}
                    className="text-slate-500 hover:text-rose-400"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
              <p className="text-[10px] text-slate-500 truncate">KW: {f.keywords}</p>
              <p className="text-slate-200 leading-snug line-clamp-2">“{f.spoken_reply}”</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

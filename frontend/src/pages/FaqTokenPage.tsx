import { useState } from 'react'
import {
  BellRing,
  Coins,
  Database,
  FlaskConical,
  Play,
  Plus,
  RotateCcw,
  Save,
  Search,
  ShieldCheck,
  Trash2,
  Upload,
  Zap,
} from 'lucide-react'
import { api, formatNum, formatUsd, formatVnd } from '../lib/api'
import type { Announcement, EngineStats, FaqItem, KbDoc } from '../lib/types'

interface Props {
  stats: EngineStats
  faqs: FaqItem[]
  kbDocs: KbDoc[]
  announcements: Announcement[]
  budgetOk?: boolean
  budgetNote?: string
  onRefresh: () => Promise<void>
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

export function FaqTokenPage({ stats, faqs, kbDocs, announcements, budgetOk = true, budgetNote = '', onRefresh, onNotify }: Props) {
  const [subTab, setSubTab] = useState<'faq' | 'kb' | 'schedule'>('faq')
  const [editing, setEditing] = useState<any>(null)
  const [testNick, setTestNick] = useState('Mia Store Store 💗')
  const [testCmt, setTestCmt] = useState('Giá sao e')
  const [testRes, setTestRes] = useState<any>(null)

  // KB state
  const [kbTitle, setKbTitle] = useState('')
  const [kbContent, setKbContent] = useState('')
  const [kbQuery, setKbQuery] = useState('')
  const [kbHits, setKbHits] = useState<any[]>([])

  // Announcement state
  const [annTitle, setAnnTitle] = useState('')
  const [annContent, setAnnContent] = useState('')
  const [annInterval, setAnnInterval] = useState(10)

  const handleSaveFaq = async () => {
    if (!editing?.title?.trim() || !editing?.spoken_reply?.trim()) {
      return onNotify('warn', 'Nhập tiêu đề và câu trả lời giọng nói.')
    }
    try {
      const payload = { ...editing, priority: Number(editing.priority), cache_audio: editing.cache_audio ? 1 : 0, enabled: editing.enabled ? 1 : 0 }
      delete payload.id
      delete payload.hit_count
      delete payload.created_at
      if (editing.id) await api.put(`/api/faqs/${editing.id}`, payload)
      else await api.post('/api/faqs', payload)
      setEditing(null)
      await onRefresh()
      onNotify('success', 'Đã lưu FAQ vào bộ đệm Tầng 2.')
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  const runTest = async () => {
    try {
      setTestRes(await api.post('/api/test/pipeline', { nickname: testNick, comment: testCmt }))
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  const addKb = async () => {
    if (!kbTitle.trim() || !kbContent.trim()) return onNotify('warn', 'Nhập tiêu đề và nội dung tài liệu.')
    try {
      await api.post('/api/kb', { title: kbTitle.trim(), content: kbContent.trim(), enabled: 1 })
      setKbTitle('')
      setKbContent('')
      await onRefresh()
      onNotify('success', 'Đã thêm tài liệu vào Kho tri thức.')
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  const uploadKb = async (file?: File | null) => {
    if (!file) return
    try {
      await api.upload('/api/kb/upload', file)
      await onRefresh()
      onNotify('success', `Đã nạp file ${file.name} vào Kho tri thức.`)
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  const runKbSearch = async () => {
    if (!kbQuery.trim()) return
    try {
      const r = await api.post<{ hits: any[] }>('/api/kb/search', { query: kbQuery.trim(), top_k: 4 })
      setKbHits(r.hits || [])
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  const addAnn = async () => {
    if (!annTitle.trim() || !annContent.trim()) return onNotify('warn', 'Nhập tiêu đề và nội dung câu nhắc.')
    try {
      await api.post('/api/announcements', { title: annTitle.trim(), content: annContent.trim(), interval_min: annInterval, priority: 2, enabled: 1 })
      setAnnTitle('')
      setAnnContent('')
      await onRefresh()
      onNotify('success', 'Đã thêm câu nhắc định kỳ.')
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  const guardCnt = Number(stats.comments_guard || 0)
  const total = Math.max(1, stats.comments_total)
  const p1 = (stats.comments_t1_filtered / total) * 100
  const pg = (guardCnt / total) * 100
  const p2 = (stats.comments_t2_faq / total) * 100
  const p3 = (stats.comments_t3_llm / total) * 100

  return (
    <div className="space-y-4 h-full overflow-y-auto pr-1">
      {/* Sub-tabs */}
      <div className="inline-flex rounded-xl bg-studio-panel border border-studio-border p-1 text-xs gap-1">
        {(
          [
            ['faq', `Chi phí & FAQ (${faqs.length})`, Coins],
            ['kb', `Kho tri thức RAG (${kbDocs.length})`, Database],
            ['schedule', `Nhắc định kỳ (${announcements.length})`, BellRing],
          ] as const
        ).map(([k, label, Icon]) => (
          <button
            key={k}
            onClick={() => setSubTab(k)}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-semibold transition ${
              subTab === k ? 'bg-indigo-600 text-white' : 'text-slate-400 hover:text-white'
            }`}
          >
            <Icon className="w-3.5 h-3.5" /> {label}
          </button>
        ))}
      </div>

      {/* SUBTAB 1: COST & FAQ */}
      {subTab === 'faq' && (
        <div className="space-y-4">
          {!budgetOk && (
            <div className="rounded-xl bg-amber-950/60 border border-amber-500/40 px-4 py-2.5 text-xs text-amber-200 font-medium">
              ⚠ {budgetNote} — Hệ thống đã tự chuyển sang chế độ chỉ trả lời FAQ (0đ) để chống phát sinh chi phí ngoài dự kiến.
            </div>
          )}

          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="rounded-2xl bg-studio-panel border border-studio-border p-4">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>Tỷ lệ xử lý 0 token</span>
                <ShieldCheck className="w-4 h-4 text-emerald-400" />
              </div>
              <p className="mt-1.5 text-2xl font-extrabold text-emerald-400">{stats.zero_token_pct}%</p>
              <p className="text-[11px] text-slate-500 mt-0.5">
                {stats.comments_t1_filtered} rác + {guardCnt} lá chắn + {stats.comments_t2_faq} FAQ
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
                <span className="text-emerald-400 font-semibold">{stats.money_saved_pct}%</span>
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
                <span>Ngoài lề / CSKH</span>
                <button
                  onClick={() => api.post('/api/stats/reset').then(() => onNotify('info', 'Đã reset bộ đếm token.'))}
                  className="text-slate-500 hover:text-white"
                  title="Reset thống kê"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                </button>
              </div>
              <p className="mt-1 text-lg font-extrabold text-white">
                {stats.comments_off_topic || 0} <span className="text-xs font-normal text-slate-400">ngoài lề</span> ·{' '}
                <span className="text-rose-400">{stats.comments_complaint || 0}</span>{' '}
                <span className="text-xs font-normal text-slate-400">CSKH</span>
              </p>
              <p className="text-[10px] text-slate-500">
                DeepSeek: {stats.deepseek_is_peak ? 'Peak (×2)' : 'Off-Peak (-50%)'}
              </p>
            </div>
          </div>

          <div className="rounded-2xl bg-studio-panel border border-studio-border p-4">
            <div className="flex items-center justify-between flex-wrap gap-2 mb-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300">Phân bổ Phễu lọc thực tế</h3>
              <div className="flex flex-wrap gap-3 text-[11px]">
                <span className="text-slate-400">● T1 Lọc rác: {stats.comments_t1_filtered}</span>
                <span className="text-amber-300">● Lá chắn (0đ): {guardCnt}</span>
                <span className="text-emerald-400">● T2 FAQ (0đ): {stats.comments_t2_faq}</span>
                <span className="text-violet-400">● T3 LLM: {stats.comments_t3_llm}</span>
              </div>
            </div>
            <div className="h-3.5 w-full rounded-full bg-studio-card overflow-hidden flex">
              <div className="bg-slate-500 transition-all" style={{ width: `${p1}%` }} />
              <div className="bg-amber-400 transition-all" style={{ width: `${pg}%` }} />
              <div className="bg-emerald-500 transition-all" style={{ width: `${p2}%` }} />
              <div className="bg-violet-500 transition-all" style={{ width: `${p3}%` }} />
            </div>
          </div>

          <div className="rounded-2xl bg-studio-panel border border-studio-border p-4 space-y-2.5">
            <h3 className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-slate-200">
              <FlaskConical className="w-4 h-4 text-indigo-400" /> Test phễu đầy đủ (không tốn token)
            </h3>
            <div className="flex flex-wrap gap-2">
              <input value={testNick} onChange={(e) => setTestNick(e.target.value)} className="w-52 rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-xs text-white" />
              <input value={testCmt} onChange={(e) => setTestCmt(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && runTest()} className="flex-1 min-w-[200px] rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-xs text-white" />
              <button onClick={runTest} className="rounded-xl bg-indigo-600 hover:bg-indigo-500 px-4 py-2 text-xs font-bold text-white">
                Kiểm tra
              </button>
            </div>
            {testRes && (
              <div className="rounded-xl bg-studio-card border border-studio-border p-3 text-xs space-y-1">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="font-bold text-indigo-300">{testRes.tier}</span>
                  <span className="text-slate-400">
                    Tên sạch: <b className="text-white">{testRes.clean_nickname}</b>
                  </span>
                  {testRes.flag_cskh && <span className="rounded bg-rose-500/20 text-rose-300 px-1.5 py-0.5 text-[10px] font-bold">CSKH</span>}
                  <span className={testRes.tokens_saved ? 'text-emerald-400 font-semibold' : 'text-violet-300'}>
                    • {testRes.tokens_saved ? '0 TOKEN' : 'Gọi LLM batch'}
                  </span>
                </div>
                <p className="text-slate-300">{testRes.reason}</p>
                {testRes.preview_spoken && <p className="text-emerald-200">Giọng nói: “{testRes.preview_spoken}”</p>}
              </div>
            )}
          </div>

          <div className="rounded-2xl bg-studio-panel border border-studio-border p-4 space-y-3">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-sm font-bold text-white">Kho FAQ Tầng 2 ({faqs.length} mẫu)</h3>
                <p className="text-[11px] text-slate-400">
                  Biến: <code className="text-indigo-300">{'{call_name}'}</code>,{' '}
                  <code className="text-indigo-300">{'{sale_price}'}</code>,{' '}
                  <code className="text-indigo-300">{'{cart_index}'}</code>,{' '}
                  <code className="text-indigo-300">{'{product_name}'}</code>
                </p>
              </div>
              <button onClick={() => setEditing({ ...EMPTY_FAQ })} className="inline-flex items-center gap-1 rounded-xl bg-emerald-600 hover:bg-emerald-500 px-3 py-1.5 text-xs font-bold text-white">
                <Plus className="w-3.5 h-3.5" /> Thêm FAQ
              </button>
            </div>

            {editing && (
              <div className="rounded-xl bg-studio-card border border-indigo-500/40 p-3.5 space-y-2.5 text-xs">
                <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
                  <input value={editing.title} onChange={(e) => setEditing({ ...editing, title: e.target.value })} placeholder="Tiêu đề" className="rounded-lg bg-studio-bg border border-studio-border px-3 py-2 text-white" />
                  <input value={editing.keywords} onChange={(e) => setEditing({ ...editing, keywords: e.target.value })} placeholder="Từ khóa cách nhau dấu phẩy" className="rounded-lg bg-studio-bg border border-studio-border px-3 py-2 text-white" />
                  <select value={editing.priority} onChange={(e) => setEditing({ ...editing, priority: Number(e.target.value) })} className="rounded-lg bg-studio-bg border border-studio-border px-3 py-2 text-white">
                    <option value={0}>Ưu tiên P0 (Chốt đơn/khẩn)</option>
                    <option value={1}>Ưu tiên P1 (Tư vấn thường)</option>
                  </select>
                </div>
                <textarea rows={2} value={editing.samples} onChange={(e) => setEditing({ ...editing, samples: e.target.value })} placeholder="Các câu hỏi mẫu (mỗi dòng 1 câu)..." className="w-full rounded-lg bg-studio-bg border border-studio-border px-3 py-2 text-white" />
                <textarea rows={2} value={editing.spoken_reply} onChange={(e) => setEditing({ ...editing, spoken_reply: e.target.value })} placeholder="Câu trả lời giọng nói..." className="w-full rounded-lg bg-studio-bg border border-studio-border px-3 py-2 text-white" />
                <input value={editing.text_reply} onChange={(e) => setEditing({ ...editing, text_reply: e.target.value })} placeholder="Câu trả lời text chat..." className="w-full rounded-lg bg-studio-bg border border-studio-border px-3 py-2 text-white" />
                <div className="flex justify-end gap-2">
                  <button onClick={() => setEditing(null)} className="rounded-lg bg-studio-elevated px-3 py-1.5 text-slate-300">Hủy</button>
                  <button onClick={handleSaveFaq} className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3.5 py-1.5 font-bold text-white">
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
                      <span className={`rounded px-1.5 py-0.5 text-[9px] font-bold ${f.priority === 0 ? 'bg-rose-500/20 text-rose-300' : 'bg-indigo-500/20 text-indigo-300'}`}>P{f.priority}</span>
                      <span className="font-bold text-white truncate">{f.title}</span>
                      <span className="text-[10px] text-emerald-400 font-mono">{f.hit_count} hit</span>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <button onClick={() => setEditing({ ...f })} className="text-[11px] text-indigo-400 hover:text-indigo-300">Sửa</button>
                      <button onClick={() => api.del(`/api/faqs/${f.id}`).then(onRefresh)} className="text-slate-500 hover:text-rose-400">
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
      )}

      {/* SUBTAB 2: KNOWLEDGE BASE RAG */}
      {subTab === 'kb' && (
        <div className="space-y-4">
          <div className="rounded-2xl bg-studio-panel border border-studio-border p-4 space-y-3 text-xs">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <div>
                <h3 className="text-sm font-bold text-white">Kho tri thức sản phẩm (RAG cục bộ — 0 GPU)</h3>
                <p className="text-[11px] text-slate-400">
                  Tải bảng size, catalog nhiều mã, thành phần chi tiết hoặc chính sách (.txt, .md, .csv). Khi khách hỏi câu sâu lọt xuống Tầng 3, hệ thống tự rút top-3 đoạn khớp nhất chèn cho LLM mà không làm vỡ Prompt Cache.
                </p>
              </div>
              <label className="cursor-pointer inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 px-3 py-1.5 font-bold text-white">
                <Upload className="w-3.5 h-3.5" /> Tải file .txt/.md/.csv
                <input type="file" accept=".txt,.md,.csv,text/*" className="hidden" onChange={(e) => uploadKb(e.target.files?.[0])} />
              </label>
            </div>
            <input value={kbTitle} onChange={(e) => setKbTitle(e.target.value)} placeholder="Tiêu đề tài liệu (vd: Bảng size áo thun & hướng dẫn giặt)" className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white" />
            <textarea rows={4} value={kbContent} onChange={(e) => setKbContent(e.target.value)} placeholder="Dán nội dung tài liệu vào đây..." className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white" />
            <div className="flex justify-end">
              <button onClick={addKb} className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 px-3.5 py-1.5 font-bold text-white">
                <Plus className="w-3.5 h-3.5" /> Lưu vào Kho tri thức
              </button>
            </div>
          </div>

          <div className="rounded-2xl bg-studio-panel border border-studio-border p-4 space-y-2.5 text-xs">
            <h4 className="inline-flex items-center gap-1.5 font-bold text-slate-200">
              <Search className="w-3.5 h-3.5 text-indigo-400" /> Test tra cứu tri thức
            </h4>
            <div className="flex gap-2">
              <input value={kbQuery} onChange={(e) => setKbQuery(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && runKbSearch()} placeholder="Hỏi thử để xem các đoạn tri thức sẽ được rút ra..." className="flex-1 rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white" />
              <button onClick={runKbSearch} className="rounded-xl bg-studio-elevated hover:bg-indigo-600 border border-studio-border px-4 py-2 font-bold">Tìm</button>
            </div>
            {kbHits.length > 0 && (
              <div className="space-y-1.5 pt-1">
                {kbHits.map((h, i) => (
                  <div key={i} className="rounded-xl bg-studio-card border border-studio-border p-2.5">
                    <div className="flex justify-between text-[10px] text-indigo-300 font-semibold mb-1">
                      <span>{h.title} (đoạn #{h.chunk_index + 1})</span>
                      <span>Score: {h.score}</span>
                    </div>
                    <p className="text-slate-200 whitespace-pre-wrap">{h.text}</p>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {kbDocs.length === 0 ? (
              <p className="text-xs text-slate-500 p-4">Chưa có tài liệu nào.</p>
            ) : (
              kbDocs.map((d) => (
                <div key={d.id} className="rounded-xl bg-studio-panel border border-studio-border p-3 text-xs space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-white truncate">{d.title}</span>
                    <div className="flex items-center gap-2 shrink-0">
                      <span className="text-[10px] font-mono text-emerald-400">{d.chunk_count} đoạn</span>
                      <button onClick={() => api.del(`/api/kb/${d.id}`).then(onRefresh)} className="text-slate-500 hover:text-rose-400">
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                  <p className="text-slate-400 line-clamp-3 whitespace-pre-wrap">{d.content}</p>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* SUBTAB 3: SCHEDULED ANNOUNCEMENTS */}
      {subTab === 'schedule' && (
        <div className="space-y-4">
          <div className="rounded-2xl bg-studio-panel border border-studio-border p-4 space-y-2.5 text-xs">
            <h3 className="text-sm font-bold text-white">Thêm câu nhắc định kỳ (tự chèn khi đang chạy MC)</h3>
            <div className="grid grid-cols-1 md:grid-cols-4 gap-2">
              <input value={annTitle} onChange={(e) => setAnnTitle(e.target.value)} placeholder="Tiêu đề (vd: Nhắc follow)" className="md:col-span-3 rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white" />
              <div className="flex items-center gap-1.5">
                <input type="number" min={1} max={180} value={annInterval} onChange={(e) => setAnnInterval(Number(e.target.value))} className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white" />
                <span className="text-slate-400 shrink-0">phút</span>
              </div>
            </div>
            <textarea rows={2} value={annContent} onChange={(e) => setAnnContent(e.target.value)} placeholder="Nội dung câu nhắc MC sẽ đọc..." className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white" />
            <div className="flex justify-end">
              <button onClick={addAnn} className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 px-3.5 py-1.5 font-bold text-white">
                <Plus className="w-3.5 h-3.5" /> Thêm câu nhắc
              </button>
            </div>
          </div>

          <div className="space-y-2">
            {announcements.map((a) => (
              <div key={a.id} className="rounded-xl bg-studio-panel border border-studio-border p-3 text-xs flex items-start justify-between gap-3">
                <div className="space-y-1 flex-1">
                  <div className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={Boolean(a.enabled)}
                      onChange={(e) =>
                        api
                          .put(`/api/announcements/${a.id}`, {
                            title: a.title,
                            content: a.content,
                            interval_min: a.interval_min,
                            priority: a.priority,
                            enabled: e.target.checked ? 1 : 0,
                          })
                          .then(onRefresh)
                      }
                      className="accent-emerald-500"
                    />
                    <span className="font-bold text-white">{a.title}</span>
                    <span className="rounded bg-indigo-500/15 text-indigo-300 px-1.5 py-0.5 text-[10px] font-mono">
                      Mỗi {a.interval_min} phút
                    </span>
                  </div>
                  <p className="text-slate-300 leading-snug">{a.content}</p>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    onClick={() => api.post(`/api/announcements/${a.id}/fire`).then(() => onNotify('info', `Đã chèn "${a.title}" vào hàng đợi.`))}
                    className="inline-flex items-center gap-1 rounded-lg bg-studio-elevated hover:bg-indigo-600 border border-studio-border px-2.5 py-1 text-[11px] font-semibold"
                  >
                    <Play className="w-3 h-3" /> Phát ngay
                  </button>
                  <button onClick={() => api.del(`/api/announcements/${a.id}`).then(onRefresh)} className="text-slate-500 hover:text-rose-400 p-1">
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

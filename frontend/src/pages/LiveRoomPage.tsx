import { useEffect, useState } from 'react'
import {
  CheckCircle2,
  Clock,
  Copy,
  Eye,
  Flame,
  Loader2,
  MessageSquarePlus,
  Pause,
  Pin,
  Play,
  RefreshCw,
  RotateCcw,
  Send,
  SkipForward,
  Sparkles,
  Trash2,
  UserPlus,
  Zap,
} from 'lucide-react'
import { api, formatClock, formatVnd } from '../lib/api'
import type { CommentEntry, EngineState, Product, QueueItem } from '../lib/types'
import { StageView } from '../components/StageView'

interface Props {
  engineState: EngineState
  products: Product[]
  comments: CommentEntry[]
  lastChunk: QueueItem | null
  stopAudioSeq: number
  onNotify: (kind: 'success' | 'error' | 'warn' | 'info', text: string) => void
  onRefreshProducts: () => void
}

const PRIO_BADGE: Record<number, { label: string; cls: string }> = {
  0: { label: 'P0 CHỐT ĐƠN', cls: 'bg-rose-500/20 text-rose-300 border-rose-500/40' },
  1: { label: 'P1 TƯ VẤN', cls: 'bg-indigo-500/20 text-indigo-300 border-indigo-500/40' },
  2: { label: 'P2 CHÀO', cls: 'bg-sky-500/20 text-sky-300 border-sky-500/40' },
  3: { label: 'P3 KỊCH BẢN', cls: 'bg-slate-700/60 text-slate-300 border-slate-600/50' },
}

const SOURCE_LABEL: Record<string, string> = {
  script: 'Kịch bản',
  faq: 'FAQ • 0đ',
  llm: 'LLM',
  manual: 'Thủ công',
  join: 'Vào phòng',
  gift: 'Tặng quà',
  fallback: 'Fallback',
}

const SIM_PRESETS = [
  { nick: 'Mia Store Store 💗', text: 'Giá sao e', tag: 'T2 FAQ' },
  { nick: 'Ngọc Lan', text: 'Ship hà nội bao lâu ạ', tag: 'T2 FAQ' },
  { nick: 'Hải Yến 92', text: 'Cho chị chốt 2 thùng nhé!', tag: 'P0' },
  { nick: 'user92837465', text: '....', tag: 'T1 Rác' },
  { nick: 'Minh Anh', text: 'Giấy này lau bếp dầu mỡ có bị rách không shop?', tag: 'T3 LLM' },
]

export function LiveRoomPage({
  engineState,
  products,
  comments,
  lastChunk,
  stopAudioSeq,
  onNotify,
  onRefreshProducts,
}: Props) {
  const [previewMuted, setPreviewMuted] = useState(true)
  const [showSafeZone, setShowSafeZone] = useState(true)
  const [speakText, setSpeakText] = useState('')
  const [speakInterrupt, setSpeakInterrupt] = useState(false)
  const [marqueeDraft, setMarqueeDraft] = useState(engineState.overlay.marquee_text || '')
  const [feedFilter, setFeedFilter] = useState<'all' | 'replied' | 'filtered' | 'join'>('all')
  const [simNick, setSimNick] = useState('Mia Store Store 💗')
  const [simText, setSimText] = useState('')
  const [replyingTo, setReplyingTo] = useState<CommentEntry | null>(null)
  const [replyDraft, setReplyDraft] = useState('')
  const [progress, setProgress] = useState(0)

  useEffect(() => {
    setMarqueeDraft(engineState.overlay.marquee_text || '')
  }, [engineState.overlay.marquee_text])

  // Smooth progress bar for currently speaking chunk
  useEffect(() => {
    const active = engineState.active_item
    if (!active || !active.started_at || !active.duration_sec) {
      setProgress(0)
      return
    }
    const tick = () => {
      const elapsed = Date.now() / 1000 - active.started_at
      setProgress(Math.max(0, Math.min(100, (elapsed / Math.max(0.5, active.duration_sec)) * 100)))
    }
    tick()
    const id = window.setInterval(tick, 120)
    return () => window.clearInterval(id)
  }, [engineState.active_item?.id, engineState.active_item?.started_at, engineState.active_item?.duration_sec])

  const handleSpeak = async () => {
    if (!speakText.trim()) return
    try {
      await api.post('/api/engine/speak', {
        text: speakText.trim(),
        priority: 0,
        interrupt: speakInterrupt,
        label: 'Host chèn tay',
      })
      setSpeakText('')
      onNotify('success', speakInterrupt ? 'Đã ngắt câu cũ và phát câu mới.' : 'Đã chèn vào vị trí ưu tiên P0.')
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  const handlePin = async (pid: number) => {
    try {
      await api.post(`/api/products/${pid}/pin`)
      onRefreshProducts()
      onNotify('success', 'Đã chuyển sản phẩm ghim và nạp lại hàng đợi kịch bản.')
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  const handleOverlayToggle = async (key: string, val: boolean) => {
    try {
      await api.patch('/api/overlay', { values: { [key]: val } })
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  const handleMarqueeSave = async () => {
    try {
      await api.patch('/api/overlay', { values: { marquee_text: marqueeDraft } })
      onNotify('success', 'Đã cập nhật chữ chạy OBS Stage.')
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  const handleCountdown = async (action: 'start' | 'pause' | 'reset', seconds?: number) => {
    try {
      await api.post('/api/overlay/countdown', { action, seconds })
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  const handleSimulate = async (nick: string, text: string, eventType: 'comment' | 'join' | 'gift' = 'comment') => {
    if (eventType === 'comment' && !text.trim()) return
    try {
      await api.post('/api/comments/simulate', {
        nickname: nick || 'Khách',
        comment: text,
        event_type: eventType,
        gift_name: eventType === 'gift' ? 'Hoa hồng' : '',
        gift_count: 1,
      })
      if (eventType === 'comment') setSimText('')
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  const handleManualReply = async () => {
    if (!replyingTo || !replyDraft.trim()) return
    try {
      await api.post('/api/comments/manual-reply', {
        nickname: replyingTo.nickname,
        comment: replyingTo.comment,
        reply_text: replyDraft.trim(),
        interrupt: false,
      })
      setReplyingTo(null)
      setReplyDraft('')
      onNotify('success', 'Đã đẩy câu trả lời vào hàng đợi ưu tiên P0.')
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  const filteredComments = comments.filter((c) => {
    if (feedFilter === 'all') return true
    if (feedFilter === 'replied') return c.tier === 'T2' || c.tier === 'T3' || c.tier === 'GIFT'
    if (feedFilter === 'filtered') return c.tier === 'T1'
    return c.event_type === 'join'
  })

  const active = engineState.active_item
  const stats = engineState.stats
  const readyCount = engineState.queue.filter((q) => q.tts_status === 'ready').length

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 h-full min-h-0">
      {/* LEFT: 9:16 Stage Preview + Quick Controls */}
      <div className="xl:col-span-3 flex flex-col gap-3 min-h-0 overflow-y-auto pr-0.5">
        <div className="max-w-[290px] xl:max-w-full mx-auto w-full">
          <StageView
            engineState={engineState}
            lastChunk={lastChunk}
            stopAudioSeq={stopAudioSeq}
            muted={previewMuted}
            onToggleMute={() => setPreviewMuted((m) => !m)}
            showSafeZone={showSafeZone}
          />
          <div className="mt-2 flex items-center justify-between text-[11px] text-slate-400 px-1">
            <span>
              Mode:{' '}
              <span className="font-semibold text-slate-200">
                {engineState.avatar_mode === 'livetalking' ? 'LiveTalking RTC' : 'Browser Demo'}
              </span>
            </span>
            <button
              onClick={() => setShowSafeZone((s) => !s)}
              className={`inline-flex items-center gap-1 hover:text-white transition ${showSafeZone ? 'text-amber-300' : ''}`}
            >
              <Eye className="w-3 h-3" /> Safe-zone
            </button>
          </div>
        </div>

        {/* Pin Product */}
        <div className="rounded-2xl bg-studio-panel border border-studio-border p-3">
          <label className="flex items-center gap-1.5 text-xs font-semibold text-slate-300 mb-2">
            <Pin className="w-3.5 h-3.5 text-rose-400" /> Sản phẩm đang ghim
          </label>
          <select
            value={engineState.pinned_product?.id || ''}
            onChange={(e) => handlePin(Number(e.target.value))}
            className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-xs text-slate-100 focus:outline-none focus:border-indigo-500"
          >
            {products.map((p) => (
              <option key={p.id} value={p.id}>
                #{p.cart_index} — {p.short_name || p.name} ({p.sale_price || 'xem giỏ'})
              </option>
            ))}
          </select>
        </div>

        {/* Quick Overlay Controls */}
        <div className="rounded-2xl bg-studio-panel border border-studio-border p-3 space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-300">Overlay OBS nhanh</span>
            <span className="text-[10px] text-emerald-400 font-medium">Realtime Sync</span>
          </div>
          <div className="grid grid-cols-2 gap-1.5 text-[11px]">
            {[
              ['show_marquee', 'Chữ chạy'],
              ['show_countdown', 'Đếm ngược'],
              ['show_product_card', 'Thẻ giá'],
              ['show_captions', 'Phụ đề'],
              ['show_reply_toast', 'Thẻ rep CMT'],
              ['show_ai_badge', 'Nhãn AI Host'],
            ].map(([k, label]) => {
              const on = Boolean((engineState.overlay as any)[k])
              return (
                <button
                  key={k}
                  onClick={() => handleOverlayToggle(k, !on)}
                  className={`rounded-lg border px-2 py-1.5 text-left font-medium transition ${
                    on
                      ? 'bg-indigo-500/15 border-indigo-500/40 text-indigo-200'
                      : 'bg-studio-card border-studio-border text-slate-400 hover:text-slate-200'
                  }`}
                >
                  <span className={`inline-block w-1.5 h-1.5 rounded-full mr-1.5 ${on ? 'bg-emerald-400' : 'bg-slate-600'}`} />
                  {label}
                </button>
              )
            })}
          </div>
          <div className="flex gap-1.5">
            <input
              value={marqueeDraft}
              onChange={(e) => setMarqueeDraft(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleMarqueeSave()}
              placeholder="Nội dung chữ chạy..."
              className="flex-1 min-w-0 rounded-lg bg-studio-card border border-studio-border px-2.5 py-1.5 text-[11px] text-slate-100 focus:outline-none focus:border-indigo-500"
            />
            <button
              onClick={handleMarqueeSave}
              className="rounded-lg bg-studio-elevated hover:bg-indigo-600 border border-studio-border px-2.5 py-1.5 text-[11px] font-semibold transition"
            >
              Lưu
            </button>
          </div>
          <div className="flex items-center gap-1.5 pt-0.5">
            <span className="text-[11px] text-slate-400 flex-1">Flash Sale:</span>
            {engineState.overlay.countdown_running ? (
              <button
                onClick={() => handleCountdown('pause')}
                className="inline-flex items-center gap-1 rounded-lg bg-amber-500/20 border border-amber-500/40 px-2 py-1 text-[11px] font-semibold text-amber-200"
              >
                <Pause className="w-3 h-3" /> Dừng
              </button>
            ) : (
              <button
                onClick={() => handleCountdown('start')}
                className="inline-flex items-center gap-1 rounded-lg bg-rose-500/20 border border-rose-500/40 px-2 py-1 text-[11px] font-semibold text-rose-200"
              >
                <Play className="w-3 h-3" /> Chạy 15p
              </button>
            )}
            <button
              onClick={() => handleCountdown('reset', 900)}
              title="Reset 15 phút"
              className="rounded-lg bg-studio-card border border-studio-border p-1 text-slate-300 hover:text-white"
            >
              <RotateCcw className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* CENTER: Active Speech + Prefetch Priority Queue + Speak Now */}
      <div className="xl:col-span-5 flex flex-col gap-3 min-h-0">
        {/* Mini KPI Strip */}
        <div className="grid grid-cols-4 gap-2">
          {[
            { label: 'Chặn/Cache 0đ', value: `${stats.zero_token_pct}%`, sub: `${stats.comments_t1_filtered + stats.comments_t2_faq}/${stats.comments_total} cmt`, cls: 'text-emerald-400' },
            { label: 'Chi phí phiên', value: formatVnd(stats.cost_vnd), sub: `Tiết kiệm ${stats.money_saved_pct}%`, cls: 'text-indigo-300' },
            { label: 'Độ trễ rep CMT', value: stats.avg_reply_latency_sec ? `${stats.avg_reply_latency_sec}s` : '—', sub: `TTS ${stats.avg_tts_ms ? Math.round(stats.avg_tts_ms) + 'ms' : '—'}`, cls: 'text-amber-300' },
            { label: 'Đệm sẵn (RAM)', value: `${readyCount}/${Math.min(engineState.queue.length, 3)}`, sub: `Vòng KB #${stats.script_cycles + 1}`, cls: 'text-sky-300' },
          ].map((k) => (
            <div key={k.label} className="rounded-xl bg-studio-panel border border-studio-border px-3 py-2">
              <p className="text-[10px] text-slate-400 font-medium truncate">{k.label}</p>
              <p className={`text-sm sm:text-base font-bold mt-0.5 leading-tight ${k.cls}`}>{k.value}</p>
              <p className="text-[10px] text-slate-500 truncate">{k.sub}</p>
            </div>
          ))}
        </div>

        {/* Now Speaking Card (N) */}
        <div className="rounded-2xl bg-gradient-to-br from-indigo-950/60 via-studio-panel to-studio-panel border border-indigo-500/30 p-4">
          <div className="flex items-center justify-between gap-2 mb-2">
            <div className="flex items-center gap-2">
              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider ${
                  active ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40' : 'bg-slate-800 text-slate-400'
                }`}
              >
                <span className={`w-1.5 h-1.5 rounded-full ${active ? 'bg-emerald-400 animate-pulse' : 'bg-slate-500'}`} />
                {active ? 'Đang phát (N)' : engineState.state === 'paused' ? 'Đang tạm dừng' : 'Sẵn sàng'}
              </span>
              {active && (
                <span className="text-[11px] font-medium text-indigo-300">
                  {SOURCE_LABEL[active.source] || active.source}
                  {active.label ? ` • ${active.label}` : ''}
                </span>
              )}
            </div>
            <div className="flex items-center gap-1.5">
              {active && (
                <span className="text-[11px] font-mono text-slate-400">{active.duration_sec.toFixed(1)}s</span>
              )}
              <button
                onClick={() => api.post('/api/engine/skip').catch(() => {})}
                disabled={!active}
                title="Bỏ qua / Ngắt câu hiện tại"
                className="inline-flex items-center gap-1 rounded-lg bg-studio-elevated hover:bg-rose-600/80 disabled:opacity-35 border border-studio-border px-2.5 py-1 text-xs font-semibold transition"
              >
                <SkipForward className="w-3.5 h-3.5" /> Ngắt câu
              </button>
            </div>
          </div>

          {active ? (
            <>
              <p className="text-sm sm:text-[15px] font-medium text-white leading-relaxed">{active.display_text}</p>
              {active.tts_text !== active.display_text && (
                <p className="mt-1.5 text-[11px] text-slate-400 line-clamp-2">
                  <span className="text-slate-500">TTS đọc:</span> {active.tts_text}
                </p>
              )}
              <div className="mt-3 h-1.5 w-full rounded-full bg-slate-800 overflow-hidden">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-emerald-400 transition-[width] duration-150"
                  style={{ width: `${progress}%` }}
                />
              </div>
            </>
          ) : (
            <p className="text-xs text-slate-400 py-3">
              Bấm nút <span className="text-emerald-300 font-semibold">Bắt đầu Live</span> ở góc trên để AI tự động đệm
              trước 3 câu kịch bản và phát liên tục không khựng.
            </p>
          )}
        </div>

        {/* Priority Queue + Prefetch Buffer */}
        <div className="flex-1 min-h-0 flex flex-col rounded-2xl bg-studio-panel border border-studio-border overflow-hidden">
          <div className="flex items-center justify-between px-4 py-2.5 border-b border-studio-border">
            <div className="flex items-center gap-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">
                Hàng đợi ưu tiên & Đệm trước
              </h3>
              <span className="rounded-full bg-studio-elevated px-2 py-0.5 text-[10px] font-mono text-slate-300">
                {engineState.queue_total}
              </span>
              {engineState.paraphrase_inflight && (
                <span className="inline-flex items-center gap-1 text-[10px] text-amber-300">
                  <Sparkles className="w-3 h-3 animate-spin" /> Đang làm mới kịch bản...
                </span>
              )}
            </div>
            <button
              onClick={() =>
                api
                  .post('/api/engine/reload-scripts')
                  .then(() => onNotify('info', 'Đã nạp lại vòng kịch bản mới.'))
                  .catch((e) => onNotify('error', e.message))
              }
              className="inline-flex items-center gap-1 text-[11px] text-slate-400 hover:text-white transition"
            >
              <RefreshCw className="w-3 h-3" /> Nạp lại KB
            </button>
          </div>
          <div className="flex-1 overflow-y-auto divide-y divide-studio-border/60">
            {engineState.queue.length === 0 ? (
              <div className="p-8 text-center text-xs text-slate-500">Hàng đợi đang trống.</div>
            ) : (
              engineState.queue.map((item, idx) => {
                const badge = PRIO_BADGE[item.priority] || PRIO_BADGE[3]
                const isBuffer = idx < 3
                return (
                  <div
                    key={item.id}
                    className={`group flex items-start gap-2.5 px-3.5 py-2.5 hover:bg-studio-card/70 transition ${
                      idx === 0 ? 'bg-indigo-500/[0.04]' : ''
                    }`}
                  >
                    <span className="mt-0.5 w-6 text-center text-[10px] font-mono font-bold text-slate-500">
                      N+{idx + 1}
                    </span>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-1.5 flex-wrap mb-1">
                        <span className={`rounded border px-1.5 py-0.5 text-[9px] font-bold ${badge.cls}`}>
                          {badge.label}
                        </span>
                        <span className="text-[10px] text-slate-400">{SOURCE_LABEL[item.source] || item.source}</span>
                        {item.tts_status === 'ready' ? (
                          <span className="inline-flex items-center gap-0.5 text-[10px] text-emerald-400 font-medium">
                            <CheckCircle2 className="w-3 h-3" />
                            {item.tts_cached ? 'Cache Ready' : 'Audio Ready'} ({item.duration_sec.toFixed(1)}s)
                          </span>
                        ) : item.tts_status === 'generating' ? (
                          <span className="inline-flex items-center gap-1 text-[10px] text-amber-300">
                            <Loader2 className="w-3 h-3 animate-spin" /> Đang tạo giọng...
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-0.5 text-[10px] text-slate-500">
                            <Clock className="w-3 h-3" /> {isBuffer ? 'Sắp đệm' : 'Chờ'} (~{item.duration_sec.toFixed(1)}s)
                          </span>
                        )}
                      </div>
                      <p className="text-xs text-slate-200 leading-snug">{item.display_text}</p>
                    </div>
                    <button
                      onClick={() => api.del(`/api/engine/queue/${item.id}`).catch(() => {})}
                      className="opacity-0 group-hover:opacity-100 p-1 text-slate-500 hover:text-rose-400 transition"
                      title="Xóa khỏi hàng đợi"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                )
              })
            )}
          </div>
        </div>

        {/* Instant Speak Bar */}
        <div className="rounded-2xl bg-studio-panel border border-studio-border p-3">
          <div className="flex gap-2">
            <input
              value={speakText}
              onChange={(e) => setSpeakText(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleSpeak()}
              placeholder="Gõ câu muốn AI nói ngay (tự chuẩn hóa phát âm & lọc từ cấm)..."
              className="flex-1 rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-xs text-white placeholder:text-slate-500 focus:outline-none focus:border-indigo-500"
            />
            <button
              onClick={() => setSpeakInterrupt((v) => !v)}
              className={`inline-flex items-center gap-1 rounded-xl border px-2.5 py-2 text-[11px] font-semibold transition ${
                speakInterrupt
                  ? 'bg-rose-500/20 border-rose-500/50 text-rose-200'
                  : 'bg-studio-card border-studio-border text-slate-400 hover:text-slate-200'
              }`}
              title="Bật để cắt ngang câu đang đọc; tắt để chờ hết câu hiện tại (mượt hơn)"
            >
              <Zap className="w-3.5 h-3.5" /> {speakInterrupt ? 'Ngắt ngay' : 'Chèn N+1'}
            </button>
            <button
              onClick={handleSpeak}
              className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 px-3.5 py-2 text-xs font-bold text-white transition"
            >
              <Send className="w-3.5 h-3.5" /> Nói
            </button>
          </div>
        </div>
      </div>

      {/* RIGHT: Live Comment Feed + Simulator */}
      <div className="xl:col-span-4 flex flex-col gap-3 min-h-0">
        <div className="flex-1 min-h-0 flex flex-col rounded-2xl bg-studio-panel border border-studio-border overflow-hidden">
          <div className="flex items-center justify-between px-3.5 py-2.5 border-b border-studio-border gap-2">
            <div className="flex items-center gap-1.5">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">Luồng Comment</h3>
              {engineState.batch_pending > 0 && (
                <span className="rounded-full bg-amber-500/20 border border-amber-500/40 px-2 py-0.5 text-[10px] text-amber-300 font-semibold animate-pulse">
                  Batch: {engineState.batch_pending}
                </span>
              )}
            </div>
            <div className="flex rounded-lg bg-studio-card p-0.5 text-[10px] border border-studio-border">
              {(
                [
                  ['all', 'Tất cả'],
                  ['replied', 'Đã rep'],
                  ['filtered', 'Lọc rác'],
                  ['join', 'Vào'],
                ] as const
              ).map(([k, lb]) => (
                <button
                  key={k}
                  onClick={() => setFeedFilter(k)}
                  className={`px-2 py-1 rounded-md font-medium transition ${
                    feedFilter === k ? 'bg-indigo-600 text-white' : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {lb}
                </button>
              ))}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-2.5 space-y-2">
            {filteredComments.length === 0 ? (
              <div className="p-8 text-center text-xs text-slate-500">
                Chưa có bình luận. Dùng khung giả lập bên dưới để test phễu 4 tầng ngay!
              </div>
            ) : (
              filteredComments.map((c) => {
                const tierCls = {
                  T1: 'bg-slate-800 text-slate-400 border-slate-700',
                  T2: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
                  T3: 'bg-violet-500/15 text-violet-300 border-violet-500/35',
                  JOIN: 'bg-sky-500/15 text-sky-300 border-sky-500/35',
                  GIFT: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
                }[c.tier]
                const tierText = {
                  T1: 'T1 Lọc rác',
                  T2: 'T2 FAQ • 0đ',
                  T3: 'T3 LLM',
                  JOIN: 'Vào phòng',
                  GIFT: 'Quà tặng',
                }[c.tier]
                return (
                  <div
                    key={c.id}
                    className={`rounded-xl border p-2.5 text-xs transition ${
                      c.tier === 'T1'
                        ? 'bg-studio-bg/50 border-studio-border/50 opacity-65'
                        : 'bg-studio-card border-studio-border'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-1.5">
                      <div className="flex items-center gap-1.5 min-w-0">
                        <span className="font-bold text-slate-100 truncate">@{c.nickname}</span>
                        {c.raw_nickname !== c.nickname && c.event_type === 'comment' && (
                          <span className="text-[9px] text-slate-500 truncate" title={`Tên gốc: ${c.raw_nickname}`}>
                            (đã lọc tên)
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-1 shrink-0">
                        <span className={`rounded border px-1.5 py-0.5 text-[9px] font-bold ${tierCls}`}>
                          {tierText}
                        </span>
                        <span className="text-[9px] font-mono text-slate-500">{formatClock(c.ts)}</span>
                      </div>
                    </div>
                    <p className="mt-1 text-slate-200 leading-snug">{c.comment}</p>
                    {c.reason && <p className="mt-0.5 text-[10px] text-slate-500">{c.reason}</p>}
                    {c.text_reply && (
                      <div className="mt-1.5 flex items-start gap-1.5 rounded-lg bg-studio-bg/80 border border-studio-border/70 px-2 py-1.5 text-[11px] text-emerald-200">
                        <span className="flex-1 leading-snug">↳ {c.text_reply}</span>
                        <button
                          onClick={() => {
                            navigator.clipboard?.writeText(c.text_reply)
                            onNotify('info', 'Đã copy câu trả lời chat.')
                          }}
                          className="text-slate-500 hover:text-white shrink-0"
                          title="Copy"
                        >
                          <Copy className="w-3 h-3" />
                        </button>
                      </div>
                    )}
                    {c.event_type === 'comment' && (
                      <div className="mt-1 flex justify-end">
                        <button
                          onClick={() => {
                            setReplyingTo(c)
                            setReplyDraft(`Dạ bạn ${c.nickname} ơi, `)
                          }}
                          className="text-[10px] text-indigo-400 hover:text-indigo-300 font-medium"
                        >
                          Trả lời tay →
                        </button>
                      </div>
                    )}
                  </div>
                )
              })
            )}
          </div>

          {replyingTo && (
            <div className="border-t border-indigo-500/40 bg-indigo-950/50 p-2.5 space-y-1.5">
              <div className="flex items-center justify-between text-[10px] text-indigo-200">
                <span>Trả lời @{replyingTo.nickname}: “{replyingTo.comment}”</span>
                <button onClick={() => setReplyingTo(null)} className="text-slate-400 hover:text-white">
                  Hủy
                </button>
              </div>
              <div className="flex gap-1.5">
                <input
                  value={replyDraft}
                  onChange={(e) => setReplyDraft(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && handleManualReply()}
                  autoFocus
                  className="flex-1 rounded-lg bg-studio-bg border border-indigo-500/40 px-2.5 py-1.5 text-xs text-white focus:outline-none"
                />
                <button
                  onClick={handleManualReply}
                  className="rounded-lg bg-indigo-600 hover:bg-indigo-500 px-3 py-1.5 text-xs font-bold text-white"
                >
                  Đọc
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Simulator Box */}
        <div className="rounded-2xl bg-studio-panel border border-studio-border p-3 space-y-2">
          <div className="flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-300">
              <MessageSquarePlus className="w-3.5 h-3.5 text-emerald-400" /> Giả lập Comment (Test nhanh)
            </span>
            <div className="flex gap-1">
              <button
                onClick={() => handleSimulate('Triều Thiên Ca', '', 'join')}
                className="inline-flex items-center gap-1 rounded-md bg-sky-500/15 hover:bg-sky-500/25 border border-sky-500/30 px-2 py-0.5 text-[10px] font-medium text-sky-300"
              >
                <UserPlus className="w-2.5 h-2.5" /> +Vào
              </button>
              <button
                onClick={() => handleSimulate('Thảo Vy', '', 'gift')}
                className="inline-flex items-center gap-1 rounded-md bg-amber-500/15 hover:bg-amber-500/25 border border-amber-500/30 px-2 py-0.5 text-[10px] font-medium text-amber-300"
              >
                <Flame className="w-2.5 h-2.5" /> +Quà
              </button>
            </div>
          </div>
          <div className="flex flex-wrap gap-1">
            {SIM_PRESETS.map((pr) => (
              <button
                key={pr.text}
                onClick={() => handleSimulate(pr.nick, pr.text, 'comment')}
                className="rounded-lg bg-studio-card hover:bg-studio-elevated border border-studio-border px-2 py-1 text-[10px] text-slate-300 transition"
                title={`@${pr.nick}`}
              >
                <span className="text-indigo-400 font-bold mr-1">{pr.tag}</span>
                {pr.text.length > 20 ? pr.text.slice(0, 20) + '…' : pr.text}
              </button>
            ))}
          </div>
          <div className="flex gap-1.5">
            <input
              value={simNick}
              onChange={(e) => setSimNick(e.target.value)}
              placeholder="Tên khách"
              className="w-28 rounded-lg bg-studio-card border border-studio-border px-2 py-1.5 text-[11px] text-slate-100 focus:outline-none focus:border-indigo-500"
            />
            <input
              value={simText}
              onChange={(e) => setSimText(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleSimulate(simNick, simText, 'comment')}
              placeholder="Nhập comment test..."
              className="flex-1 min-w-0 rounded-lg bg-studio-card border border-studio-border px-2.5 py-1.5 text-[11px] text-slate-100 focus:outline-none focus:border-indigo-500"
            />
            <button
              onClick={() => handleSimulate(simNick, simText, 'comment')}
              className="rounded-lg bg-emerald-600 hover:bg-emerald-500 px-3 py-1.5 text-[11px] font-bold text-white"
            >
              Gửi
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

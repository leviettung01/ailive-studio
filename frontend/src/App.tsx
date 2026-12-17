import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Plug,
  BookOpen,
  Coins,
  ExternalLink,
  Film,
  Loader2,
  Package,
  Pause,
  Play,
  Radio,
  Settings,
  Square,
  Tv,
  Wifi,
  WifiOff,
} from 'lucide-react'
import { api, formatUptime, getWsUrl } from './lib/api'
import type {
  Announcement,
  AppSettings,
  BannedWordRule,
  BlockedUser,
  CommentEntry,
  EngineState,
  FaqItem,
  KbDoc,
  LlmPreset,
  LogEntry,
  Persona,
  Product,
  PronunciationRule,
  QueueItem,
  SystemHealth,
} from './lib/types'
import { StageView } from './components/StageView'
import { ToastContainer, type ToastMessage } from './components/Toast'
import { LiveRoomPage } from './pages/LiveRoomPage'
import { ProductsPage } from './pages/ProductsPage'
import { FaqTokenPage } from './pages/FaqTokenPage'
import { SpeechGuardPage } from './pages/SpeechGuardPage'
import { MediaVoicePage } from './pages/MediaVoicePage'
import { ObsTiktokPage } from './pages/ObsTiktokPage'
import { SettingsPage } from './pages/SettingsPage'

import { McpPage } from './pages/McpPage'

type TabKey = 'mcp' | 'live' | 'products' | 'faq' | 'speech' | 'media' | 'obs' | 'settings'

const NAV_ITEMS: { key: TabKey; label: string; icon: any }[] = [
  { key: 'live', label: 'Phòng Live', icon: Radio },
  { key: 'products', label: 'Sản phẩm và kịch bản', icon: Package },
  { key: 'faq', label: 'Hỏi đáp và chi phí', icon: Coins },
  { key: 'speech', label: 'Quy tắc lời nói', icon: BookOpen },
  { key: 'media', label: 'Avatar & Giọng', icon: Film },
  { key: 'obs', label: 'OBS & TikTok', icon: Tv },
  { key: 'mcp', label: 'Kết nối MCP', icon: Plug },
  { key: 'settings', label: 'Cài đặt', icon: Settings },
]

export default function App() {
  const isStageRoute = window.location.pathname.startsWith('/stage')
  const [tab, setTab] = useState<TabKey>('live')
  const [wsConnected, setWsConnected] = useState(false)
  const [loading, setLoading] = useState(true)

  const [engineState, setEngineState] = useState<EngineState | null>(null)
  const [settings, setSettings] = useState<AppSettings | null>(null)
  const [llmPresets, setLlmPresets] = useState<Record<string, LlmPreset>>({})
  const [products, setProducts] = useState<Product[]>([])
  const [faqs, setFaqs] = useState<FaqItem[]>([])
  const [pronunciations, setPronunciations] = useState<PronunciationRule[]>([])
  const [bannedWords, setBannedWords] = useState<BannedWordRule[]>([])
  const [personas, setPersonas] = useState<Persona[]>([])
  const [announcements, setAnnouncements] = useState<Announcement[]>([])
  const [kbDocs, setKbDocs] = useState<KbDoc[]>([])
  const [blockedUsers, setBlockedUsers] = useState<BlockedUser[]>([])
  const [comments, setComments] = useState<CommentEntry[]>([])
  const [logs, setLogs] = useState<LogEntry[]>([])
  const [system, setSystem] = useState<SystemHealth | null>(null)
  const [lastChunk, setLastChunk] = useState<QueueItem | null>(null)
  const [stopAudioSeq, setStopAudioSeq] = useState(0)
  const [uptime, setUptime] = useState(0)
  const [toasts, setToasts] = useState<ToastMessage[]>([])
  const toastId = useRef(0)

  const notify = useCallback((kind: ToastMessage['kind'], text: string) => {
    const id = ++toastId.current
    setToasts((prev) => [...prev.slice(-3), { id, kind, text }])
    window.setTimeout(() => setToasts((prev) => prev.filter((t) => t.id !== id)), 4200)
  }, [])

  const loadBootstrap = useCallback(async () => {
    try {
      const data = await api.get<any>('/api/bootstrap')
      setEngineState(data.state)
      setSettings(data.settings)
      setLlmPresets(data.llm_presets || {})
      setProducts(data.products || [])
      setFaqs(data.faqs || [])
      setPronunciations(data.pronunciations || [])
      setBannedWords(data.banned_words || [])
      setPersonas(data.personas || [])
      setAnnouncements(data.announcements || [])
      setKbDocs(data.kb_docs || [])
      setBlockedUsers(data.blocked_users || [])
      setComments(data.comments || [])
      setLogs(data.logs || [])
      setSystem(data.system || null)
    } catch (e: any) {
      if (!isStageRoute) notify('error', `Không kết nối được backend: ${e.message}`)
    } finally {
      setLoading(false)
    }
  }, [isStageRoute, notify])

  useEffect(() => {
    if (isStageRoute) document.body.classList.add('stage-mode')
    loadBootstrap()
  }, [isStageRoute, loadBootstrap])

  // WebSocket with auto-reconnect
  useEffect(() => {
    let closed = false
    let ws: WebSocket | null = null
    let timer: number | null = null
    let pingTimer: number | null = null

    const connect = () => {
      if (closed) return
      ws = new WebSocket(getWsUrl())
      ws.onopen = () => {
        setWsConnected(true)
        pingTimer = window.setInterval(() => {
          if (ws?.readyState === WebSocket.OPEN) ws.send('ping')
        }, 15000)
      }
      ws.onclose = () => {
        setWsConnected(false)
        if (pingTimer) window.clearInterval(pingTimer)
        if (!closed) timer = window.setTimeout(connect, 2000)
      }
      ws.onerror = () => ws?.close()
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data)
          if (msg.type === 'state') {
            setEngineState(msg.data)
          } else if (msg.type === 'overlay') {
            setEngineState((prev) => (prev ? { ...prev, overlay: msg.data } : prev))
          } else if (msg.type === 'chunk_start') {
            setLastChunk(msg.data)
          } else if (msg.type === 'stop_audio') {
            setStopAudioSeq((s) => s + 1)
          } else if (msg.type === 'comment') {
            setComments((prev) => [msg.data, ...prev].slice(0, 150))
          } else if (msg.type === 'comment_update') {
            setComments((prev) => prev.map((c) => (c.id === msg.data.id ? msg.data : c)))
          } else if (msg.type === 'log') {
            setLogs((prev) => [...prev.slice(-240), msg.data])
          }
        } catch {
          /* ignore */
        }
      }
    }
    connect()
    return () => {
      closed = true
      if (timer) window.clearTimeout(timer)
      if (pingTimer) window.clearInterval(pingTimer)
      ws?.close()
    }
  }, [])

  // Live uptime tick
  useEffect(() => {
    if (!engineState || engineState.state === 'idle' || !engineState.started_at) {
      setUptime(0)
      return
    }
    const tick = () => setUptime(Math.max(0, Math.floor(Date.now() / 1000 - engineState.started_at)))
    tick()
    const id = window.setInterval(tick, 1000)
    return () => window.clearInterval(id)
  }, [engineState?.state, engineState?.started_at])

  // Periodic hardware telemetry
  useEffect(() => {
    if (isStageRoute) return
    const id = window.setInterval(() => {
      api.get<any>('/api/health').then((r) => setSystem(r.system)).catch(() => {})
    }, 6000)
    return () => window.clearInterval(id)
  }, [isStageRoute])

  const updateSettings = async (values: Record<string, any>) => {
    try {
      const updated = await api.patch<AppSettings>('/api/settings', { values })
      setSettings(updated)
    } catch (e: any) {
      notify('error', e.message)
    }
  }

  const refreshProducts = async () => setProducts(await api.get<Product[]>('/api/products'))
  const refreshKnowledge = async () => {
    const [f, k, a] = await Promise.all([
      api.get<FaqItem[]>('/api/faqs'),
      api.get<KbDoc[]>('/api/kb'),
      api.get<Announcement[]>('/api/announcements'),
    ])
    setFaqs(f)
    setKbDocs(k)
    setAnnouncements(a)
  }
  const refreshSpeech = async () => {
    const [p, b, per, blk, s] = await Promise.all([
      api.get<PronunciationRule[]>('/api/pronunciations'),
      api.get<BannedWordRule[]>('/api/banned-words'),
      api.get<Persona[]>('/api/personas'),
      api.get<BlockedUser[]>('/api/blocked-users'),
      api.get<AppSettings>('/api/settings'),
    ])
    setPronunciations(p)
    setBannedWords(b)
    setPersonas(per)
    setBlockedUsers(blk)
    setSettings(s)
  }

  // Standalone full-bleed OBS Browser Source route
  if (isStageRoute) {
    const params = new URLSearchParams(window.location.search)
    return (
      <StageView
        engineState={engineState}
        lastChunk={lastChunk}
        stopAudioSeq={stopAudioSeq}
        isStandalone
        muted={params.get('muted') === '1'}
      />
    )
  }

  if (loading || !engineState || !settings) {
    return (
      <div className="h-screen w-screen flex flex-col items-center justify-center bg-studio-bg text-slate-300 gap-3">
        <Loader2 className="w-8 h-8 text-indigo-400 animate-spin" />
        <p className="text-sm font-medium">Đang khởi động AILive Studio...</p>
      </div>
    )
  }

  const isRunning = engineState.state === 'running'
  const isPaused = engineState.state === 'paused'
  const conn = engineState.connections

  return (
    <div className="h-screen w-screen flex flex-col bg-studio-bg text-slate-100 overflow-hidden">
      {/* Top Bar */}
      <header className="h-14 shrink-0 flex items-center justify-between gap-3 px-4 bg-studio-panel border-b border-studio-border">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-rose-500 via-indigo-500 to-emerald-400 flex items-center justify-center shadow-lg shadow-indigo-500/20">
              <Radio className="w-4 h-4 text-white" />
            </div>
            <div>
              <h1 className="text-sm font-extrabold tracking-tight text-white leading-none">AILive Studio</h1>
              <p className="text-[10px] text-slate-400 mt-0.5 leading-none">Điều khiển phiên bán hàng</p>
            </div>
          </div>

        </div>

        <div className="flex items-center gap-2">
          <a
            href="/stage"
            target="_blank"
            rel="noreferrer"
            className="hidden sm:inline-flex items-center gap-1.5 rounded-xl bg-studio-card hover:bg-studio-elevated border border-studio-border px-3 py-1.5 text-xs font-semibold text-slate-200 transition"
            title="Mở màn hình 9:16 sạch để gắn vào OBS Studio"
          >
            <ExternalLink className="w-3.5 h-3.5 text-indigo-400" /> Mở Stage OBS
          </a>

          {/* Master Transport */}
          <div className="flex items-center gap-1.5 pl-2 border-l border-studio-border">
            {(isRunning || isPaused) && (
              <div className={`flex items-center gap-1.5 rounded-xl px-2.5 py-1.5 text-xs font-mono font-bold ${isRunning ? 'bg-rose-600/20 text-rose-300 border border-rose-500/40 animate-pulseGlow' : 'bg-amber-500/20 text-amber-200 border border-amber-500/40'}`}>
                <span className={`w-2 h-2 rounded-full ${isRunning ? 'bg-rose-500 animate-pulse' : 'bg-amber-400'}`} />
                {isRunning ? 'MC đang chạy' : 'Tạm dừng'} {formatUptime(uptime)}
              </div>
            )}
            {!isRunning ? (
              <button
                onClick={() => api.post('/api/engine/start').catch((e) => notify('error', e.message))}
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 px-3.5 py-1.5 text-xs font-extrabold text-white shadow-lg shadow-emerald-600/20 transition"
              >
                <Play className="w-3.5 h-3.5 fill-current" /> {isPaused ? 'Tiếp tục' : 'Chạy MC'}
              </button>
            ) : (
              <button
                onClick={() => api.post('/api/engine/pause').catch((e) => notify('error', e.message))}
                className="inline-flex items-center gap-1.5 rounded-xl bg-amber-500/20 hover:bg-amber-500/30 border border-amber-500/40 px-3 py-1.5 text-xs font-bold text-amber-200 transition"
              >
                <Pause className="w-3.5 h-3.5" /> Tạm dừng
              </button>
            )}
            {(isRunning || isPaused) && (
              <button
                onClick={() => api.post('/api/engine/stop').catch((e) => notify('error', e.message))}
                className="inline-flex items-center gap-1 rounded-xl bg-rose-600 hover:bg-rose-500 px-3 py-1.5 text-xs font-bold text-white transition"
              >
                <Square className="w-3 h-3 fill-current" /> Dừng
              </button>
            )}
          </div>
        </div>
      </header>

      {/* Main Body */}
      <div className="flex-1 flex min-h-0 overflow-hidden">
        {/* Sidebar */}
        <aside className="w-16 md:w-52 overflow-y-auto shrink-0 flex flex-col justify-between bg-studio-panel border-r border-studio-border p-2">
          <nav className="space-y-1">
            {NAV_ITEMS.map(({ key, label, icon: Icon }) => {
              const active = tab === key
              return (
                <button
                  key={key}
                  onClick={() => setTab(key)}
                  className={`w-full flex items-center justify-center md:justify-start gap-2.5 rounded-xl px-3 py-2.5 text-xs font-semibold transition ${
                    active
                      ? 'bg-indigo-600 text-white shadow-md shadow-indigo-600/20'
                      : 'text-slate-400 hover:text-white hover:bg-studio-card'
                  }`}
                >
                  <Icon className="w-4 h-4 shrink-0" />
                  <span className="hidden md:inline truncate">{label}</span>
                </button>
              )
            })}
          </nav>
          <details className="hidden md:block mt-auto mb-3 text-xs text-slate-300">
            <summary className="cursor-pointer px-3 py-2">Trạng thái hệ thống</summary>
          <div className="flex flex-wrap gap-2 p-2 text-[11px]">
            <StatusPill
              label={conn.livetalking.mode === 'livetalking' ? 'LiveTalking' : 'Demo Stage'}
              ok={conn.livetalking.mode === 'browser_demo' || engineState.stage_ready}
              warn={conn.livetalking.mode === 'browser_demo'}
            />
            <StatusPill label={`TTS: ${conn.tts_engine}`} ok={conn.tts_engine !== "mock" && !engineState.queue.some(q => q.tts_status === "failed")} warn={conn.tts_engine === "mock"} />
            <StatusPill label="OBS" ok={conn.obs.connected} />
            <StatusPill label="TikTok" ok={conn.tiktok.connected} />
            <StatusPill label={conn.llm_has_key ? conn.llm_provider : 'LLM offline'} ok={conn.llm_has_key} warn={!conn.llm_has_key} />
          </div>
          {system && (
            <div className="flex flex-wrap items-center gap-2 rounded-xl bg-studio-card border border-studio-border px-2.5 py-1 text-[10px] font-mono text-slate-300">
              <span>RAM {system.ram_used_gb}/{system.ram_total_gb}G</span>
              {system.gpu && (
                <span className="text-emerald-300">
                  VRAM {(system.gpu.vram_used_mb / 1024).toFixed(1)}G
                </span>
              )}
            </div>
          )}

          </details>

          <div className="rounded-xl bg-studio-card border border-studio-border p-2.5 text-[10px] text-slate-400 hidden md:block space-y-1">
            <div className="flex items-center gap-1.5 font-semibold">
              {wsConnected ? (
                <>
                  <Wifi className="w-3 h-3 text-emerald-400" />
                  <span className="text-emerald-300">Realtime đã nối</span>
                </>
              ) : (
                <>
                  <WifiOff className="w-3 h-3 text-rose-400" />
                  <span className="text-rose-300">Đang nối lại WS...</span>
                </>
              )}
            </div>
            <p className="text-slate-500">
              {engineState.avatar_mode === 'livetalking' ? (engineState.stage_ready ? 'Đã nối đầu ra' : 'Chờ đầu ra') : 'Chế độ thử nghiệm'}
            </p>
          </div>
        </aside>

        {/* Active Page */}
        <main className="flex-1 min-w-0 min-h-0 p-4 overflow-hidden">
          {tab === 'live' && (
            <LiveRoomPage
              engineState={engineState}
              settings={settings}
              products={products}
              personas={personas}
              comments={comments}
              lastChunk={lastChunk}
              stopAudioSeq={stopAudioSeq}
              onNotify={notify}
              onUpdateSettings={updateSettings}
              onRefreshProducts={refreshProducts}
              onRefreshGovernance={refreshSpeech}
            />
          )}
          {tab === 'products' && (
            <ProductsPage
              products={products}
              settings={settings}
              onRefreshProducts={refreshProducts}
              onNotify={notify}
              onUpdateSettings={updateSettings}
            />
          )}
          {tab === 'faq' && (
            <FaqTokenPage
              stats={engineState.stats}
              faqs={faqs}
              kbDocs={kbDocs}
              announcements={announcements}
              budgetOk={engineState.budget_ok}
              budgetNote={engineState.budget_note}
              onRefresh={refreshKnowledge}
              onNotify={notify}
            />
          )}
          {tab === 'speech' && (
            <SpeechGuardPage
              pronunciations={pronunciations}
              bannedWords={bannedWords}
              personas={personas}
              blockedUsers={blockedUsers}
              settings={settings}
              onRefresh={refreshSpeech}
              onUpdateSettings={updateSettings}
              onNotify={notify}
            />
          )}
          {tab === 'media' && (
            <MediaVoicePage settings={settings} onUpdateSettings={updateSettings} onNotify={notify} />
          )}
          {tab === 'obs' && (
            <ObsTiktokPage
              settings={settings}
              engineState={engineState}
              onUpdateSettings={updateSettings}
              onNotify={notify}
            />
          )}
          <div className={tab === 'mcp' ? 'h-full overflow-y-auto' : 'hidden'}><McpPage /></div>
          {tab === 'settings' && (
            <SettingsPage
              settings={settings}
              llmPresets={llmPresets}
              system={system}
              logs={logs}
              onUpdateSettings={updateSettings}
              onReloadAll={loadBootstrap}
              onNotify={notify}
            />
          )}
        </main>
      </div>

      <ToastContainer toasts={toasts} onDismiss={(id) => setToasts((p) => p.filter((t) => t.id !== id))} />
    </div>
  )
}

function StatusPill({ label, ok, warn }: { label: string; ok: boolean; warn?: boolean }) {
  const dot = ok ? (warn ? 'bg-amber-400' : 'bg-emerald-400') : 'bg-slate-600'
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-studio-card border border-studio-border px-2.5 py-1 text-[10px] font-medium text-slate-300">
      <span className={`w-1.5 h-1.5 rounded-full ${dot}`} />
      {label}
    </span>
  )
}

import { useEffect, useState } from 'react'
import {
  Activity,
  Cpu,
  Download,
  Loader2,
  Server,
  Sparkles,
  Trash2,
  Upload,
} from 'lucide-react'
import { api, formatClock } from '../lib/api'
import type { AppSettings, LlmPreset, LogEntry, SystemHealth } from '../lib/types'

interface Props {
  settings: AppSettings
  llmPresets: Record<string, LlmPreset>
  system: SystemHealth | null
  logs: LogEntry[]
  onUpdateSettings: (values: Record<string, any>) => Promise<void>
  onReloadAll: () => Promise<void>
  onNotify: (kind: 'success' | 'error' | 'warn' | 'info', text: string) => void
}

export function SettingsPage({ settings, llmPresets, system, logs, onUpdateSettings, onReloadAll, onNotify }: Props) {
  const [testingLlm, setTestingLlm] = useState(false)
  const [testingLt, setTestingLt] = useState(false)
  const [sessions, setSessions] = useState<{ filename: string; size_kb: number }[]>([])
  const [logFilter, setLogFilter] = useState('ALL')
  const [draft, setDraft] = useState<Record<string, any>>({
    llm_api_key: settings.llm_api_key || '',
    llm_base_url: settings.llm_base_url || '',
    llm_model: settings.llm_model || '',
    host_name: settings.host_name || '',
    shop_name: settings.shop_name || '',
    host_persona: settings.host_persona || '',
    livetalking_url: settings.livetalking_url || '',
    livetalking_api_key: settings.livetalking_api_key || '',
  })

  useEffect(() => {
    setDraft({
      llm_api_key: settings.llm_api_key || '',
      llm_base_url: settings.llm_base_url || '',
      llm_model: settings.llm_model || '',
      host_name: settings.host_name || '',
      shop_name: settings.shop_name || '',
      host_persona: settings.host_persona || '',
      livetalking_url: settings.livetalking_url || '',
      livetalking_api_key: settings.livetalking_api_key || '',
    })
  }, [
    settings.llm_api_key,
    settings.llm_base_url,
    settings.llm_model,
    settings.host_name,
    settings.shop_name,
    settings.host_persona,
    settings.livetalking_url,
    settings.livetalking_api_key,
  ])

  const commitField = (key: string) => {
    if (draft[key] !== (settings[key] || '')) {
      onUpdateSettings({ [key]: draft[key] })
    }
  }

  useEffect(() => {
    api.get<{ filename: string; size_kb: number }[]>('/api/logs/sessions').then(setSessions).catch(() => {})
  }, [])

  const applyPreset = async (key: string) => {
    const p = llmPresets[key]
    if (!p) return
    await onUpdateSettings({ llm_provider: key, llm_base_url: p.base_url, llm_model: p.model })
  }

  const testLlm = async () => {
    setTestingLlm(true)
    try {
      const res = await api.post<any>('/api/llm/test')
      onNotify('success', `LLM OK (${res.latency_ms} ms): “${res.reply}”`)
    } catch (e: any) {
      onNotify('error', e.message)
    } finally {
      setTestingLlm(false)
    }
  }

  const testLt = async () => {
    setTestingLt(true)
    try {
      const res = await api.get<any>('/api/livetalking/health')
      if (res.ok) onNotify('success', `LiveTalking ONLINE (session ${res.sessionid})`)
      else onNotify('warn', `Không kết nối được LiveTalking: ${res.error}`)
    } catch (e: any) {
      onNotify('error', e.message)
    } finally {
      setTestingLt(false)
    }
  }

  const handleExport = async () => {
    try {
      const snap = await api.get<any>('/api/export?include_secrets=false')
      const blob = new Blob([JSON.stringify(snap, null, 2)], { type: 'application/json' })
      const a = document.createElement('a')
      a.href = URL.createObjectURL(blob)
      a.download = `ailive-config-${new Date().toISOString().slice(0, 10)}.json`
      a.click()
      onNotify('success', 'Đã xuất cấu hình (đã ẩn API key & mật khẩu để an toàn).')
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  const handleImport = async (file?: File | null) => {
    if (!file) return
    try {
      const text = await file.text()
      await api.post('/api/import', { snapshot: JSON.parse(text) })
      await onReloadAll()
      onNotify('success', 'Đã nhập toàn bộ sản phẩm, kịch bản, FAQ và cấu hình!')
    } catch (e: any) {
      onNotify('error', `Nhập file lỗi: ${e.message}`)
    }
  }

  const activePreset = llmPresets[settings.llm_provider]
  const visibleLogs = logs.filter((l) => logFilter === 'ALL' || l.level === logFilter || l.category === logFilter).slice(-120).reverse()

  return (
    <div className="space-y-4 h-full overflow-y-auto pr-1">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* LLM Settings */}
        <div className="rounded-2xl bg-studio-panel border border-studio-border p-4 space-y-3 text-xs">
          <div className="flex items-center justify-between">
            <h2 className="inline-flex items-center gap-2 text-sm font-bold text-white">
              <Sparkles className="w-4 h-4 text-indigo-400" /> Cấu hình LLM API (Khuyên dùng API để giữ GPU)
            </h2>
            <button
              onClick={testLlm}
              disabled={testingLlm}
              className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 hover:bg-indigo-500 px-3 py-1 font-bold text-white disabled:opacity-50"
            >
              {testingLlm && <Loader2 className="w-3 h-3 animate-spin" />} Test LLM
            </button>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <div className="sm:col-span-2">
              <label className="text-[11px] text-slate-400 block mb-1">Preset nhà cung cấp</label>
              <select value={settings.llm_provider} onChange={(e) => applyPreset(e.target.value)} className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white">
                {Object.entries(llmPresets).map(([k, p]) => (
                  <option key={k} value={k}>{p.label}</option>
                ))}
              </select>
              {activePreset?.note && <p className="mt-1 text-[10px] text-emerald-300/90">{activePreset.note}</p>}
            </div>
            <div className="sm:col-span-2">
              <label className="text-[11px] text-slate-400 block mb-1">API Key (lưu local trong SQLite)</label>
              <input
                type="password"
                value={draft.llm_api_key}
                onChange={(e) => setDraft({ ...draft, llm_api_key: e.target.value })}
                onBlur={() => commitField('llm_api_key')}
                placeholder="sk-..."
                className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white font-mono"
              />
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Base URL</label>
              <input value={draft.llm_base_url} onChange={(e) => setDraft({ ...draft, llm_base_url: e.target.value })} onBlur={() => commitField('llm_base_url')} className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white font-mono" />
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Model name</label>
              <input value={draft.llm_model} onChange={(e) => setDraft({ ...draft, llm_model: e.target.value })} onBlur={() => commitField('llm_model')} className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white font-mono" />
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Tên Host / Tên Shop</label>
              <div className="flex gap-1.5">
                <input value={draft.host_name} onChange={(e) => setDraft({ ...draft, host_name: e.target.value })} onBlur={() => commitField('host_name')} className="w-1/2 rounded-xl bg-studio-card border border-studio-border px-2.5 py-2 text-white" />
                <input value={draft.shop_name} onChange={(e) => setDraft({ ...draft, shop_name: e.target.value })} onBlur={() => commitField('shop_name')} className="w-1/2 rounded-xl bg-studio-card border border-studio-border px-2.5 py-2 text-white" />
              </div>
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Gom batch (giây / tối đa cmt)</label>
              <div className="flex gap-1.5">
                <input type="number" step="0.5" min={0.5} max={10} value={settings.batch_window_sec ?? 2.5} onChange={(e) => onUpdateSettings({ batch_window_sec: Number(e.target.value) })} className="w-1/2 rounded-xl bg-studio-card border border-studio-border px-2.5 py-2 text-white" />
                <input type="number" min={1} max={10} value={settings.max_batch_size ?? 4} onChange={(e) => onUpdateSettings({ max_batch_size: Number(e.target.value) })} className="w-1/2 rounded-xl bg-studio-card border border-studio-border px-2.5 py-2 text-white" />
              </div>
            </div>
            <div className="sm:col-span-2">
              <label className="text-[11px] text-slate-400 block mb-1">Tính cách / Giọng điệu Host (Persona)</label>
              <textarea rows={2} value={draft.host_persona} onChange={(e) => setDraft({ ...draft, host_persona: e.target.value })} onBlur={() => commitField('host_persona')} className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white" />
            </div>
          </div>
        </div>

        {/* LiveTalking + Pipeline Tuning */}
        <div className="rounded-2xl bg-studio-panel border border-studio-border p-4 space-y-3 text-xs">
          <div className="flex items-center justify-between">
            <h2 className="inline-flex items-center gap-2 text-sm font-bold text-white">
              <Server className="w-4 h-4 text-emerald-400" /> Engine Avatar & Chống khựng (Prefetch)
            </h2>
            <button onClick={testLt} disabled={testingLt} className="inline-flex items-center gap-1 rounded-lg bg-studio-elevated hover:bg-slate-700 border border-studio-border px-3 py-1 font-bold text-slate-200">
              {testingLt && <Loader2 className="w-3 h-3 animate-spin" />} Ping LiveTalking
            </button>
          </div>
          <div className="grid grid-cols-2 gap-2.5">
            <div className="col-span-2">
              <label className="text-[11px] text-slate-400 block mb-1">Chế độ hình ảnh</label>
              <select value={settings.avatar_mode} onChange={(e) => onUpdateSettings({ avatar_mode: e.target.value })} className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white">
                <option value="browser_demo">Browser Demo (Chạy trên máy code không có GPU NVIDIA)</option>
                <option value="livetalking">LiveTalking Real-time (Chạy trên máy RTX 3060 / WSL2)</option>
              </select>
            </div>
            <div className="col-span-2">
              <label className="text-[11px] text-slate-400 block mb-1">LiveTalking URL (Local hoặc Cloud)</label>
              <input value={draft.livetalking_url} onChange={(e) => setDraft({ ...draft, livetalking_url: e.target.value })} onBlur={() => commitField('livetalking_url')} className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white font-mono" />
            </div>
            <div className="col-span-2">
              <label className="text-[11px] text-slate-400 block mb-1">LiveTalking API Token (tùy chọn — cho server Cloud)</label>
              <input type="password" value={draft.livetalking_api_key} onChange={(e) => setDraft({ ...draft, livetalking_api_key: e.target.value })} onBlur={() => commitField('livetalking_api_key')} placeholder="Để trống nếu chạy local" className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white font-mono" />
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Model lip-sync</label>
              <select value={settings.livetalking_model} onChange={(e) => onUpdateSettings({ livetalking_model: e.target.value })} className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white">
                <option value="ultralight">ultralight (Khuyên dùng RTX 3060)</option>
                <option value="wav2lip">wav2lip256 (60 FPS trên 3060)</option>
                <option value="musetalk">musetalk 1.5 (Khuyên RTX 3080 Ti+)</option>
              </select>
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Kiểu truyền audio</label>
              <select value={settings.livetalking_drive_mode} onChange={(e) => onUpdateSettings({ livetalking_drive_mode: e.target.value })} className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white">
                <option value="humanaudio">/humanaudio (Đẩy WAV từ VieNeu — chuẩn)</option>
                <option value="human_echo">/human (Dùng TTS nội bộ của LiveTalking)</option>
              </select>
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Số câu đệm trước (Prefetch)</label>
              <input type="number" min={1} max={6} value={settings.prefetch_depth ?? 3} onChange={(e) => onUpdateSettings({ prefetch_depth: Number(e.target.value) })} className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white" />
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Khoảng nghỉ giữa câu (ms)</label>
              <input type="number" min={50} max={1000} step={50} value={settings.sentence_gap_ms ?? 200} onChange={(e) => onUpdateSettings({ sentence_gap_ms: Number(e.target.value) })} className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white" />
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Ngưỡng khớp FAQ ({settings.faq_threshold})</label>
              <input type="range" min={0.4} max={0.9} step={0.02} value={settings.faq_threshold ?? 0.62} onChange={(e) => onUpdateSettings({ faq_threshold: Number(e.target.value) })} className="w-full accent-emerald-500 mt-1.5" />
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Chuẩn hóa âm lượng (LUFS)</label>
              <input type="number" min={-24} max={-8} value={settings.audio_normalize_lufs ?? -14} onChange={(e) => onUpdateSettings({ audio_normalize_lufs: Number(e.target.value) })} className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white" />
            </div>
          </div>
          <div className="flex gap-2 pt-1">
            <button onClick={handleExport} className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-xl bg-studio-elevated hover:bg-slate-700 border border-studio-border py-2 font-semibold">
              <Download className="w-3.5 h-3.5" /> Xuất cấu hình (.json)
            </button>
            <label className="flex-1 cursor-pointer inline-flex items-center justify-center gap-1.5 rounded-xl bg-studio-elevated hover:bg-slate-700 border border-studio-border py-2 font-semibold">
              <Upload className="w-3.5 h-3.5" /> Nhập cấu hình (.json)
              <input type="file" accept="application/json" className="hidden" onChange={(e) => handleImport(e.target.files?.[0])} />
            </label>
          </div>
        </div>
      </div>

      {/* System Telemetry + Session Logs */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="rounded-2xl bg-studio-panel border border-studio-border p-4 space-y-2.5 text-xs">
          <h3 className="inline-flex items-center gap-1.5 text-sm font-bold text-white">
            <Cpu className="w-4 h-4 text-sky-400" /> Phần cứng máy hiện tại
          </h3>
          {system ? (
            <div className="space-y-1.5 font-mono text-[11px] text-slate-300">
              <p>Host: <b className="text-white">{system.hostname}</b> ({system.os})</p>
              <p>Python: {system.python} • FFmpeg: <span className={system.ffmpeg ? 'text-emerald-400' : 'text-rose-400'}>{system.ffmpeg ? 'OK' : 'THIẾU'}</span></p>
              <p>CPU: <b>{system.cpu_pct}%</b> ({system.cpu_cores} luồng)</p>
              <p>RAM: <b>{system.ram_used_gb} / {system.ram_total_gb} GB</b> ({system.ram_pct}%)</p>
              <p>Ổ đĩa trống: <b>{system.disk_free_gb} GB</b> / {system.disk_total_gb} GB</p>
              {system.gpu ? (
                <div className="rounded-lg bg-emerald-500/10 border border-emerald-500/30 p-2 text-emerald-200 mt-1">
                  <p className="font-bold">{system.gpu.name}</p>
                  <p>VRAM: {Math.round(system.gpu.vram_used_mb)} / {Math.round(system.gpu.vram_total_mb)} MB • {system.gpu.util_pct}% • {system.gpu.temp_c}°C</p>
                </div>
              ) : (
                <div className="rounded-lg bg-amber-500/10 border border-amber-500/30 p-2 text-amber-200 font-sans text-[11px]">
                  Không phát hiện GPU NVIDIA (`nvidia-smi`). Máy này phù hợp code & chạy <b>Browser Demo</b>; cài LiveTalking trên máy RTX 3060.
                </div>
              )}
            </div>
          ) : (
            <p className="text-slate-500">Đang đọc...</p>
          )}
          <div className="pt-2 border-t border-studio-border">
            <p className="text-[11px] font-semibold text-slate-300 mb-1.5">Lưu trữ log phiên live (.jsonl)</p>
            {sessions.length === 0 ? (
              <p className="text-[10px] text-slate-500">Chưa có phiên live nào được ghi.</p>
            ) : (
              <div className="space-y-1 max-h-28 overflow-y-auto">
                {sessions.map((s) => (
                  <a
                    key={s.filename}
                    href={`/api/logs/sessions/${encodeURIComponent(s.filename)}`}
                    className="flex items-center justify-between rounded-lg bg-studio-card hover:bg-studio-elevated px-2.5 py-1 text-[10px] font-mono text-slate-300"
                  >
                    <span className="truncate">{s.filename}</span>
                    <span className="text-slate-500">{s.size_kb} KB</span>
                  </a>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Live Logs */}
        <div className="lg:col-span-2 rounded-2xl bg-studio-panel border border-studio-border p-4 flex flex-col">
          <div className="flex items-center justify-between gap-2 mb-2.5">
            <h3 className="inline-flex items-center gap-1.5 text-sm font-bold text-white">
              <Activity className="w-4 h-4 text-indigo-400" /> Nhật ký hoạt động (Realtime)
            </h3>
            <div className="flex items-center gap-1.5 text-[10px]">
              {['ALL', 'INFO', 'WARN', 'ERROR', 'TOKEN', 'PIPELINE'].map((f) => (
                <button
                  key={f}
                  onClick={() => setLogFilter(f)}
                  className={`rounded-md px-2 py-0.5 font-semibold ${logFilter === f ? 'bg-indigo-600 text-white' : 'bg-studio-card text-slate-400'}`}
                >
                  {f}
                </button>
              ))}
              <button onClick={() => api.del('/api/logs').then(onReloadAll)} className="ml-1 text-slate-500 hover:text-rose-400" title="Xóa log">
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
          <div className="flex-1 max-h-64 overflow-y-auto rounded-xl bg-studio-bg border border-studio-border p-2.5 font-mono text-[11px] space-y-1">
            {visibleLogs.map((l) => {
              const cls =
                l.level === 'ERROR'
                  ? 'text-rose-400'
                  : l.level === 'WARN'
                    ? 'text-amber-300'
                    : l.category === 'TOKEN'
                      ? 'text-emerald-300'
                      : 'text-slate-300'
              return (
                <div key={l.id} className={`leading-snug ${cls}`}>
                  <span className="text-slate-600 mr-2">{formatClock(l.ts)}</span>
                  <span className="text-indigo-400 mr-2">[{l.category}]</span>
                  <span>{l.message}</span>
                </div>
              )
            })}
          </div>
        </div>
      </div>
    </div>
  )
}

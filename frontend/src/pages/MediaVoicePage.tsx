import { useEffect, useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  Film,
  Loader2,
  Mic,
  Music,
  Play,
  Scissors,
  Sparkles,
  Trash2,
  Upload,
} from 'lucide-react'
import { api } from '../lib/api'
import type { AppSettings, MediaMusic, MediaVideo, MediaVoice } from '../lib/types'

interface Props {
  settings: AppSettings
  onUpdateSettings: (values: Record<string, any>) => Promise<void>
  onNotify: (kind: 'success' | 'error' | 'warn' | 'info', text: string) => void
}

export function MediaVoicePage({ settings, onUpdateSettings, onNotify }: Props) {
  const [videos, setVideos] = useState<MediaVideo[]>([])
  const [voices, setVoices] = useState<MediaVoice[]>([])
  const [music, setMusic] = useState<MediaMusic[]>([])
  const [busyFile, setBusyFile] = useState('')
  const [uploading, setUploading] = useState(false)
  const [testText, setTestText] = useState('Xin chào cả nhà, hôm nay TOPGIA giảm sốc chỉ 119k, có fs toàn quốc nha!')
  const [testingTts, setTestingTts] = useState(false)
  const [ttsResult, setTtsResult] = useState<any>(null)

  const load = async () => {
    try {
      const res = await api.get<{ videos: MediaVideo[]; voices: MediaVoice[]; music: MediaMusic[] }>('/api/media')
      setVideos(res.videos)
      setVoices(res.voices)
      setMusic(res.music)
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  useEffect(() => {
    load()
  }, [])

  const handleUpload = async (kind: 'video' | 'voice' | 'music', file?: File | null) => {
    if (!file) return
    setUploading(true)
    try {
      await api.upload(`/api/media/upload?kind=${kind}`, file)
      onNotify('success', `Đã tải lên ${file.name}`)
      await load()
    } catch (e: any) {
      onNotify('error', e.message)
    } finally {
      setUploading(false)
    }
  }

  const toggleActiveVideo = async (filename: string) => {
    const cur: string[] = Array.isArray(settings.active_media_files) ? [...settings.active_media_files] : []
    const idx = cur.indexOf(filename)
    if (idx >= 0) cur.splice(idx, 1)
    else cur.push(filename)
    await onUpdateSettings({ active_media_files: cur })
  }

  const handleConvert = async (filename: string) => {
    setBusyFile(filename)
    try {
      const info = await api.post<MediaVideo>('/api/media/convert', { filename, width: 720, height: 1280, fps: 25 })
      onNotify('success', `Đã chuẩn hóa ${info.filename} (~${info.est_ram_gb} GB RAM)`)
      await load()
    } catch (e: any) {
      onNotify('error', e.message)
    } finally {
      setBusyFile('')
    }
  }

  const handleExtractVoice = async (filename: string) => {
    setBusyFile(filename)
    try {
      const info = await api.post<MediaVoice>('/api/media/extract-voice', { filename, start_sec: 5, duration_sec: 6 })
      onNotify('success', `Đã tách mẫu giọng 6 giây: ${info.filename}`)
      await load()
    } catch (e: any) {
      onNotify('error', e.message)
    } finally {
      setBusyFile('')
    }
  }

  const handleTestTts = async () => {
    if (!testText.trim()) return
    setTestingTts(true)
    try {
      const res = await api.post('/api/tts/test', { text: testText })
      setTtsResult(res)
    } catch (e: any) {
      onNotify('error', e.message)
    } finally {
      setTestingTts(false)
    }
  }

  const activeList: string[] = Array.isArray(settings.active_media_files) ? settings.active_media_files : []

  return (
    <div className="space-y-4 h-full overflow-y-auto pr-1">
      {/* Videos Section */}
      <div className="rounded-2xl bg-studio-panel border border-studio-border p-4 space-y-3">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <div>
            <h2 className="inline-flex items-center gap-2 text-sm font-bold text-white">
              <Film className="w-4 h-4 text-indigo-400" /> Video gốc 3–5 phút (Avatar Driving & Demo Stage)
            </h2>
            <p className="text-[11px] text-slate-400">
              Cho máy RTX 3060 + 32 GB RAM: chuẩn tối ưu là <b className="text-emerald-300">720×1280 @ 25 FPS</b>, mỗi
              clip 2.5–3.5 phút (~12 GB RAM). Tick nhiều clip để tự xoay vòng không nhàm chán.
            </p>
          </div>
          <label className="cursor-pointer inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 px-3.5 py-2 text-xs font-bold text-white">
            {uploading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Upload className="w-3.5 h-3.5" />}
            Tải video (.mp4/.mov)
            <input type="file" accept="video/*" className="hidden" onChange={(e) => handleUpload('video', e.target.files?.[0])} />
          </label>
        </div>

        {videos.length === 0 ? (
          <div className="rounded-xl border border-dashed border-studio-border p-8 text-center text-xs text-slate-500">
            Chưa có video nào trong <code className="text-slate-300">data/media/</code>. Tải lên video quay live 3–5 phút
            để phân tích RAM và chuẩn hóa 1 chạm.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
            {videos.map((v) => {
              const isActive = activeList.includes(v.filename)
              const isBusy = busyFile === v.filename
              const ramCls =
                v.ram_level === 'danger'
                  ? 'bg-rose-500/15 border-rose-500/40 text-rose-200'
                  : v.ram_level === 'warn'
                    ? 'bg-amber-500/15 border-amber-500/40 text-amber-200'
                    : 'bg-emerald-500/10 border-emerald-500/30 text-emerald-200'
              const ramPct = Math.min(100, (v.est_ram_gb / 32) * 100)
              return (
                <div
                  key={v.filename}
                  className={`rounded-xl border p-3 text-xs space-y-2 transition ${
                    isActive ? 'bg-indigo-500/10 border-indigo-500/50' : 'bg-studio-card border-studio-border'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <label className="flex items-start gap-2 cursor-pointer min-w-0">
                      <input
                        type="checkbox"
                        checked={isActive}
                        onChange={() => toggleActiveVideo(v.filename)}
                        className="mt-0.5 accent-indigo-500"
                      />
                      <span className="font-semibold text-white break-all leading-snug">{v.filename}</span>
                    </label>
                    <button
                      onClick={() => api.del(`/api/media/video/${encodeURIComponent(v.filename)}`).then(load)}
                      className="text-slate-500 hover:text-rose-400 shrink-0"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                  <div className="flex flex-wrap gap-1.5 text-[10px] font-mono text-slate-300">
                    <span className="rounded bg-studio-bg px-1.5 py-0.5">{v.width}×{v.height}</span>
                    <span className="rounded bg-studio-bg px-1.5 py-0.5">{v.fps} FPS</span>
                    <span className="rounded bg-studio-bg px-1.5 py-0.5">{Math.round(v.duration_sec)}s</span>
                    <span className="rounded bg-studio-bg px-1.5 py-0.5">{v.size_mb} MB</span>
                    {v.ready_for_3060 && (
                      <span className="inline-flex items-center gap-0.5 rounded bg-emerald-500/20 text-emerald-300 px-1.5 py-0.5 font-sans font-bold">
                        <CheckCircle2 className="w-2.5 h-2.5" /> Chuẩn 3060
                      </span>
                    )}
                  </div>
                  <div className={`rounded-lg border p-2 text-[10px] space-y-1 ${ramCls}`}>
                    <div className="flex items-center justify-between font-semibold">
                      <span className="inline-flex items-center gap-1">
                        {v.ram_level !== 'ok' && <AlertTriangle className="w-3 h-3" />}
                        Ước tính RAM: {v.est_ram_gb} GB / 32 GB
                      </span>
                      <span>{Math.round(ramPct)}%</span>
                    </div>
                    <div className="h-1.5 rounded-full bg-black/30 overflow-hidden">
                      <div
                        className={`h-full rounded-full ${v.ram_level === 'danger' ? 'bg-rose-400' : v.ram_level === 'warn' ? 'bg-amber-400' : 'bg-emerald-400'}`}
                        style={{ width: `${ramPct}%` }}
                      />
                    </div>
                    {v.ram_note && <p className="opacity-90 leading-snug">{v.ram_note}</p>}
                  </div>
                  <div className="flex gap-1.5 pt-0.5">
                    {!v.ready_for_3060 && (
                      <button
                        onClick={() => handleConvert(v.filename)}
                        disabled={isBusy}
                        className="flex-1 inline-flex items-center justify-center gap-1 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 py-1.5 text-[11px] font-bold text-white"
                      >
                        {isBusy ? <Loader2 className="w-3 h-3 animate-spin" /> : <Sparkles className="w-3 h-3" />}
                        Chuẩn hóa 720p/25fps
                      </button>
                    )}
                    <button
                      onClick={() => handleExtractVoice(v.filename)}
                      disabled={isBusy}
                      className="flex-1 inline-flex items-center justify-center gap-1 rounded-lg bg-studio-elevated hover:bg-slate-700 border border-studio-border py-1.5 text-[11px] font-semibold text-slate-200 disabled:opacity-50"
                    >
                      <Scissors className="w-3 h-3" /> Tách giọng 6s
                    </button>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>

      {/* Voice Clone & TTS Engine */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-7 rounded-2xl bg-studio-panel border border-studio-border p-4 space-y-3">
          <h2 className="inline-flex items-center gap-2 text-sm font-bold text-white">
            <Mic className="w-4 h-4 text-emerald-400" /> Cấu hình Giọng nói & Voice Clone (TTS)
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">TTS Engine</label>
              <select
                value={settings.tts_engine}
                onChange={(e) => onUpdateSettings({ tts_engine: e.target.value })}
                className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white"
              >
                <option value="edge_tts">Edge-TTS (Miễn phí, test nghe thật trên máy code)</option>
                <option value="vieneu_http">VieNeu-TTS v3 Turbo (Clone giọng Việt — RTX 3060)</option>
                <option value="openai_compat">OpenAI-Compatible TTS API</option>
                <option value="mock">Mock Silent WAV (Test offline siêu nhanh)</option>
              </select>
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">
                {settings.tts_engine === 'edge_tts' ? 'Giọng Edge-TTS' : 'Voice ID / Model'}
              </label>
              {settings.tts_engine === 'edge_tts' ? (
                <select
                  value={settings.tts_voice}
                  onChange={(e) => onUpdateSettings({ tts_voice: e.target.value })}
                  className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white"
                >
                  <option value="vi-VN-HoaiMyNeural">Nữ Việt — Hoài My (vi-VN-HoaiMyNeural)</option>
                  <option value="vi-VN-NamMinhNeural">Nam Việt — Nam Minh (vi-VN-NamMinhNeural)</option>
                </select>
              ) : (
                <input
                  value={settings.tts_voice || ''}
                  onChange={(e) => onUpdateSettings({ tts_voice: e.target.value })}
                  className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white"
                />
              )}
            </div>
            {(settings.tts_engine === 'vieneu_http' || settings.tts_engine === 'openai_compat') && (
              <div className="sm:col-span-2">
                <label className="text-[11px] text-slate-400 block mb-1">TTS Server URL</label>
                <input
                  value={settings.tts_url || ''}
                  onChange={(e) => onUpdateSettings({ tts_url: e.target.value })}
                  placeholder="http://127.0.0.1:8020"
                  className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white font-mono"
                />
              </div>
            )}
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">File giọng mẫu 3–8s (VieNeu clone)</label>
              <select
                value={settings.tts_ref_audio || ''}
                onChange={(e) => onUpdateSettings({ tts_ref_audio: e.target.value })}
                className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white"
              >
                <option value="">-- Không dùng giọng mẫu --</option>
                {voices.map((v) => (
                  <option key={v.filename} value={v.filename}>
                    {v.filename} ({v.size_kb} KB)
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Tốc độ nói Edge-TTS / Fade nối câu</label>
              <div className="flex gap-2">
                <select
                  value={settings.tts_rate || '+4%'}
                  onChange={(e) => onUpdateSettings({ tts_rate: e.target.value })}
                  className="flex-1 rounded-xl bg-studio-card border border-studio-border px-2.5 py-2 text-white"
                >
                  {['-5%', '+0%', '+4%', '+8%', '+12%'].map((r) => (
                    <option key={r} value={r}>
                      Tốc độ {r}
                    </option>
                  ))}
                </select>
                <input
                  type="number"
                  min={0}
                  max={50}
                  value={settings.audio_fade_ms ?? 12}
                  onChange={(e) => onUpdateSettings({ audio_fade_ms: Number(e.target.value) })}
                  className="w-24 rounded-xl bg-studio-card border border-studio-border px-2.5 py-2 text-white"
                  title="Fade-in/out (ms) chống tiếng rẹt nối file"
                />
              </div>
            </div>
          </div>

          <div className="rounded-xl bg-studio-card border border-studio-border p-3 space-y-2">
            <label className="text-[11px] font-semibold text-slate-300 block">Nghe thử TTS (tự áp từ điển phát âm + -14 LUFS)</label>
            <div className="flex gap-2">
              <input
                value={testText}
                onChange={(e) => setTestText(e.target.value)}
                className="flex-1 rounded-lg bg-studio-bg border border-studio-border px-3 py-1.5 text-xs text-white"
              />
              <button
                onClick={handleTestTts}
                disabled={testingTts}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 px-3.5 py-1.5 text-xs font-bold text-white disabled:opacity-50"
              >
                {testingTts ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />} Nghe thử
              </button>
            </div>
            {ttsResult && (
              <div className="space-y-1.5 pt-1 text-[11px]">
                <p className="text-slate-400">
                  Chuẩn hóa: <span className="text-emerald-200">{ttsResult.normalized_text}</span>
                </p>
                <p className="font-mono text-slate-400">
                  Engine: {ttsResult.engine} • {ttsResult.duration_sec}s • {ttsResult.latency_ms} ms • RTF {ttsResult.rtf}
                </p>
                <audio controls autoPlay src={`${ttsResult.url}?t=${Date.now()}`} className="w-full h-8" />
              </div>
            )}
          </div>
        </div>

        {/* Voice samples + BG music */}
        <div className="lg:col-span-5 space-y-4">
          <div className="rounded-2xl bg-studio-panel border border-studio-border p-4 space-y-2.5">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">Mẫu giọng (.wav)</h3>
              <label className="cursor-pointer inline-flex items-center gap-1 rounded-lg bg-studio-elevated hover:bg-slate-700 border border-studio-border px-2.5 py-1 text-[11px] font-semibold">
                <Upload className="w-3 h-3" /> Tải lên
                <input type="file" accept="audio/*" className="hidden" onChange={(e) => handleUpload('voice', e.target.files?.[0])} />
              </label>
            </div>
            {voices.length === 0 ? (
              <p className="text-xs text-slate-500 py-2">Chưa có file mẫu giọng. Dùng nút “Tách giọng 6s” ở video phía trên hoặc tải file `.wav`.</p>
            ) : (
              <div className="space-y-2 max-h-40 overflow-y-auto">
                {voices.map((v) => (
                  <div key={v.filename} className="rounded-lg bg-studio-card border border-studio-border p-2 text-xs">
                    <div className="flex items-center justify-between mb-1">
                      <span className="font-medium text-slate-200 truncate">{v.filename}</span>
                      <button onClick={() => api.del(`/api/media/voice/${encodeURIComponent(v.filename)}`).then(load)} className="text-slate-500 hover:text-rose-400">
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </div>
                    <audio controls src={v.url} className="w-full h-7" />
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="rounded-2xl bg-studio-panel border border-studio-border p-4 space-y-2.5">
            <div className="flex items-center justify-between">
              <h3 className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-slate-200">
                <Music className="w-3.5 h-3.5 text-amber-400" /> Nhạc nền live (nhẹ)
              </h3>
              <label className="cursor-pointer inline-flex items-center gap-1 rounded-lg bg-studio-elevated hover:bg-slate-700 border border-studio-border px-2.5 py-1 text-[11px] font-semibold">
                <Upload className="w-3 h-3" /> Tải nhạc
                <input type="file" accept="audio/*" className="hidden" onChange={(e) => handleUpload('music', e.target.files?.[0])} />
              </label>
            </div>
            <select
              value={settings.bg_music_file || ''}
              onChange={(e) => onUpdateSettings({ bg_music_file: e.target.value })}
              className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-xs text-white"
            >
              <option value="">-- Tắt nhạc nền --</option>
              {music.map((m) => (
                <option key={m.filename} value={m.filename}>
                  {m.filename} ({m.size_mb} MB)
                </option>
              ))}
            </select>
            <div className="flex items-center gap-2 text-xs">
              <span className="text-slate-400 text-[11px]">Âm lượng:</span>
              <input
                type="range"
                min={0}
                max={0.25}
                step={0.01}
                value={settings.bg_music_volume ?? 0.04}
                onChange={(e) => onUpdateSettings({ bg_music_volume: Number(e.target.value) })}
                className="flex-1 accent-indigo-500"
              />
              <span className="font-mono text-[11px] text-slate-300 w-9 text-right">
                {Math.round((settings.bg_music_volume ?? 0.04) * 100)}%
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

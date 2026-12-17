import { useEffect, useState } from 'react'
import {
  Camera,
  CheckCircle2,
  Copy,
  ExternalLink,
  Eye,
  EyeOff,
  Loader2,
  Palette,
  Radio,
  Tv,
  Unplug,
  Video,
  Wand2,
} from 'lucide-react'
import { api, getStageUrl } from '../lib/api'
import type { AppSettings, EngineState, ObsOverview } from '../lib/types'

interface Props {
  settings: AppSettings
  engineState: EngineState
  onUpdateSettings: (values: Record<string, any>) => Promise<void>
  onNotify: (kind: 'success' | 'error' | 'warn' | 'info', text: string) => void
}

export function ObsTiktokPage({ settings, engineState, onUpdateSettings, onNotify }: Props) {
  const [obsHost, setObsHost] = useState(settings.obs_host || '127.0.0.1')
  const [obsPort, setObsPort] = useState(String(settings.obs_port || 4455))
  const [obsPass, setObsPass] = useState(settings.obs_password || '')
  const [obs, setObs] = useState<ObsOverview>({ connected: false, current_scene: '', scenes: [], items: [], stats: {} })
  const [obsBusy, setObsBusy] = useState(false)

  const [ttUser, setTtUser] = useState(settings.tiktok_username || '')
  const [ttMode, setTtMode] = useState<'simulator' | 'tiktok_live'>(settings.tiktok_mode || 'simulator')
  const [eulerKey, setEulerKey] = useState(settings.eulerstream_api_key || '')
  const [ttBusy, setTtBusy] = useState(false)

  const stageUrl = getStageUrl()

  const refreshObs = async () => {
    try {
      const ov = await api.get<ObsOverview>('/api/obs/overview')
      setObs(ov)
    } catch {
      /* ignore */
    }
  }

  useEffect(() => {
    refreshObs()
  }, [])

  const connectObs = async () => {
    setObsBusy(true)
    try {
      const ov = await api.post<ObsOverview>('/api/obs/connect', {
        host: obsHost.trim(),
        port: Number(obsPort) || 4455,
        password: obsPass,
      })
      setObs(ov)
      onNotify('success', `Đã kết nối OBS Studio ${ov.obs_version || ''}!`)
    } catch (e: any) {
      onNotify('error', e.message)
    } finally {
      setObsBusy(false)
    }
  }

  const setupObsScene = async () => {
    setObsBusy(true)
    try {
      const res = await api.post<any>('/api/obs/setup-scene', {
        scene_name: settings.obs_scene_name || 'AILive Studio 9:16',
        source_name: settings.obs_source_name || 'AILive Stage',
        stage_url: stageUrl,
        width: settings.obs_width || 720,
        height: settings.obs_height || 1280,
      })
      onNotify('success', `Đã tạo Scene "${res.scene_name}" trỏ về ${res.stage_url}!`)
      await refreshObs()
    } catch (e: any) {
      onNotify('error', e.message)
    } finally {
      setObsBusy(false)
    }
  }

  const connectTiktok = async () => {
    setTtBusy(true)
    try {
      await api.post('/api/tiktok/connect', { username: ttUser, mode: ttMode, eulerstream_api_key: eulerKey })
      onNotify('success', ttMode === 'simulator' ? 'Đã bật chế độ giả lập TikTok.' : `Đã kết nối kênh @${ttUser}!`)
    } catch (e: any) {
      onNotify('error', e.message)
    } finally {
      setTtBusy(false)
    }
  }

  const patchOverlay = async (values: Record<string, any>) => {
    try {
      await api.patch('/api/overlay', { values })
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  const ov = engineState.overlay
  const tt = engineState.connections.tiktok

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 h-full overflow-y-auto pr-1">
      {/* OBS Studio Card */}
      <div className="rounded-2xl bg-studio-panel border border-studio-border p-4 space-y-3.5">
        <div className="flex items-center justify-between">
          <h2 className="inline-flex items-center gap-2 text-sm font-bold text-white">
            <Tv className="w-4 h-4 text-indigo-400" /> Kết nối OBS Studio (WebSocket v5)
          </h2>
          <span
            className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold ${
              obs.connected
                ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                : 'bg-slate-800 text-slate-400'
            }`}
          >
            {obs.connected ? `ONLINE ${obs.obs_version || ''}` : 'CHƯA KẾT NỐI'}
          </span>
        </div>

        {/* Stage URL copy box */}
        <div className="rounded-xl bg-indigo-950/40 border border-indigo-500/30 p-3 space-y-1.5 text-xs">
          <p className="text-[11px] font-semibold text-indigo-200">URL Browser Source dán vào OBS Studio (720×1280):</p>
          <div className="flex gap-1.5">
            <input readOnly value={stageUrl} className="flex-1 rounded-lg bg-studio-bg border border-indigo-500/30 px-2.5 py-1.5 font-mono text-[11px] text-emerald-300" />
            <button
              onClick={() => {
                navigator.clipboard?.writeText(stageUrl)
                onNotify('success', 'Đã copy URL Stage cho OBS!')
              }}
              className="rounded-lg bg-indigo-600 hover:bg-indigo-500 px-2.5 py-1.5 text-white"
              title="Copy"
            >
              <Copy className="w-3.5 h-3.5" />
            </button>
            <a
              href="/stage"
              target="_blank"
              rel="noreferrer"
              className="rounded-lg bg-studio-elevated hover:bg-slate-700 border border-studio-border px-2.5 py-1.5 text-slate-200 flex items-center"
              title="Mở tab mới"
            >
              <ExternalLink className="w-3.5 h-3.5" />
            </a>
          </div>
          <p className="text-[10px] text-slate-400">
            Trong OBS 28+: vào <b>Tools → WebSocket Server Settings → Enable WebSocket server</b> (cổng 4455). Tick{' '}
            <b>Control audio via OBS</b> trong Browser Source để thu âm trực tiếp.
          </p>
        </div>

        <div className="grid grid-cols-12 gap-2 text-xs">
          <input value={obsHost} onChange={(e) => setObsHost(e.target.value)} placeholder="127.0.0.1" className="col-span-5 rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white font-mono" />
          <input value={obsPort} onChange={(e) => setObsPort(e.target.value)} placeholder="4455" className="col-span-2 rounded-xl bg-studio-card border border-studio-border px-2.5 py-2 text-white font-mono" />
          <input type="password" value={obsPass} onChange={(e) => setObsPass(e.target.value)} placeholder="Mật khẩu (nếu có)" className="col-span-5 rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white" />
        </div>

        <div className="flex gap-2">
          {!obs.connected ? (
            <button
              onClick={connectObs}
              disabled={obsBusy}
              className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 py-2 text-xs font-bold text-white disabled:opacity-50"
            >
              {obsBusy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <CheckCircle2 className="w-3.5 h-3.5" />}
              Kết nối OBS
            </button>
          ) : (
            <>
              <button
                onClick={setupObsScene}
                disabled={obsBusy}
                className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 py-2 text-xs font-bold text-white disabled:opacity-50"
              >
                <Wand2 className="w-3.5 h-3.5" /> 1-Click tạo Scene AI Live
              </button>
              <button
                onClick={() => api.post('/api/obs/disconnect').then(() => setObs({ connected: false, current_scene: '', scenes: [], items: [], stats: {} }))}
                className="inline-flex items-center gap-1 rounded-xl bg-studio-card hover:bg-rose-600/20 border border-studio-border px-3 py-2 text-xs font-semibold text-rose-300"
              >
                <Unplug className="w-3.5 h-3.5" /> Ngắt
              </button>
            </>
          )}
        </div>

        {obs.connected && (
          <div className="space-y-3 pt-1 border-t border-studio-border text-xs">
            <div className="grid grid-cols-3 gap-2">
              <button
                onClick={() => api.post<ObsOverview>('/api/obs/virtual-cam', { enabled: !obs.virtual_cam }).then(setObs)}
                className={`inline-flex items-center justify-center gap-1.5 rounded-xl border py-2 font-bold transition ${
                  obs.virtual_cam
                    ? 'bg-emerald-500/20 border-emerald-500/50 text-emerald-200'
                    : 'bg-studio-card border-studio-border text-slate-300 hover:text-white'
                }`}
              >
                <Camera className="w-3.5 h-3.5" /> {obs.virtual_cam ? 'Tắt VirtualCam' : 'Bật VirtualCam'}
              </button>
              <button
                onClick={() => api.post<ObsOverview>('/api/obs/record', { enabled: !obs.recording }).then(setObs)}
                className={`inline-flex items-center justify-center gap-1.5 rounded-xl border py-2 font-bold transition ${
                  obs.recording
                    ? 'bg-rose-500/20 border-rose-500/50 text-rose-200'
                    : 'bg-studio-card border-studio-border text-slate-300 hover:text-white'
                }`}
              >
                <Video className="w-3.5 h-3.5" /> {obs.recording ? 'Dừng Ghi' : 'Ghi hình'}
              </button>
              <button
                onClick={() => api.post<ObsOverview>('/api/obs/stream', { enabled: !obs.streaming }).then(setObs)}
                className={`inline-flex items-center justify-center gap-1.5 rounded-xl border py-2 font-bold transition ${
                  obs.streaming
                    ? 'bg-rose-600 border-rose-400 text-white'
                    : 'bg-studio-card border-studio-border text-slate-300 hover:text-white'
                }`}
              >
                <Radio className="w-3.5 h-3.5" /> {obs.streaming ? 'Dừng Stream' : 'Stream RTMP'}
              </button>
            </div>

            <div className="flex gap-3 text-[11px] font-mono text-slate-400">
              <span>FPS: <b className="text-white">{obs.stats.fps}</b></span>
              <span>CPU OBS: <b className="text-white">{obs.stats.cpu}%</b></span>
              <span>RAM: <b className="text-white">{obs.stats.mem_mb} MB</b></span>
              <span>Drop: <b className="text-white">{obs.stats.skipped_frames}</b></span>
            </div>

            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Chuyển Scene OBS</label>
              <select
                value={obs.current_scene}
                onChange={(e) => api.post<ObsOverview>('/api/obs/scene', { scene_name: e.target.value }).then(setObs)}
                className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white"
              >
                {obs.scenes.map((sc) => (
                  <option key={sc} value={sc}>{sc}</option>
                ))}
              </select>
            </div>

            <div className="space-y-1 max-h-36 overflow-y-auto">
              {obs.items.map((it) => (
                <div key={it.id} className="flex items-center justify-between rounded-lg bg-studio-card border border-studio-border px-3 py-1.5">
                  <span className="text-slate-200">{it.name}</span>
                  <button
                    onClick={() =>
                      api
                        .post<ObsOverview>('/api/obs/source-visible', {
                          scene_name: obs.current_scene,
                          item_id: it.id,
                          visible: !it.enabled,
                        })
                        .then(setObs)
                    }
                    className={it.enabled ? 'text-emerald-400' : 'text-slate-500'}
                  >
                    {it.enabled ? <Eye className="w-4 h-4" /> : <EyeOff className="w-4 h-4" />}
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Right Column: TikTok + Overlay Customizer */}
      <div className="space-y-4">
        <div className="rounded-2xl bg-studio-panel border border-studio-border p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-white">Kết nối TikTok Live (đọc Comment)</h2>
            <span className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold ${tt.connected ? 'bg-emerald-500/20 text-emerald-300' : 'bg-slate-800 text-slate-400'}`}>
              {tt.connected ? `${tt.mode.toUpperCase()} • ON` : 'OFF'}
            </span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Chế độ nhận comment</label>
              <select value={ttMode} onChange={(e) => setTtMode(e.target.value as any)} className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white">
                <option value="simulator">Simulator (Giả lập để test)</option>
                <option value="tiktok_live">TikTokLive (Kênh đang live thật)</option>
              </select>
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">@Username kênh TikTok</label>
              <input value={ttUser} onChange={(e) => setTtUser(e.target.value)} placeholder="@tenkenh_tiktok" className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white" />
            </div>
            <div className="sm:col-span-2">
              <label className="text-[11px] text-slate-400 block mb-1">EulerStream API Key (tùy chọn — tăng rate limit)</label>
              <input type="password" value={eulerKey} onChange={(e) => setEulerKey(e.target.value)} placeholder="Để trống dùng mức free community" className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white" />
            </div>
            <div className="sm:col-span-2">
              <label className="text-[11px] text-slate-400 block mb-1">Webhook nhận text reply (tùy chọn — nối bot chat hợp lệ của shop)</label>
              <input
                value={settings.reply_webhook_url || ''}
                onChange={(e) => onUpdateSettings({ reply_webhook_url: e.target.value })}
                placeholder="https://your-shop-webhook.example/reply"
                className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white font-mono"
              />
            </div>
          </div>
          <div className="flex flex-wrap gap-4 text-xs text-slate-300">
            <label className="inline-flex items-center gap-1.5">
              <input type="checkbox" checked={Boolean(settings.greet_joiners)} onChange={(e) => onUpdateSettings({ greet_joiners: e.target.checked })} className="accent-indigo-500" />
              Chào khách mới vào (cooldown {settings.greet_cooldown_sec}s)
            </label>
            <label className="inline-flex items-center gap-1.5">
              <input type="checkbox" checked={Boolean(settings.thank_gifts)} onChange={(e) => onUpdateSettings({ thank_gifts: e.target.checked })} className="accent-indigo-500" />
              Cảm ơn tặng quà (P0)
            </label>
          </div>
          <div className="flex gap-2">
            <button onClick={connectTiktok} disabled={ttBusy} className="flex-1 rounded-xl bg-rose-600 hover:bg-rose-500 py-2 text-xs font-bold text-white disabled:opacity-50">
              {ttBusy ? 'Đang kết nối...' : 'Kết nối TikTok'}
            </button>
            {tt.connected && (
              <button onClick={() => api.post('/api/tiktok/disconnect')} className="rounded-xl bg-studio-card border border-studio-border px-3.5 py-2 text-xs font-semibold text-slate-300">
                Ngắt
              </button>
            )}
          </div>
          {tt.last_error && <p className="text-[11px] text-rose-300">{tt.last_error}</p>}
        </div>

        {/* Overlay Customizer */}
        <div className="rounded-2xl bg-studio-panel border border-studio-border p-4 space-y-3 text-xs">
          <h2 className="inline-flex items-center gap-2 text-sm font-bold text-white">
            <Palette className="w-4 h-4 text-amber-400" /> Tùy biến giao diện OBS Stage
          </h2>
          <div className="grid grid-cols-2 gap-2.5">
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Chủ đề màu</label>
              <select value={ov.theme} onChange={(e) => patchOverlay({ theme: e.target.value })} className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white">
                <option value="coral">Coral TikTok (Đỏ cam nổi bật)</option>
                <option value="emerald">Emerald Fresh (Xanh ngọc)</option>
                <option value="gold">Luxury Gold (Vàng sang)</option>
                <option value="minimal">Clean Minimal (Tối giản)</option>
              </select>
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Vị trí thẻ sản phẩm</label>
              <select value={ov.product_card_pos} onChange={(e) => patchOverlay({ product_card_pos: e.target.value })} className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white">
                <option value="top-right">Trên bên phải</option>
                <option value="mid-right">Giữa bên phải</option>
                <option value="bottom-right">Dưới phải (trên chat)</option>
              </select>
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Tốc độ chữ chạy ({ov.marquee_speed}s)</label>
              <input type="range" min={8} max={35} value={ov.marquee_speed} onChange={(e) => patchOverlay({ marquee_speed: Number(e.target.value) })} className="w-full accent-indigo-500 mt-1.5" />
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Nhãn minh bạch AI</label>
              <input value={ov.ai_badge_text || ''} onChange={(e) => patchOverlay({ ai_badge_text: e.target.value })} className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white" />
            </div>
          </div>
          <label className="inline-flex items-center gap-2 text-slate-300">
            <input type="checkbox" checked={Boolean(ov.transparent_bg)} onChange={(e) => patchOverlay({ transparent_bg: e.target.checked })} className="accent-indigo-500" />
            Nền trong suốt (chỉ dùng overlay đè lên nguồn video riêng trong OBS)
          </label>
          <p className="text-[10px] text-amber-300/90">
            Khuyến nghị tuân thủ: luôn giữ bật nhãn <b>AI HOST</b> và lưu log phiên live trong tab Cài đặt.
          </p>
        </div>
      </div>
    </div>
  )
}

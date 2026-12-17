import { useEffect, useRef, useState } from 'react'
import { Bot, MessageCircle, ShoppingBag, Sparkles, Timer, Volume2, VolumeX, Wifi } from 'lucide-react'
import { api, formatUptime } from '../lib/api'
import type { EngineState, QueueItem } from '../lib/types'

const THEMES = {
  coral: {
    banner: 'from-rose-600 via-red-500 to-orange-500',
    accent: 'bg-rose-500',
    pill: 'bg-rose-600/90 border-rose-300/40',
    price: 'text-rose-400',
    ring: 'from-rose-500/40 via-amber-400/20 to-indigo-500/30',
  },
  emerald: {
    banner: 'from-emerald-600 via-teal-500 to-cyan-500',
    accent: 'bg-emerald-500',
    pill: 'bg-emerald-600/90 border-emerald-300/40',
    price: 'text-emerald-400',
    ring: 'from-emerald-500/40 via-teal-400/20 to-cyan-500/30',
  },
  gold: {
    banner: 'from-amber-600 via-yellow-500 to-orange-500',
    accent: 'bg-amber-500',
    pill: 'bg-amber-600/90 border-yellow-200/40',
    price: 'text-amber-300',
    ring: 'from-amber-400/40 via-yellow-300/20 to-rose-500/30',
  },
  minimal: {
    banner: 'from-slate-800/95 via-slate-900/95 to-slate-800/95',
    accent: 'bg-indigo-500',
    pill: 'bg-slate-900/90 border-white/20',
    price: 'text-indigo-300',
    ring: 'from-indigo-500/35 via-violet-500/20 to-slate-600/30',
  },
}

interface StageViewProps {
  engineState: EngineState | null
  lastChunk: QueueItem | null
  stopAudioSeq: number
  isStandalone?: boolean
  muted?: boolean
  onToggleMute?: () => void
  showSafeZone?: boolean
}

export function StageView({
  engineState,
  lastChunk,
  stopAudioSeq,
  isStandalone = false,
  muted = false,
  onToggleMute,
  showSafeZone = false,
}: StageViewProps) {
  const ov = engineState?.overlay
  const theme = THEMES[ov?.theme || 'coral'] || THEMES.coral
  const product = engineState?.pinned_product
  const activeItem = engineState?.active_item
  const avatarMode = engineState?.avatar_mode || 'browser_demo'
  const mediaFiles = engineState?.active_media_files || []
  const isSpeaking = Boolean(activeItem)

  const [mediaIdx, setMediaIdx] = useState(0)
  const [countdownLeft, setCountdownLeft] = useState(0)
  const [rtcStatus, setRtcStatus] = useState<'idle' | 'connecting' | 'connected' | 'error'>('idle')
  const [needUnlock, setNeedUnlock] = useState(false)

  const rtcVideoRef = useRef<HTMLVideoElement | null>(null)
  const pcRef = useRef<RTCPeerConnection | null>(null)
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const musicRef = useRef<HTMLAudioElement | null>(null)
  const playedIdRef = useRef<string>('')

  // Countdown tick
  useEffect(() => {
    if (!ov) return
    const update = () => {
      if (ov.countdown_running && ov.countdown_ends_at) {
        setCountdownLeft(Math.max(0, Math.ceil(ov.countdown_ends_at - Date.now() / 1000)))
      } else {
        setCountdownLeft(ov.countdown_seconds || 0)
      }
    }
    update()
    const id = window.setInterval(update, 500)
    return () => window.clearInterval(id)
  }, [ov?.countdown_running, ov?.countdown_ends_at, ov?.countdown_seconds])

  // Keep media index valid
  useEffect(() => {
    if (mediaIdx >= mediaFiles.length && mediaFiles.length > 0) setMediaIdx(0)
  }, [mediaFiles.length, mediaIdx])

  // WebRTC handshake for LiveTalking mode (only standalone or if user wants preview)
  useEffect(() => {
    if (!isStandalone || avatarMode !== 'livetalking') {
      if (pcRef.current) {
        pcRef.current.close()
        pcRef.current = null
      }
      setRtcStatus('idle')
      return
    }
    let cancelled = false
    let retryTimer: number | null = null

    let heartbeat: number | undefined
    const connectRtc = async () => {
      window.clearInterval(heartbeat)
      if (retryTimer !== null) window.clearTimeout(retryTimer)
      retryTimer = null
      if (cancelled) return
      setRtcStatus('connecting')
      try {
        if (pcRef.current) {
          pcRef.current.onconnectionstatechange = null
          pcRef.current.close()
        }
        const pc = new RTCPeerConnection({ iceServers: [] })
        pcRef.current = pc
        pc.addTransceiver('video', { direction: 'recvonly' })
        pc.addTransceiver('audio', { direction: 'recvonly' })
        pc.ontrack = (ev) => {
          if (rtcVideoRef.current && ev.streams[0]) {
            rtcVideoRef.current.srcObject = ev.streams[0]
            rtcVideoRef.current.play().catch(() => setNeedUnlock(true))
          }
        }
        let sid: number | undefined
        const retry = () => {
          if (cancelled || pcRef.current !== pc || retryTimer !== null) return
          window.clearInterval(heartbeat)
          setRtcStatus('error')
          retryTimer = window.setTimeout(connectRtc, 3000)
        }
        const renew = async () => {
          if (cancelled || pcRef.current !== pc || sid === undefined || pc.connectionState !== 'connected') return
          try {
            await api.post('/api/livetalking/session', { sessionid: sid })
            if (!cancelled && pcRef.current === pc) setRtcStatus('connected')
          } catch { retry() }
        }
        pc.onconnectionstatechange = () => {
          if (pc.connectionState === 'connected') {
            if (retryTimer !== null) window.clearTimeout(retryTimer)
            retryTimer = null
            window.clearInterval(heartbeat)
            void renew()
            heartbeat = window.setInterval(renew, 2500)
          } else if (['failed', 'disconnected', 'closed'].includes(pc.connectionState)) retry()
        }
        const offer = await pc.createOffer()
        await pc.setLocalDescription(offer)
        await new Promise<void>((resolve) => {
          if (pc.iceGatheringState === 'complete') return resolve()
          const check = () => {
            if (pc.iceGatheringState === 'complete') {
              pc.removeEventListener('icegatheringstatechange', check)
              resolve()
            }
          }
          pc.addEventListener('icegatheringstatechange', check)
          window.setTimeout(resolve, 1200)
        })
        const ans = await api.post<{ sdp: string; type: RTCSdpType; sessionid?: number }>(
          '/api/livetalking/offer',
          { sdp: pc.localDescription?.sdp || offer.sdp, type: offer.type }
        )
        if (cancelled || pcRef.current !== pc) return
        if (ans.sessionid == null) throw new Error('Thiếu session')
        sid = Number(ans.sessionid)
        await pc.setRemoteDescription({ sdp: ans.sdp, type: ans.type })
        if (!cancelled && pc.connectionState !== 'connected' && retryTimer === null)
          retryTimer = window.setTimeout(connectRtc, 12000)
      } catch {
        if (!cancelled) {
          setRtcStatus('error')
          retryTimer = window.setTimeout(connectRtc, 4000)
        }
      }
    }

    connectRtc()
    return () => {
      cancelled = true
      window.clearInterval(heartbeat)
      if (retryTimer) window.clearTimeout(retryTimer)
      if (pcRef.current) {
        pcRef.current.close()
        pcRef.current = null
      }
    }
  }, [avatarMode, isStandalone, engineState?.connections.livetalking.url])

  // Browser demo audio playback
  useEffect(() => {
    if (avatarMode !== 'browser_demo' || !lastChunk || !lastChunk.audio_url) return
    if (playedIdRef.current === lastChunk.id) return
    // In embedded dashboard preview when muted, still avoid firing duplicate chunk-done if OBS stage is open
    playedIdRef.current = lastChunk.id
    if (!audioRef.current) {
      audioRef.current = new Audio()
    }
    const el = audioRef.current
    el.pause()
    el.src = lastChunk.audio_url
    el.muted = muted
    el.onended = () => {
      if (isStandalone || !muted) {
        api.post('/api/engine/chunk-done', { item_id: lastChunk.id }).catch(() => {})
      }
    }
    el.play().catch(() => {
      if (!muted) setNeedUnlock(true)
    })
  }, [lastChunk, avatarMode, muted, isStandalone])

  // Sync mute on live audio elements
  useEffect(() => {
    if (audioRef.current) audioRef.current.muted = muted
    if (rtcVideoRef.current) rtcVideoRef.current.muted = muted
    if (musicRef.current) {
      musicRef.current.muted = muted
      musicRef.current.volume = Math.max(0, Math.min(1, engineState?.bg_music_volume ?? 0.04))
    }
  }, [muted, engineState?.bg_music_volume])

  // Stop audio signal
  useEffect(() => {
    if (stopAudioSeq > 0 && audioRef.current) {
      audioRef.current.pause()
      audioRef.current.currentTime = 0
    }
  }, [stopAudioSeq])

  // Background music
  useEffect(() => {
    const file = engineState?.bg_music_file
    if (!file || engineState?.state !== 'running') {
      if (musicRef.current) {
        musicRef.current.pause()
      }
      return
    }
    if (!musicRef.current) musicRef.current = new Audio()
    const m = musicRef.current
    const targetSrc = `/music/${encodeURIComponent(file)}`
    if (!m.src.endsWith(targetSrc)) m.src = targetSrc
    m.loop = true
    m.muted = muted
    m.volume = Math.max(0, Math.min(1, engineState.bg_music_volume ?? 0.04))
    m.play().catch(() => {})
  }, [engineState?.bg_music_file, engineState?.state, engineState?.bg_music_volume, muted])

  const cardPosClass = {
    'top-right': 'top-[19%] right-3',
    'mid-right': 'top-[38%] right-3',
    'bottom-right': 'bottom-[32%] right-3',
  }[ov?.product_card_pos || 'top-right']

  const currentVideo = mediaFiles.length > 0 ? `/media/${encodeURIComponent(mediaFiles[mediaIdx % mediaFiles.length])}` : ''
  const marqueeText = (ov?.marquee_text || 'FREESHIP TOÀN QUỐC  •  DEAL SHOCK  •  ').trim() + '   •   '
  const marqueeSpeed = Math.max(6, Math.min(45, ov?.marquee_speed || 18))

  return (
    <div
      className={`relative overflow-hidden select-none ${
        ov?.transparent_bg ? 'bg-transparent' : 'bg-[#0c1018]'
      } ${isStandalone ? 'w-screen h-screen' : 'w-full aspect-[9/16] rounded-2xl border border-studio-border shadow-2xl'}`}
    >
      {/* 1. Background / Avatar Video Layer */}
      {avatarMode === 'livetalking' ? (
        <video
          ref={rtcVideoRef}
          autoPlay
          playsInline
          muted={muted}
          className="absolute inset-0 w-full h-full object-cover"
        />
      ) : currentVideo ? (
        <video
          key={currentVideo}
          src={currentVideo}
          autoPlay
          muted
          playsInline
          loop={mediaFiles.length === 1}
          onEnded={() => setMediaIdx((i) => (i + 1) % mediaFiles.length)}
          className="absolute inset-0 w-full h-full object-cover"
        />
      ) : (
        <div className="absolute inset-0 flex flex-col items-center justify-center bg-gradient-to-b from-[#1a1625] via-[#131826] to-[#0a0d14]">
          <div
            className={`w-44 h-44 rounded-full bg-gradient-to-tr ${theme.ring} blur-2xl transition-transform duration-300 ${
              isSpeaking ? 'scale-125 opacity-95' : 'scale-100 opacity-60'
            }`}
          />
          <div className="absolute flex flex-col items-center text-center px-6">
            <div
              className={`w-24 h-24 rounded-full border-2 flex items-center justify-center transition-all duration-200 ${
                isSpeaking
                  ? 'border-emerald-400 bg-emerald-500/15 scale-105 shadow-lg shadow-emerald-500/20'
                  : 'border-white/15 bg-white/5'
              }`}
            >
              <Sparkles className={`w-10 h-10 ${isSpeaking ? 'text-emerald-300' : 'text-slate-400'}`} />
            </div>
            <p className="mt-4 text-sm font-semibold text-white/90">Chế độ Preview / Demo</p>
            <p className="mt-1 text-[11px] text-slate-400 max-w-[200px] leading-relaxed">
              Tải video gốc 3–5 phút ở tab <span className="text-slate-200">Avatar & Giọng nói</span> hoặc bật LiveTalking
              trên máy RTX 3060.
            </p>
          </div>
        </div>
      )}

      {/* Subtle top/bottom vignette for legibility */}
      {!ov?.transparent_bg && (
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-b from-black/35 via-transparent to-black/60" />
      )}

      {/* LiveTalking WebRTC reconnecting badge */}
      {avatarMode === 'livetalking' && rtcStatus !== 'connected' && (
        <div className="absolute inset-0 flex items-center justify-center bg-black/55 backdrop-blur-sm z-30">
          <div className="rounded-2xl border border-white/15 bg-slate-950/90 px-5 py-4 text-center">
            <Wifi className="w-7 h-7 mx-auto text-amber-400 animate-pulse" />
            <p className="mt-2 text-xs font-semibold text-white">
              {!isStandalone ? (engineState?.stage_ready ? 'WebRTC đã kết nối tại /stage' : 'Chờ OBS mở /stage') : rtcStatus === 'connecting' ? 'Đang kết nối LiveTalking WebRTC...' : 'Chờ LiveTalking phản hồi...'}
            </p>
            <p className="mt-0.5 text-[10px] text-slate-400 font-mono">
              {isStandalone ? engineState?.connections.livetalking.url : 'Xem hình và kiểm tra tiếng trong OBS'}
            </p>
          </div>
        </div>
      )}

      {/* 2. Top AI Disclosure Badge (TikTok safe zone) */}
      {ov?.show_ai_badge && (
        <div className="absolute top-[9%] left-3 z-20 flex items-center gap-1.5 rounded-full bg-black/55 border border-white/20 px-2.5 py-1 backdrop-blur-md">
          <Bot className="w-3 h-3 text-emerald-400" />
          <span className="text-[10px] font-semibold tracking-wide text-white/95">
            {ov.ai_badge_text || 'AI HOST'}
          </span>
        </div>
      )}

      {/* 3. Flash Sale Countdown Pill */}
      {ov?.show_countdown && (
        <div
          className={`absolute top-[9%] right-3 z-20 flex items-center gap-1.5 rounded-full border px-2.5 py-1 backdrop-blur-md shadow-lg ${theme.pill}`}
        >
          <Timer className="w-3 h-3 text-white" />
          <span className="text-[10px] font-bold uppercase tracking-wider text-white">
            {ov.countdown_label || 'FLASH SALE'}
          </span>
          <span className="font-mono text-[11px] font-extrabold text-white bg-black/30 rounded px-1.5 py-0.5">
            {formatUptime(countdownLeft)}
          </span>
        </div>
      )}

      {/* 4. Scrolling Marquee Banner */}
      {ov?.show_marquee && (
        <div
          className={`absolute top-[13.5%] inset-x-0 z-20 overflow-hidden bg-gradient-to-r ${theme.banner} py-1.5 shadow-lg border-y border-white/25`}
        >
          <div
            className="marquee-track text-white font-extrabold uppercase tracking-wide text-xs sm:text-sm text-stroke-sm"
            style={{ ['--marquee-duration' as any]: `${marqueeSpeed}s` }}
          >
            <span className="pr-4">{marqueeText.repeat(4)}</span>
            <span className="pr-4">{marqueeText.repeat(4)}</span>
          </div>
        </div>
      )}

      {/* 5. Pinned Product Card */}
      {ov?.show_product_card && product && (
        <div
          className={`absolute ${cardPosClass} z-20 w-[44%] max-w-[230px] rounded-2xl bg-black/65 border border-white/20 p-2.5 backdrop-blur-md shadow-xl`}
        >
          <div className="flex items-center justify-between gap-1">
            <span className={`inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[9px] font-bold text-white ${theme.accent}`}>
              <ShoppingBag className="w-2.5 h-2.5" />
              MÃ #{product.cart_index}
            </span>
            {product.badge && (
              <span className="text-[8px] font-bold uppercase text-amber-300 truncate">{product.badge}</span>
            )}
          </div>
          <p className="mt-1.5 text-[11px] font-bold text-white leading-tight line-clamp-2">
            {product.short_name || product.name}
          </p>
          <div className="mt-1 flex items-baseline gap-1.5 flex-wrap">
            <span className={`text-sm font-extrabold leading-none ${theme.price}`}>
              {product.sale_price || 'Xem giỏ'}
            </span>
            {product.original_price && (
              <span className="text-[10px] text-slate-400 line-through">{product.original_price}</span>
            )}
          </div>
        </div>
      )}

      {/* 6. Active Comment Reply Toast */}
      {ov?.show_reply_toast && activeItem?.reply_to_nickname && (
        <div className="absolute bottom-[36%] left-3 right-3 z-20 animate-fadeSlideUp">
          <div className="inline-flex max-w-full flex-col rounded-2xl bg-indigo-950/85 border border-indigo-400/40 px-3 py-2 backdrop-blur-md shadow-xl">
            <div className="flex items-center gap-1.5 text-[10px] font-bold text-indigo-300">
              <MessageCircle className="w-3 h-3" />
              <span>Đang trả lời @{activeItem.reply_to_nickname}</span>
            </div>
            {activeItem.reply_to_comment && (
              <p className="mt-0.5 text-[11px] text-white/95 line-clamp-2 leading-snug">
                “{activeItem.reply_to_comment}”
              </p>
            )}
          </div>
        </div>
      )}

      {/* 7. Live Captions (positioned safely above TikTok bottom chat zone) */}
      {ov?.show_captions && activeItem?.display_text && (
        <div className="absolute bottom-[27%] inset-x-3 z-20 flex justify-center">
          <div className="max-w-[94%] rounded-xl bg-black/70 border border-white/15 px-3 py-1.5 text-center backdrop-blur-sm shadow-lg">
            <p className="text-[11px] sm:text-xs font-semibold text-white leading-snug text-stroke-sm">
              {activeItem.display_text}
            </p>
          </div>
        </div>
      )}

      {/* 8. Speaking Equalizer indicator */}
      {ov?.show_eq && isSpeaking && (
        <div className="absolute top-[20%] left-3 z-20 flex items-end gap-0.5 h-4 rounded-full bg-black/50 border border-emerald-400/30 px-2 py-1 backdrop-blur-sm">
          <span className="w-0.5 h-full bg-emerald-400 rounded-full origin-bottom animate-eq1" />
          <span className="w-0.5 h-full bg-emerald-300 rounded-full origin-bottom animate-eq2" />
          <span className="w-0.5 h-full bg-emerald-400 rounded-full origin-bottom animate-eq3" />
          <span className="w-0.5 h-full bg-emerald-300 rounded-full origin-bottom animate-eq4" />
        </div>
      )}

      {/* TikTok chat safe-zone guide (preview only) */}
      {!isStandalone && showSafeZone && (
        <div className="pointer-events-none absolute inset-x-0 bottom-0 h-[25%] z-10 border-t border-dashed border-amber-400/60 bg-amber-500/10 flex items-center justify-center">
          <span className="text-[10px] font-medium text-amber-200/80 bg-black/40 px-2 py-0.5 rounded">
            Vùng comment TikTok (tránh đặt chữ ở đây)
          </span>
        </div>
      )}

      {/* Audio autoplay unlock overlay (if browser blocks sound) */}
      {needUnlock && !muted && (
        <button
          onClick={() => {
            setNeedUnlock(false)
            audioRef.current?.play().catch(() => {})
            rtcVideoRef.current?.play().catch(() => {})
            musicRef.current?.play().catch(() => {})
          }}
          className="absolute bottom-4 left-1/2 -translate-x-1/2 z-40 rounded-full bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold text-xs px-4 py-2 shadow-xl"
        >
          Bấm để bật âm thanh Stage
        </button>
      )}

      {/* Preview mute button */}
      {!isStandalone && avatarMode === 'browser_demo' && onToggleMute && (
        <button
          onClick={onToggleMute}
          title={muted ? 'Bật tiếng preview' : 'Tắt tiếng preview (tránh vọng khi mở OBS)'}
          className="absolute bottom-2.5 right-2.5 z-30 rounded-full bg-black/65 hover:bg-black/85 border border-white/15 p-1.5 text-white backdrop-blur-md transition"
        >
          {muted ? <VolumeX className="w-3.5 h-3.5 text-slate-300" /> : <Volume2 className="w-3.5 h-3.5 text-emerald-400" />}
        </button>
      )}
    </div>
  )
}

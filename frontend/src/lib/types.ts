export interface OverlayConfig {
  theme: 'coral' | 'emerald' | 'gold' | 'minimal'
  show_marquee: boolean
  marquee_text: string
  marquee_speed: number
  show_countdown: boolean
  countdown_label: string
  countdown_seconds: number
  countdown_running: boolean
  countdown_ends_at: number
  show_product_card: boolean
  product_card_pos: 'top-right' | 'mid-right' | 'bottom-right'
  show_reply_toast: boolean
  show_captions: boolean
  show_ai_badge: boolean
  ai_badge_text: string
  show_eq: boolean
  stage_width: number
  stage_height: number
  transparent_bg: boolean
}

export interface Product {
  id: number
  name: string
  short_name: string
  cart_index: number
  original_price: string
  sale_price: string
  voucher_note: string
  badge: string
  usp: string
  specs: string
  description: string
  shipping_policy: string
  return_policy: string
  target_audience: string
  tone: string
  is_pinned: number
  script_count?: number
}

export interface ScriptBlock {
  id: number
  product_id: number
  category: string
  title: string
  content: string
  audio_file?: string
  sort_order: number
  enabled: number
  angle: string
  chunk_count?: number
  word_count?: number
  est_seconds?: number
}

export interface FaqItem {
  id: number
  title: string
  keywords: string
  samples: string
  spoken_reply: string
  text_reply: string
  priority: number
  cache_audio: number
  enabled: number
  hit_count: number
}

export interface PronunciationRule {
  id: number
  pattern: string
  replacement: string
  is_regex: number
  note: string
  enabled: number
}

export interface BannedWordRule {
  id: number
  pattern: string
  action: 'replace' | 'block'
  replacement: string
  reason: string
  enabled: number
}

export interface QueueItem {
  id: string
  priority: number
  seq: number
  source: 'script' | 'human_audio' | 'announce' | 'faq' | 'llm' | 'manual' | 'join' | 'gift' | 'fallback' | 'guard'
  display_text: string
  tts_text: string
  label: string
  prebuilt_audio_file?: string
  reply_to_nickname: string
  reply_to_comment: string
  comment_ts: number
  created_at: number
  started_at: number
  tts_status: 'pending' | 'generating' | 'ready' | 'failed'
  audio_url: string
  duration_sec: number
  tts_cached: boolean
  tts_ms: number
  tts_error: string
}

export interface CommentEntry {
  id: string
  ts: number
  event_type: 'comment' | 'join' | 'gift'
  raw_nickname: string
  nickname: string
  comment: string
  tier: 'T1' | 'T2' | 'T3' | 'GUARD' | 'JOIN' | 'GIFT'
  guard_category?: string
  flag_cskh?: boolean
  reason: string
  priority: number
  faq_score?: number
  text_reply: string
  status: string
}

export interface EngineStats {
  comments_total: number
  comments_t1_filtered: number
  comments_guard?: number
  comments_off_topic?: number
  comments_complaint?: number
  comments_t2_faq: number
  comments_t3_llm: number
  joins_greeted: number
  gifts_thanked: number
  chunks_spoken: number
  script_cycles: number
  llm_calls: number
  prompt_tokens: number
  cached_tokens: number
  completion_tokens: number
  cost_usd: number
  tts_calls: number
  tts_cache_hits: number
  avg_tts_ms: number
  avg_llm_ms: number
  avg_reply_latency_sec: number
  zero_token_pct: number
  naive_cost_usd: number
  cost_vnd: number
  naive_cost_vnd: number
  money_saved_pct: number
  deepseek_is_peak: boolean
  prompt_cache_hit_pct: number
}

export interface EngineState {
  state: 'idle' | 'running' | 'paused'
  started_at: number
  uptime_sec: number
  active_item: QueueItem | null
  queue: QueueItem[]
  queue_total: number
  ready_sec: number
  stage_ready: boolean
  playback_error: string
  pending_moderation_count?: number
  comments_muted?: boolean
  moderation_mode?: boolean
  scope_mode?: string
  budget_ok?: boolean
  budget_note?: string
  current_audiotype?: number
  lt_recording?: boolean
  preflight?: PreflightCheck[]
  batch_pending: number
  paraphrase_inflight: boolean
  pinned_product: Product | null
  overlay: OverlayConfig
  avatar_mode: 'browser_demo' | 'livetalking'
  active_media_files: string[]
  bg_music_file: string
  bg_music_volume: number
  connections: {
    livetalking: { connected: boolean; sessionid: number; url: string; mode: string }
    obs: { connected: boolean; host: string; port: number; obs_version: string; last_error: string }
    tiktok: { mode: string; username: string; connected: boolean; last_error: string }
    tts_engine: string
    llm_provider: string
    llm_has_key: boolean
  }
  stats: EngineStats
}

export interface SystemHealth {
  hostname: string
  os: string
  python: string
  ffmpeg: boolean
  cpu_pct: number
  cpu_cores: number
  ram_used_gb: number
  ram_total_gb: number
  ram_pct: number
  disk_free_gb: number
  disk_total_gb: number
  gpu: {
    name: string
    vram_used_mb: number
    vram_total_mb: number
    util_pct: number
    temp_c: number
    is_nvidia: boolean
  } | null
}

export interface MediaVideo {
  filename: string
  url: string
  size_mb: number
  width: number
  height: number
  fps: number
  duration_sec: number
  codec: string
  has_audio: boolean
  est_ram_gb: number
  ram_level: 'ok' | 'warn' | 'danger'
  ram_note: string
  ready_for_3060: boolean
}

export interface MediaVoice {
  filename: string
  url: string
  size_kb: number
}

export interface MediaMusic {
  filename: string
  url: string
  size_mb: number
}

export interface MediaAudioScript {
  filename: string
  url: string
  size_kb: number
}

export interface Persona {
  id: number
  name: string
  host_name: string
  style: string
  is_active: number
}

export interface Announcement {
  id: number
  title: string
  content: string
  interval_min: number
  priority: number
  enabled: number
  last_fired_at: number
}

export interface KbDoc {
  id: number
  title: string
  filename: string
  content: string
  chunk_count: number
  enabled: number
}

export interface BlockedUser {
  id: number
  nickname: string
  norm_key: string
  reason: string
  created_at: number
}

export interface PreflightCheck {
  key: string
  label: string
  ok: boolean
  level: 'ok' | 'warn' | 'error'
  hint: string
}

export interface LogEntry {
  id: number
  ts: number
  level: string
  category: string
  message: string
}

export interface LlmPreset {
  label: string
  base_url: string
  model: string
  input_per_m: number
  cached_input_per_m: number
  output_per_m: number
  peak_multiplier: number
  note: string
}

export interface ObsOverview {
  connected: boolean
  obs_version?: string
  current_scene: string
  scenes: string[]
  items: { id: number; name: string; enabled: boolean }[]
  virtual_cam?: boolean
  recording?: boolean
  streaming?: boolean
  stats: { fps?: number; cpu?: number; mem_mb?: number; skipped_frames?: number }
  error?: string
}

export type AppSettings = Record<string, any> & { overlay: OverlayConfig }

import { useEffect, useState } from 'react'
import { Loader2, Mic, Pin, Plus, Save, Sparkles, Trash2, Upload, Wand2 } from 'lucide-react'
import { api } from '../lib/api'
import type { AppSettings, MediaAudioScript, Product, ScriptBlock } from '../lib/types'

interface Props {
  products: Product[]
  settings: AppSettings
  onRefreshProducts: () => Promise<void>
  onNotify: (kind: 'success' | 'error' | 'warn' | 'info', text: string) => void
  onUpdateSettings: (values: Record<string, any>) => Promise<void>
}

const ANGLES = [
  'tổng quan',
  'giá hời & tiết kiệm',
  'an toàn cho gia đình & mẹ bỉm',
  'tiện lợi văn phòng & cuộc sống',
  'flash sale & quà tặng',
]

const EMPTY_PRODUCT = {
  name: '',
  short_name: '',
  cart_index: 1,
  original_price: '',
  sale_price: '',
  voucher_note: '',
  badge: '',
  usp: '',
  specs: '',
  description: '',
  shipping_policy: 'Nội thành HN/HCM 1–2 ngày, các tỉnh 2–4 ngày. Có mã Freeship trong giỏ hàng.',
  return_policy: 'Đổi trả miễn phí 15 ngày nếu lỗi nhà sản xuất hoặc thiếu hàng.',
  target_audience: '',
  tone: 'Nhiệt tình, tự nhiên, dễ nghe',
  is_pinned: 0,
}

export function ProductsPage({ products, settings, onRefreshProducts, onNotify, onUpdateSettings }: Props) {
  const [selectedId, setSelectedId] = useState<number | null>(products[0]?.id ?? null)
  const [form, setForm] = useState<any>(EMPTY_PRODUCT)
  const [scripts, setScripts] = useState<ScriptBlock[]>([])
  const [saving, setSaving] = useState(false)
  const [generating, setGenerating] = useState(false)
  const [genCount, setGenCount] = useState(16)
  const [genAngle, setGenAngle] = useState('tổng quan')
  const [replaceExisting, setReplaceExisting] = useState(true)
  const [newBlockText, setNewBlockText] = useState('')
  const [newBlockCat, setNewBlockCat] = useState('Giới thiệu')
  const [audioScripts, setAudioScripts] = useState<MediaAudioScript[]>([])

  const loadAudioScripts = async () => {
    try {
      const m = await api.get<{ audio_scripts: MediaAudioScript[] }>('/api/media')
      setAudioScripts(m.audio_scripts || [])
    } catch {
      /* ignore */
    }
  }

  useEffect(() => {
    loadAudioScripts()
  }, [])

  const uploadAudioScript = async (file?: File | null) => {
    if (!file) return
    try {
      const res = await api.upload<{ filename: string }>('/api/media/upload?kind=audio_script', file)
      await loadAudioScripts()
      onNotify('success', `Đã tải file thu âm: ${res.filename}. Chọn gắn vào từng đoạn kịch bản bên dưới.`)
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  useEffect(() => {
    if (!selectedId && products.length > 0) setSelectedId(products[0].id)
  }, [products, selectedId])

  useEffect(() => {
    const p = products.find((x) => x.id === selectedId)
    if (p) {
      setForm({ ...EMPTY_PRODUCT, ...p })
      loadScripts(p.id)
    } else if (selectedId === -1) {
      setForm({ ...EMPTY_PRODUCT, cart_index: products.length + 1 })
      setScripts([])
    }
  }, [selectedId, products])

  const loadScripts = async (pid: number) => {
    try {
      const list = await api.get<ScriptBlock[]>(`/api/scripts?product_id=${pid}`)
      setScripts(list)
    } catch {
      setScripts([])
    }
  }

  const handleSaveProduct = async () => {
    if (!form.name?.trim()) return onNotify('warn', 'Vui lòng nhập tên sản phẩm.')
    setSaving(true)
    try {
      const payload = { ...form, cart_index: Number(form.cart_index) || 1, is_pinned: Number(form.is_pinned) || 0 }
      delete payload.id
      delete payload.script_count
      delete payload.created_at
      delete payload.updated_at
      if (selectedId && selectedId > 0) {
        await api.put(`/api/products/${selectedId}`, payload)
        onNotify('success', 'Đã lưu thông tin sản phẩm.')
      } else {
        const created = await api.post<Product>('/api/products', payload)
        setSelectedId(created.id)
        onNotify('success', 'Đã thêm sản phẩm mới.')
      }
      await onRefreshProducts()
    } catch (e: any) {
      onNotify('error', e.message)
    } finally {
      setSaving(false)
    }
  }

  const handleDeleteProduct = async (pid: number) => {
    if (!confirm('Xóa sản phẩm này cùng toàn bộ kịch bản đi kèm?')) return
    try {
      await api.del(`/api/products/${pid}`)
      setSelectedId(null)
      await onRefreshProducts()
      onNotify('info', 'Đã xóa sản phẩm.')
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  const handleGenerate = async (offline: boolean) => {
    if (!selectedId || selectedId <= 0) return onNotify('warn', 'Hãy lưu sản phẩm trước khi sinh kịch bản.')
    setGenerating(true)
    try {
      const res = await api.post<any>('/api/scripts/generate', {
        product_id: selectedId,
        count: genCount,
        angle: genAngle,
        replace_existing: replaceExisting,
        use_offline_template: offline,
      })
      setScripts(res.scripts || [])
      await onRefreshProducts()
      onNotify('success', res.note || `Đã sinh ${res.total} đoạn kịch bản.`)
    } catch (e: any) {
      onNotify('error', e.message)
    } finally {
      setGenerating(false)
    }
  }

  const handleAddBlock = async () => {
    if (!selectedId || selectedId <= 0 || !newBlockText.trim()) return
    try {
      await api.post('/api/scripts', {
        product_id: selectedId,
        category: newBlockCat,
        title: `Tự thêm ${scripts.length + 1}`,
        content: newBlockText.trim(),
      })
      setNewBlockText('')
      await loadScripts(selectedId)
      await onRefreshProducts()
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  const handleUpdateBlock = async (sid: number, patch: Partial<ScriptBlock>) => {
    try {
      await api.put(`/api/scripts/${sid}`, patch)
      if (selectedId) await loadScripts(selectedId)
    } catch (e: any) {
      onNotify('error', e.message)
    }
  }

  const totalSec = scripts.filter((s) => s.enabled).reduce((a, b) => a + (b.est_seconds || 0), 0)
  const totalChunks = scripts.filter((s) => s.enabled).reduce((a, b) => a + (b.chunk_count || 0), 0)

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 h-full min-h-0">
      {/* Product List */}
      <div className="lg:col-span-3 flex flex-col rounded-2xl bg-studio-panel border border-studio-border overflow-hidden">
        <div className="flex items-center justify-between px-3.5 py-3 border-b border-studio-border">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">Giỏ hàng ({products.length})</h3>
          <button
            onClick={() => setSelectedId(-1)}
            className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 hover:bg-indigo-500 px-2.5 py-1 text-[11px] font-bold text-white"
          >
            <Plus className="w-3.5 h-3.5" /> Thêm
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-2 space-y-1.5">
          {products.map((p) => (
            <div
              key={p.id}
              onClick={() => setSelectedId(p.id)}
              className={`cursor-pointer rounded-xl border p-2.5 transition ${
                selectedId === p.id
                  ? 'bg-indigo-500/15 border-indigo-500/50'
                  : 'bg-studio-card border-studio-border hover:border-studio-borderHover'
              }`}
            >
              <div className="flex items-center justify-between gap-1">
                <span className="text-[10px] font-bold text-indigo-300">MÃ #{p.cart_index}</span>
                {p.is_pinned ? (
                  <span className="inline-flex items-center gap-0.5 rounded bg-rose-500/20 px-1.5 py-0.5 text-[9px] font-bold text-rose-300">
                    <Pin className="w-2.5 h-2.5" /> GHIM
                  </span>
                ) : null}
              </div>
              <p className="mt-1 text-xs font-semibold text-white line-clamp-2">{p.short_name || p.name}</p>
              <div className="mt-1 flex items-center justify-between text-[10px] text-slate-400">
                <span className="font-bold text-emerald-400">{p.sale_price || '—'}</span>
                <span>{p.script_count || 0} đoạn KB</span>
              </div>
            </div>
          ))}
        </div>
        <div className="border-t border-studio-border p-2.5 text-[11px] space-y-1.5 bg-studio-bg/40">
          <label className="inline-flex items-center gap-1.5 text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={Boolean(settings.auto_rotate_products)}
              onChange={(e) => onUpdateSettings({ auto_rotate_products: e.target.checked })}
              className="accent-indigo-500"
            />
            Tự xoay vòng sản phẩm ghim
          </label>
          {settings.auto_rotate_products && (
            <div className="flex items-center gap-1.5">
              <span className="text-slate-400">Mỗi</span>
              <input
                type="number"
                min={1}
                max={120}
                value={settings.auto_rotate_min ?? 15}
                onChange={(e) => onUpdateSettings({ auto_rotate_min: Number(e.target.value) })}
                className="w-16 rounded-lg bg-studio-card border border-studio-border px-2 py-1 text-white text-center"
              />
              <span className="text-slate-400">phút đổi mã tiếp</span>
            </div>
          )}
        </div>
      </div>

      {/* Product Detail + Script Pool */}
      <div className="lg:col-span-9 flex flex-col gap-4 min-h-0 overflow-y-auto pr-1">
        {/* Product Form */}
        <div className="rounded-2xl bg-studio-panel border border-studio-border p-4 space-y-3">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <h2 className="text-sm font-bold text-white">
              {selectedId === -1 ? 'Thêm sản phẩm mới' : 'Mô tả chi tiết sản phẩm (nguồn sinh kịch bản)'}
            </h2>
            <div className="flex items-center gap-2">
              {selectedId && selectedId > 0 && !form.is_pinned && (
                <button
                  onClick={() =>
                    api
                      .post(`/api/products/${selectedId}/pin`)
                      .then(() => {
                        onRefreshProducts()
                        onNotify('success', 'Đã ghim sản phẩm lên phòng live.')
                      })
                      .catch((e) => onNotify('error', e.message))
                  }
                  className="inline-flex items-center gap-1 rounded-lg bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/40 px-3 py-1.5 text-xs font-semibold text-rose-200"
                >
                  <Pin className="w-3.5 h-3.5" /> Ghim lên live
                </button>
              )}
              {selectedId && selectedId > 0 && (
                <button
                  onClick={() => handleDeleteProduct(selectedId)}
                  className="rounded-lg bg-studio-card hover:bg-rose-600/20 border border-studio-border p-1.5 text-slate-400 hover:text-rose-400"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              )}
              <button
                onClick={handleSaveProduct}
                disabled={saving}
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 px-3.5 py-1.5 text-xs font-bold text-white"
              >
                {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />} Lưu sản phẩm
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-4 gap-2.5 text-xs">
            <div className="md:col-span-2">
              <label className="text-[11px] text-slate-400 block mb-1">Tên đầy đủ *</label>
              <input
                value={form.name || ''}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white focus:outline-none focus:border-indigo-500"
              />
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Tên ngắn (trên thẻ OBS)</label>
              <input
                value={form.short_name || ''}
                onChange={(e) => setForm({ ...form, short_name: e.target.value })}
                className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white focus:outline-none focus:border-indigo-500"
              />
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Số giỏ hàng / Badge</label>
              <div className="flex gap-1.5">
                <input
                  type="number"
                  min={1}
                  value={form.cart_index || 1}
                  onChange={(e) => setForm({ ...form, cart_index: e.target.value })}
                  className="w-16 rounded-xl bg-studio-card border border-studio-border px-2.5 py-2 text-white focus:outline-none"
                />
                <input
                  value={form.badge || ''}
                  onChange={(e) => setForm({ ...form, badge: e.target.value })}
                  placeholder="HOT #1"
                  className="flex-1 min-w-0 rounded-xl bg-studio-card border border-studio-border px-2.5 py-2 text-white focus:outline-none"
                />
              </div>
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Giá gốc</label>
              <input
                value={form.original_price || ''}
                onChange={(e) => setForm({ ...form, original_price: e.target.value })}
                placeholder="189.000đ"
                className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white focus:outline-none"
              />
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Giá sale trên live</label>
              <input
                value={form.sale_price || ''}
                onChange={(e) => setForm({ ...form, sale_price: e.target.value })}
                placeholder="119.000đ"
                className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white focus:outline-none"
              />
            </div>
            <div className="md:col-span-2">
              <label className="text-[11px] text-slate-400 block mb-1">Ghi chú voucher / quà tặng</label>
              <input
                value={form.voucher_note || ''}
                onChange={(e) => setForm({ ...form, voucher_note: e.target.value })}
                className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white focus:outline-none"
              />
            </div>
            <div className="md:col-span-2">
              <label className="text-[11px] text-slate-400 block mb-1">Điểm nổi bật (USP)</label>
              <textarea
                rows={2}
                value={form.usp || ''}
                onChange={(e) => setForm({ ...form, usp: e.target.value })}
                className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white focus:outline-none focus:border-indigo-500"
              />
            </div>
            <div className="md:col-span-2">
              <label className="text-[11px] text-slate-400 block mb-1">Thông số / Thành phần / Quy cách</label>
              <textarea
                rows={2}
                value={form.specs || ''}
                onChange={(e) => setForm({ ...form, specs: e.target.value })}
                className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white focus:outline-none focus:border-indigo-500"
              />
            </div>
            <div className="md:col-span-4">
              <label className="text-[11px] text-slate-400 block mb-1">Mô tả chi tiết sản phẩm</label>
              <textarea
                rows={3}
                value={form.description || ''}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
                className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white focus:outline-none focus:border-indigo-500"
              />
            </div>
            <div className="md:col-span-2">
              <label className="text-[11px] text-slate-400 block mb-1">Chính sách giao hàng</label>
              <input
                value={form.shipping_policy || ''}
                onChange={(e) => setForm({ ...form, shipping_policy: e.target.value })}
                className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white focus:outline-none"
              />
            </div>
            <div className="md:col-span-2">
              <label className="text-[11px] text-slate-400 block mb-1">Chính sách đổi trả / bảo hành</label>
              <input
                value={form.return_policy || ''}
                onChange={(e) => setForm({ ...form, return_policy: e.target.value })}
                className="w-full rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-white focus:outline-none"
              />
            </div>
          </div>
        </div>

        {/* Rolling Script Pool */}
        <div className="rounded-2xl bg-studio-panel border border-studio-border p-4 space-y-3">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <div>
              <h2 className="text-sm font-bold text-white">
                Rolling Script Pool — {scripts.length} đoạn ({totalChunks} câu ngắn • ~{Math.round(totalSec / 60)} phút/vòng)
              </h2>
              <p className="text-[11px] text-slate-400">
                Mỗi đoạn tự động tách thành các câu 3–6 giây để chèn comment mượt mà, không bị chờ lâu.
              </p>
            </div>
            <label className="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={Boolean(settings.auto_paraphrase)}
                onChange={(e) => onUpdateSettings({ auto_paraphrase: e.target.checked })}
                className="rounded accent-indigo-500"
              />
              Tự viết lại (paraphrase) khi hết vòng
            </label>
          </div>

          {/* Generator bar */}
          <div className="flex flex-wrap items-center gap-2 rounded-xl bg-studio-card border border-studio-border p-2.5 text-xs">
            <select
              value={genAngle}
              onChange={(e) => setGenAngle(e.target.value)}
              className="rounded-lg bg-studio-bg border border-studio-border px-2.5 py-1.5 text-slate-100"
            >
              {ANGLES.map((a) => (
                <option key={a} value={a}>
                  Góc độ: {a}
                </option>
              ))}
            </select>
            <select
              value={genCount}
              onChange={(e) => setGenCount(Number(e.target.value))}
              className="rounded-lg bg-studio-bg border border-studio-border px-2.5 py-1.5 text-slate-100"
            >
              {[8, 12, 16, 24, 40].map((n) => (
                <option key={n} value={n}>
                  {n} đoạn (~{Math.round(n * 0.35)} phút)
                </option>
              ))}
            </select>
            <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-300 px-1">
              <input
                type="checkbox"
                checked={replaceExisting}
                onChange={(e) => setReplaceExisting(e.target.checked)}
                className="accent-indigo-500"
              />
              Thay thế cũ
            </label>
            <div className="flex-1" />
            <label className="cursor-pointer inline-flex items-center gap-1 rounded-lg bg-studio-elevated hover:bg-slate-700 border border-studio-border px-2.5 py-1.5 font-semibold text-amber-200" title="Tải file giọng thu âm thật (.wav/.mp3) để gắn xen kẽ vào kịch bản">
              <Upload className="w-3.5 h-3.5" /> Tải thu âm thật
              <input type="file" accept="audio/*" className="hidden" onChange={(e) => uploadAudioScript(e.target.files?.[0])} />
            </label>
            <button
              onClick={() => handleGenerate(true)}
              disabled={generating}
              className="inline-flex items-center gap-1.5 rounded-lg bg-studio-elevated hover:bg-slate-700 border border-studio-border px-3 py-1.5 font-semibold text-slate-200 disabled:opacity-50"
            >
              <Wand2 className="w-3.5 h-3.5 text-emerald-400" /> Sinh mẫu offline (0đ)
            </button>
            <button
              onClick={() => handleGenerate(false)}
              disabled={generating}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 px-3.5 py-1.5 font-bold text-white disabled:opacity-50"
            >
              {generating ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
              Sinh bằng AI
            </button>
          </div>

          {/* Script blocks */}
          <div className="space-y-2 max-h-[380px] overflow-y-auto pr-1">
            {scripts.map((b, idx) => (
              <div
                key={b.id}
                className={`rounded-xl border p-2.5 transition ${
                  b.enabled ? 'bg-studio-card border-studio-border' : 'bg-studio-bg/40 border-studio-border/40 opacity-55'
                }`}
              >
                <div className="flex items-center justify-between gap-2 mb-1.5">
                  <div className="flex items-center gap-2 text-[11px]">
                    <span className="font-mono text-slate-500">#{idx + 1}</span>
                    <span className="rounded bg-indigo-500/15 border border-indigo-500/30 px-1.5 py-0.5 font-semibold text-indigo-300">
                      {b.category}
                    </span>
                    <span className="font-medium text-slate-200">{b.title}</span>
                    <span className="text-slate-500">
                      {b.chunk_count || 1} câu • ~{b.est_seconds || 10}s
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <div className="inline-flex items-center gap-1" title="Phát bằng TTS hay file thu âm người thật">
                      <Mic className={`w-3 h-3 ${b.audio_file ? 'text-amber-300' : 'text-slate-500'}`} />
                      <select
                        value={b.audio_file || ''}
                        onChange={(e) => handleUpdateBlock(b.id, { audio_file: e.target.value })}
                        className="max-w-[140px] rounded-md bg-studio-bg border border-studio-border px-1.5 py-0.5 text-[10px] text-slate-200"
                      >
                        <option value="">Đọc bằng TTS</option>
                        {audioScripts.map((a) => (
                          <option key={a.filename} value={a.filename}>
                            {a.filename}
                          </option>
                        ))}
                      </select>
                    </div>
                    <input
                      type="checkbox"
                      checked={Boolean(b.enabled)}
                      onChange={(e) => handleUpdateBlock(b.id, { enabled: e.target.checked ? 1 : 0 })}
                      className="accent-emerald-500"
                      title="Bật/tắt đoạn này"
                    />
                    <button
                      onClick={() => api.del(`/api/scripts/${b.id}`).then(() => { if (selectedId) loadScripts(selectedId) })}
                      className="text-slate-500 hover:text-rose-400"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
                <textarea
                  rows={2}
                  defaultValue={b.content}
                  onBlur={(e) => {
                    if (e.target.value.trim() !== b.content) {
                      handleUpdateBlock(b.id, { content: e.target.value.trim() })
                    }
                  }}
                  className="w-full rounded-lg bg-studio-bg/70 border border-studio-border/70 px-2.5 py-1.5 text-xs text-slate-200 focus:outline-none focus:border-indigo-500 leading-relaxed"
                />
              </div>
            ))}
          </div>

          {/* Add manual block */}
          <div className="flex gap-2 pt-1">
            <select
              value={newBlockCat}
              onChange={(e) => setNewBlockCat(e.target.value)}
              className="w-32 rounded-xl bg-studio-card border border-studio-border px-2.5 py-2 text-xs text-slate-100"
            >
              {['Giới thiệu', 'Điểm nổi bật', 'Giá & Voucher', 'Kéo tương tác', 'Chốt đơn CTA'].map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
            <input
              value={newBlockText}
              onChange={(e) => setNewBlockText(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleAddBlock()}
              placeholder="Thêm nhanh 1 đoạn kịch bản thủ công..."
              className="flex-1 rounded-xl bg-studio-card border border-studio-border px-3 py-2 text-xs text-white focus:outline-none focus:border-indigo-500"
            />
            <button
              onClick={handleAddBlock}
              className="inline-flex items-center gap-1 rounded-xl bg-studio-elevated hover:bg-indigo-600 border border-studio-border px-3 py-2 text-xs font-bold transition"
            >
              <Plus className="w-3.5 h-3.5" /> Thêm đoạn
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

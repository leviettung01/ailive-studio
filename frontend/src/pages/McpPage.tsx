import { useState } from 'react'
import { Plug, Loader2 } from 'lucide-react'

type Tool = {name: string; description: string; schema: Record<string, unknown>}
type Server = {name: string; tools: Tool[]; partial: boolean}
const local = 'http://127.0.0.1:8765/mcp/'
const field = 'w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2.5 text-sm text-white focus:outline-none focus:ring-2 focus:ring-indigo-400'
const primary = 'rounded-lg bg-indigo-600 hover:bg-indigo-500 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50'

export function McpPage() {
  const [url, setUrl] = useState(local)
  const [token, setToken] = useState('')
  const [server, setServer] = useState<Server>()
  const [tool, setTool] = useState<Tool>()
  const [args, setArgs] = useState('{}')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState('')
  const [query, setQuery] = useState('')

  function reset() {
    setServer(undefined); setTool(undefined); setResult(''); setError(''); setQuery(''); setArgs('{}')
  }
  async function request(run: boolean) {
    setError(''); setResult(''); setBusy(true)
    try {
      const data = run ? JSON.parse(args) : {}
      if (!data || typeof data !== 'object' || Array.isArray(data)) throw Error('Tham số phải là một đối tượng JSON.')
      if (run && url !== local && !window.confirm('Chạy ' + tool?.name + ' trên ' + new URL(url).host + '? Công cụ có thể thay đổi dữ liệu bên ngoài.')) return
      const res = await fetch('/api/mcp/connect', {
        method: 'POST', headers: {'Content-Type':'application/json','X-Studio-Client':'1'},
        body: JSON.stringify({url:url.trim(), token, tool:run ? tool?.name : '', arguments:data})
      })
      const body = await res.json()
      if (!res.ok) throw Error(typeof body.detail === 'string' ? body.detail : 'Kiểm tra lại địa chỉ và tham số.')
      if (run) {
        if (body.error) setError(body.result)
        else setResult(body.result)
      } else { setServer(body); setTool(body.tools[0]) }
    } catch (e) {
      setError(e instanceof SyntaxError ? 'JSON chưa hợp lệ. Kiểm tra dấu ngoặc và dấu nháy.' : (e as Error).message)
    } finally { setBusy(false) }
  }
  return <div className="mx-auto max-w-4xl space-y-5 py-4 text-slate-300 text-sm">
    <div><h2 className="text-2xl font-bold text-white">Kết nối MCP</h2>
    <p className="mt-2">Tra cứu dữ liệu bằng công cụ MCP. MC chỉ nói theo kịch bản và bình luận, không tự đọc kết quả ở đây.</p></div>
    <section className="rounded-2xl border border-studio-border bg-studio-panel p-5 space-y-4">
      <div className="flex items-center gap-2 font-semibold text-white"><Plug size={18}/>Máy chủ · Streamable HTTP</div>
      {server ? <div className="flex flex-wrap gap-3 items-center justify-between">
        <div><strong className="text-emerald-300">{server.name} · {server.tools.length} công cụ{server.partial ? ' (danh sách rút gọn)' : ''}</strong>
        <p className="mt-1 text-xs">{new URL(url).host} · Kết nối lại mỗi lần gọi</p></div>
        <button className="rounded-lg border border-studio-border px-3 py-2" disabled={busy} onClick={()=>{reset();setToken('')}}>Ngắt kết nối</button>
      </div> : <>
        <label className="block space-y-2"><span>Địa chỉ máy chủ</span>
          <input className={field} value={url} disabled={busy} onChange={e=>{setUrl(e.target.value);setToken('');setError('')}} /></label>
        {url !== local && <label className="block space-y-2"><span>Bearer token · nếu cần</span>
          <input type="password" autoComplete="off" disabled={busy} className={field} value={token} onChange={e=>setToken(e.target.value)} />
          <span className="block text-xs text-slate-400">Chỉ giữ token trong bộ nhớ của tab. Chỉ kết nối máy chủ bạn tin cậy.</span></label>}
        <div className="flex gap-4 items-center flex-wrap"><button className={primary} disabled={!url.trim() || busy} onClick={()=>request(false)}>Kết nối</button>
          {url !== local ? <button disabled={busy} onClick={()=>{reset();setUrl(local);setToken('')}}>Dùng máy chủ Studio</button> :
          <span className="text-xs">Thử ngay với 2 công cụ chỉ đọc trên máy này.</span>}</div>
      </>}
    </section>
    {busy && <div role="status" className="flex gap-2"><Loader2 className="animate-spin" size={16}/>Đang gửi yêu cầu…</div>}
    {error && <div role="alert" className="rounded-lg bg-red-950 p-3 text-red-200 break-words">{error}</div>}
    {server && <section className="grid md:grid-cols-[220px_1fr] gap-4">
      <div className="space-y-2 max-h-96 overflow-y-auto">
        <input aria-label="Tìm công cụ" className={field} placeholder="Tìm công cụ" value={query} onChange={e=>setQuery(e.target.value)}/>
        {server.tools.filter(t=>t.name.toLowerCase().includes(query.toLowerCase())).map(t=>
          <button key={t.name} disabled={busy} className={'block w-full break-all text-left rounded-lg px-3 py-3 '+(tool===t?'bg-indigo-500/20 text-indigo-200':'hover:bg-studio-card')} onClick={()=>{setTool(t);setArgs('{}');setResult('');setError('')}}>{t.name}</button>)}
      </div>
      {tool ? <div className="min-w-0 rounded-2xl border border-studio-border bg-studio-panel p-5 space-y-4">
        <h3 className="font-semibold text-white break-all">{tool.name}</h3><p className="break-words">{tool.description}</p>
        {url!==local && <><details><summary className="cursor-pointer">Định dạng tham số</summary><pre className="overflow-auto text-xs py-3">{JSON.stringify(tool.schema,null,2)}</pre></details>
          <label className="block">Tham số JSON<textarea disabled={busy} className={field+' mt-2 font-mono'} rows={4} value={args} onChange={e=>setArgs(e.target.value)}/></label></>}
        <button className={primary} disabled={busy} onClick={()=>request(true)}>Chạy công cụ</button>
        {result && <pre className="whitespace-pre-wrap break-words rounded-lg bg-studio-bg p-4 text-sm text-emerald-200">{result}</pre>}
      </div> : <p>Máy chủ chưa cung cấp công cụ.</p>}
    </section>}
  </div>
}

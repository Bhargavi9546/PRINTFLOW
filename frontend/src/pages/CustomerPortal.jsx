import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  Send, Bot, User, CheckCircle2, Circle, FileUp, PackageSearch, Sparkles, AlertTriangle, CalendarClock,
  Boxes, Receipt, RotateCcw, ShieldCheck, LayoutDashboard, Store, Bell,
} from 'lucide-react'
import { api, inr, fmtDate, fmtTime } from '../api'
import { Badge, Button, Card, CardHeader, ErrorBox, Logo, Spinner } from '../components/ui'
import { ArtworkReport, TrackingTimeline } from '../components/orderParts'

const FIELD_LABELS = { product: 'Product', quantity: 'Quantity', size: 'Size', paper_gsm: 'Paper', color: 'Colour',
  sides: 'Sides', finishing: 'Finishing', folding: 'Folding', design: 'Design', deadline: 'Deadline' }
const DEFAULT_SLUG = 'sri-lakshmi-printers'
let SLUG = DEFAULT_SLUG
export function setSlug(x) { SLUG = x || DEFAULT_SLUG }
export const store = { get: () => JSON.parse(localStorage.getItem('pf_enquiry_' + SLUG) || 'null'), set: (v) => v ? localStorage.setItem('pf_enquiry_' + SLUG, JSON.stringify(v)) : localStorage.removeItem('pf_enquiry_' + SLUG) }

export default function CustomerPortal() {
  const { slug } = useParams()
  SLUG = slug || DEFAULT_SLUG
  const [tab, setTab] = useState('order')
  const [biz, setBiz] = useState(null)
  useEffect(() => { api(`/api/public/business/${SLUG}`).then(setBiz).catch((e) => setBiz({ error: e.status === 404 ? 'This print shop link is not valid.' : 'Cannot reach the PrintFlow server. Start the backend (see README) and refresh.' })) }, [slug])
  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3">
          <Logo />
          <nav className="flex items-center gap-1 rounded-lg bg-slate-100 p-1 text-sm">
            {[['order', 'New Order', Sparkles], ['track', 'Track Order', PackageSearch]].map(([k, l, I]) => (
              <button key={k} onClick={() => setTab(k)} className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 font-medium transition ${tab === k ? 'bg-white text-indigo-700 shadow-sm' : 'text-slate-600 hover:text-slate-900'}`}>
                <I className="h-4 w-4" />{l}</button>))}
          </nav>
          <div className="flex items-center gap-3">
            {biz?.label && <ModeBadge mode={biz.mode} label={biz.label} />}
            <Link to="/owner" className="hidden items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-indigo-700 sm:flex"><LayoutDashboard className="h-4 w-4" />Owner dashboard</Link>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-6">
        {biz?.error && <ErrorBox error={biz.error} />}
        {tab === 'order' ? <OrderFlow key={SLUG} biz={biz} /> : <TrackOrder />}
      </main>
    </div>
  )
}

export function ModeBadge({ mode, label }) {
  return <span title={mode === 'demo' ? 'Replies come from deterministic rules, not an LLM' : 'Replies use the configured LLM'}
    className={`hidden items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium md:inline-flex ${mode === 'ai' ? 'bg-violet-50 text-violet-700' : 'bg-amber-50 text-amber-700'}`}>
    <span className={`h-1.5 w-1.5 rounded-full ${mode === 'ai' ? 'bg-violet-500' : 'bg-amber-500'}`} />{label}</span>
}

function StartForm({ onStarted, biz, channel = 'web_chat' }) {
  const [f, setF] = useState({ name: '', contact: '', product: '' })
  const [err, setErr] = useState(null), [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setErr(null)
    try {
      const r = await api('/api/public/enquiries', { method: 'POST', body: { business_slug: SLUG, name: f.name, contact: f.contact, channel } })
      store.set({ ref: r.enquiry_ref, token: r.token }); onStarted(r, f.product)
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <div className="mx-auto grid max-w-5xl items-center gap-10 py-6 lg:grid-cols-2">
      <div>
        <span className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700"><Store className="h-3.5 w-3.5" />{biz?.name || 'Print shop'}</span>
        <h1 className="mt-4 text-3xl font-semibold tracking-tight text-slate-900 sm:text-4xl">Order your printing in a quick chat.</h1>
        <p className="mt-3 text-slate-600">Describe what you need in your own words. Our AI order assistant asks only what's missing, gives you an itemised quotation from the shop's real price list, and checks stock and production time before the owner confirms.</p>
        <ul className="mt-6 space-y-2.5 text-sm text-slate-700">
          {['Instant itemised quotation', 'Stock & delivery-date check', 'Owner approves every order', 'Live order tracking'].map(t =>
            <li key={t} className="flex items-center gap-2"><CheckCircle2 className="h-4 w-4 text-emerald-500" />{t}</li>)}
        </ul>
      </div>
      <Card className="p-6">
        <h2 className="text-lg font-semibold">Start a new order</h2>
        <p className="mb-5 text-sm text-slate-500">We only use your contact to send updates about this order.</p>
        <form onSubmit={submit} className="space-y-4">
          <div><label className="label">Your name</label><input className="input" required minLength={2} value={f.name} onChange={e => setF({ ...f, name: e.target.value })} placeholder="e.g. Ravi Kumar" /></div>
          <div><label className="label">Phone or email</label><input className="input" required value={f.contact} onChange={e => setF({ ...f, contact: e.target.value })} placeholder="e.g. 9876543210" /></div>
          <div><label className="label">What would you like to print? (optional)</label>
            <div className="flex flex-wrap gap-2">
              {(biz?.products || []).map(p => <button type="button" key={p.name} onClick={() => setF({ ...f, product: f.product === p.name ? '' : p.name })}
                className={`rounded-lg border px-3 py-1.5 text-sm transition ${f.product === p.name ? 'border-indigo-500 bg-indigo-50 text-indigo-700' : 'border-slate-300 text-slate-600 hover:border-slate-400'}`}>{p.name}</button>)}
            </div></div>
          <ErrorBox error={err} />
          <Button className="w-full" loading={busy}>Start chatting</Button>
        </form>
      </Card>
    </div>
  )
}

export function quickReplies(order, biz) {
  const f = order?.pending_field
  const prod = biz?.products?.find(p => p.name === order?.spec?.product)
  if (order?.status === 'Awaiting Customer Confirmation') return ['Confirm', 'Change quantity to 1000', 'Make it 350 GSM']
  if (!f) return []
  if (f === 'deadline') return ['Tomorrow', 'In 3 days', 'Next week']
  if (f === 'design') return ['I have my own design file', 'I need design service']
  if (f === 'quantity') return ['250', '500', '1000']
  const opts = prod?.options?.[f] || []
  return opts.map(o => f === 'paper_gsm' ? `${o} GSM` : String(o))
}

export function OrderFlow({ biz, channel, onReset, compact }) {
  const [session, setSession] = useState(store.get())
  const [order, setOrder] = useState(null)
  const [loading, setLoading] = useState(!!session)
  const [input, setInput] = useState(''), [sending, setSending] = useState(false), [err, setErr] = useState(null)
  const [scenario, setScenario] = useState(null)
  const endRef = useRef(null)

  useEffect(() => {
    if (!session) return
    api(`/api/public/enquiries/${session.ref}?token=${session.token}`).then(setOrder)
      .catch(() => { store.set(null); setSession(null) }).finally(() => setLoading(false))
  }, [session])
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [order?.messages?.length, sending])
  // refresh while waiting for the owner so status changes appear
  useEffect(() => {
    if (!session || !order || ['Collecting Requirements', 'New Enquiry', 'Awaiting Customer Confirmation'].includes(order.status)) return
    const t = setInterval(() => api(`/api/public/enquiries/${session.ref}?token=${session.token}`).then(setOrder).catch(() => {}), 8000)
    return () => clearInterval(t)
  }, [session, order?.status])

  const send = async (text) => {
    const msg = (text ?? input).trim(); if (!msg || sending) return
    setSending(true); setErr(null); setInput('')
    setOrder(o => ({ ...o, messages: [...o.messages, { role: 'customer', content: msg, at: new Date().toISOString() }] }))
    try { const r = await api(`/api/public/enquiries/${session.ref}/messages`, { method: 'POST', body: { token: session.token, message: msg } }); setOrder(r.order) }
    catch (e) { setErr(e.message) } finally { setSending(false) }
  }
  const confirm = async () => {
    setSending(true); setErr(null)
    try { setOrder(await api(`/api/public/enquiries/${session.ref}/confirm`, { method: 'POST', body: { token: session.token } })) }
    catch (e) { setErr(e.message) } finally { setSending(false) }
  }
  const reset = () => { store.set(null); setSession(null); setOrder(null); setScenario(null); onReset?.() }

  if (!session) return <StartForm biz={biz} channel={channel} onStarted={(r, product) => { setSession(store.get()); setOrder(r.order); if (product) setInput(`I need ${product.toLowerCase()}`) }} />
  if (loading || !order) return <Spinner />

  const scenarioNext = scenario ? scenario.messages.find((m, i) => i >= scenario.step) : null
  return (
    <div className="grid gap-5 lg:grid-cols-[1fr_380px]">
      <Card className="flex h-[calc(100vh-130px)] min-h-[520px] flex-col">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-full bg-gradient-to-br from-indigo-500 to-violet-600 text-white"><Bot className="h-5 w-5" /></div>
            <div><p className="text-sm font-semibold">Order Assistant</p><p className="text-xs text-slate-500">Ref {order.enquiry_ref}{order.order_code && <> · Order <b>{order.order_code}</b></>}</p></div>
          </div>
          <div className="flex items-center gap-2"><Badge>{order.status}</Badge>
            <Button variant="ghost" size="sm" onClick={reset} title="Start a new order"><RotateCcw className="h-4 w-4" />New</Button></div>
        </div>
        <div className="flex-1 space-y-4 overflow-y-auto px-5 py-5">
          {order.messages.map((m, i) => <Message key={i} m={m} />)}
          {sending && <div className="flex items-center gap-2 text-xs text-slate-500"><Bot className="h-4 w-4" />Agents are working…<span className="flex gap-1">{[0, 1, 2].map(i => <span key={i} className="h-1.5 w-1.5 animate-bounce rounded-full bg-indigo-400" style={{ animationDelay: `${i * 120}ms` }} />)}</span></div>}
          <div ref={endRef} />
        </div>
        <div className="border-t border-slate-100 p-3">
          <ErrorBox error={err} />
          {scenarioNext && <div className="mb-2 flex items-center justify-between gap-2 rounded-lg bg-indigo-50 px-3 py-2 text-xs text-indigo-800">
            <span>Demo script — next: <b>“{scenarioNext}”</b></span>
            <Button size="sm" onClick={() => { const s = scenario.step; setScenario({ ...scenario, step: s + 1 }); scenarioNext === 'confirm' && order.status === 'Awaiting Customer Confirmation' ? confirm() : send(scenarioNext) }}>Send</Button></div>}
          <div className="mb-2 flex flex-wrap gap-1.5">
            {quickReplies(order, biz).map(q => <button key={q} onClick={() => q === 'Confirm' ? confirm() : send(q)} disabled={sending}
              className="rounded-full border border-slate-200 bg-white px-3 py-1 text-xs text-slate-700 transition hover:border-indigo-300 hover:text-indigo-700">{q}</button>)}
          </div>
          <form onSubmit={e => { e.preventDefault(); send() }} className="flex gap-2">
            <input className="input" value={input} onChange={e => setInput(e.target.value)} placeholder="Type your message… e.g. 500 visiting cards by tomorrow" maxLength={1000} />
            <Button disabled={!input.trim()} loading={sending}><Send className="h-4 w-4" /></Button>
          </form>
        </div>
      </Card>

      <div className="space-y-4 lg:h-[calc(100vh-130px)] lg:overflow-y-auto lg:pr-1">
        {order.messages.length <= 1 && biz?.scenarios && <Card>
          <CardHeader title="Try a demo scenario" subtitle="Click to load a scripted conversation" icon={Sparkles} />
          <div className="space-y-2 p-4">{biz.scenarios.map(s => <button key={s.title} onClick={() => setScenario({ ...s, step: 0 })}
            className={`w-full rounded-lg border px-3 py-2 text-left text-sm transition hover:border-indigo-300 ${scenario?.title === s.title ? 'border-indigo-400 bg-indigo-50' : 'border-slate-200'}`}>{s.title}</button>)}</div>
        </Card>}
        <SummaryCard order={order} />
        {order.quotation && <QuoteCard order={order} onConfirm={confirm} busy={sending} />}
        {order.spec?.design === 'Customer File' && <UploadCard session={session} order={order} onDone={setOrder} />}
        {order.notifications?.length > 0 && <Card><CardHeader title="Updates" icon={Bell} />
          <ul className="divide-y divide-slate-100">{order.notifications.slice(0, 6).map((n, i) => <li key={i} className="px-5 py-2.5 text-sm"><p>{n.message}</p><p className="text-xs text-slate-400">{fmtTime(n.at)}</p></li>)}</ul></Card>}
      </div>
    </div>
  )
}

export function Message({ m }) {
  const mine = m.role === 'customer'
  const owner = m.role === 'owner'
  return (
    <div className={`fade-in flex gap-2.5 ${mine ? 'flex-row-reverse' : ''}`}>
      <div className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full ${mine ? 'bg-slate-200 text-slate-600' : owner ? 'bg-emerald-100 text-emerald-700' : 'bg-indigo-100 text-indigo-600'}`}>
        {mine ? <User className="h-4 w-4" /> : owner ? <Store className="h-4 w-4" /> : <Bot className="h-4 w-4" />}</div>
      <div className={`max-w-[78%] ${mine ? 'text-right' : ''}`}>
        <div className={`inline-block whitespace-pre-wrap rounded-2xl px-3.5 py-2 text-left text-sm ${mine ? 'rounded-tr-sm bg-indigo-600 text-white' : owner ? 'rounded-tl-sm border border-emerald-200 bg-emerald-50' : 'rounded-tl-sm bg-slate-100 text-slate-800'}`}>{m.content}</div>
        {!mine && m.source && m.source !== 'customer' && <p className="mt-0.5 text-[10px] text-slate-400">{owner ? 'Shop owner' : m.source === 'llm' ? 'AI-generated (LLM)' : m.source === 'demo' ? 'Rule-based reply (Demo Mode)' : 'System'}</p>}
      </div>
    </div>
  )
}

export function SummaryCard({ order }) {
  const spec = order.spec || {}
  const required = ['product', ...(Object.keys(FIELD_LABELS).filter(k => k !== 'product' && (order.missing_fields.includes(k) || spec[k] != null)))]
  const show = (k, v) => k === 'paper_gsm' ? `${v} GSM` : k === 'quantity' ? Number(v).toLocaleString('en-IN') : String(v)
  return (
    <Card>
      <CardHeader title="Live order summary" subtitle={order.missing_fields.length ? `${order.missing_fields.length} detail(s) still needed` : 'All details collected'} icon={Receipt} />
      <ul className="divide-y divide-slate-100">
        {required.map(k => (
          <li key={k} className="flex items-center justify-between px-5 py-2 text-sm">
            <span className="flex items-center gap-2 text-slate-500">{spec[k] != null ? <CheckCircle2 className="h-4 w-4 text-emerald-500" /> : <Circle className="h-4 w-4 text-slate-300" />}{FIELD_LABELS[k]}</span>
            <span className={`font-medium ${spec[k] == null ? 'text-slate-400' : ''}`}>{spec[k] != null ? show(k, spec[k]) : order.pending_field === k ? 'Asking…' : 'Needed'}</span>
          </li>))}
      </ul>
    </Card>
  )
}

export function QuoteCard({ order, onConfirm, busy }) {
  const q = order.quotation, f = order.feasibility || {}
  const inv = f.inventory, sch = f.schedule
  return (
    <Card className="fade-in">
      <CardHeader title={order.order_code ? `Final quotation v${q.version}` : `Estimated quotation v${q.version}`}
        subtitle={order.order_code ? 'Approved by the shop' : 'From the shop\'s price list · final after shop approval'} icon={Receipt} action={<Badge>{q.status}</Badge>} />
      <div className="px-5 py-3">
        <table className="w-full text-sm"><tbody>
          {q.line_items.map((l, i) => <tr key={i}><td className="py-1 pr-2 text-slate-600">{l.label}<span className="block text-[11px] text-slate-400">{l.basis}</span></td><td className={`py-1 text-right ${l.amount < 0 ? 'text-emerald-600' : ''}`}>{inr(l.amount)}</td></tr>)}
          <tr className="border-t border-slate-100"><td className="pt-2 text-slate-600">Subtotal</td><td className="pt-2 text-right">{inr(q.subtotal)}</td></tr>
          <tr><td className="text-slate-600">GST ({q.tax_percent}%)</td><td className="text-right">{inr(q.tax_amount)}</td></tr>
          <tr className="text-base font-semibold"><td className="pt-2">Total</td><td className="pt-2 text-right text-indigo-700">{inr(q.total)}</td></tr>
        </tbody></table>
      </div>
      {sch && <div className="space-y-2 border-t border-slate-100 px-5 py-3 text-sm">
        <Row icon={CalendarClock} label="Requested by" value={fmtDate(sch.requested_deadline)} />
        <Row icon={CalendarClock} label={order.approved_deadline ? 'Confirmed date' : 'Estimated completion'} value={fmtDate(order.approved_deadline || sch.estimated_completion)} />
        <Row icon={Boxes} label="Materials" value={inv?.sufficient ? 'In stock' : 'Restock needed'} bad={!inv?.sufficient} />
        {sch.deadline_conflict && <div className="flex gap-2 rounded-lg bg-amber-50 p-2.5 text-xs text-amber-800"><AlertTriangle className="h-4 w-4 shrink-0" />Your requested date isn't achievable with current workload. Earliest estimate: {fmtDate(sch.suggested_date)}.</div>}
        {!inv?.sufficient && <div className="flex gap-2 rounded-lg bg-amber-50 p-2.5 text-xs text-amber-800"><AlertTriangle className="h-4 w-4 shrink-0" />Short on: {inv.shortages.map(s => s.label).join(', ')}. The shop must restock first.</div>}
        <p className="flex items-center gap-1.5 text-[11px] text-slate-400"><ShieldCheck className="h-3.5 w-3.5" />Dates are estimates until the shop owner approves.</p>
      </div>}
      {order.status === 'Awaiting Customer Confirmation' && <div className="border-t border-slate-100 p-4">
        <Button className="w-full" onClick={onConfirm} loading={busy}>Confirm quotation</Button>
        <p className="mt-2 text-center text-xs text-slate-500">Want changes? Just tell the assistant, e.g. “make it 1000 cards”.</p></div>}
      {order.status === 'Awaiting Owner Approval' && <p className="border-t border-slate-100 bg-violet-50 px-5 py-3 text-sm text-violet-800">Sent to the shop owner for approval.</p>}
    </Card>
  )
}
const Row = ({ icon: I, label, value, bad }) => <div className="flex items-center justify-between"><span className="flex items-center gap-2 text-slate-500"><I className="h-4 w-4" />{label}</span><span className={`font-medium ${bad ? 'text-amber-700' : ''}`}>{value}</span></div>

function UploadCard({ session, order, onDone }) {
  const [busy, setBusy] = useState(false), [err, setErr] = useState(null)
  const upload = async (file) => {
    if (!file) return
    setBusy(true); setErr(null)
    const form = new FormData(); form.append('token', session.token); form.append('file', file)
    try { const r = await api(`/api/public/enquiries/${session.ref}/files`, { method: 'POST', form }); onDone(r.order) }
    catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <Card>
      <CardHeader title="Design file" subtitle="PDF, JPG or PNG · max 15 MB" icon={FileUp} />
      <div className="space-y-3 p-4">
        <label className={`flex cursor-pointer flex-col items-center rounded-lg border-2 border-dashed border-slate-300 px-4 py-5 text-center text-sm text-slate-500 transition hover:border-indigo-400 ${busy ? 'opacity-50' : ''}`}>
          <FileUp className="mb-1 h-5 w-5" />{busy ? 'Inspecting…' : 'Click to upload your design'}
          <input type="file" className="hidden" accept=".pdf,.png,.jpg,.jpeg" disabled={busy} onChange={e => upload(e.target.files[0])} /></label>
        <ErrorBox error={err} />
        {order.files?.map(f => <FileReport key={f.id} f={f} />)}
      </div>
    </Card>
  )
}

export function FileReport({ f, actions }) {
  return <ArtworkReport f={f} actions={actions} />
}

export function TrackOrder({ initialCode = '' }) {
  const [code, setCode] = useState(initialCode), [phone, setPhone] = useState(''), [data, setData] = useState(null), [err, setErr] = useState(null), [busy, setBusy] = useState(false)
  const go = async (e) => {
    e?.preventDefault(); setBusy(true); setErr(null)
    try { setData(await api(`/api/public/track/${encodeURIComponent(code.trim())}?phone=${encodeURIComponent(phone.trim())}`)) } catch (e) { setErr(e.message); setData(null) } finally { setBusy(false) }
  }
  return (
    <div className="mx-auto max-w-2xl">
      <Card className="p-6">
        <h2 className="text-lg font-semibold">Track your order</h2>
        <p className="mb-4 text-sm text-slate-500">For your privacy, enter your order or request ID <b>and</b> the mobile number you used. (Sample: <button type="button" className="text-indigo-600 underline" onClick={() => { setCode('PF-DEMO-1009'); setPhone('9876543210') }}>PF-DEMO-1009 / 9876543210</button>)</p>
        <form onSubmit={go} className="grid gap-2 sm:grid-cols-[1fr_1fr_auto]"><input className="input" value={code} onChange={e => setCode(e.target.value)} placeholder="PF-2026-… or ENQ-…" required />
          <input className="input" inputMode="tel" value={phone} onChange={e => setPhone(e.target.value)} placeholder="Mobile number" required minLength={10} /><Button loading={busy}>Track</Button></form>
        <div className="mt-3"><ErrorBox error={err} /></div>
      </Card>
      {data && <Card className="fade-in mt-4 p-6">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div><p className="text-xs text-slate-500">{data.shop?.name}</p><p className="text-lg font-semibold">{data.code}</p><p className="text-sm text-slate-600">{data.quantity?.toLocaleString('en-IN')} {data.product} · for {data.customer_first_name}</p>
            {data.quotation && <p className="mt-1 text-sm">{data.quotation.final ? 'Final price' : 'Estimated price'}: <b>{inr(data.quotation.total)}</b>{!data.quotation.final && <span className="text-xs text-slate-500"> (final after shop approval)</span>}</p>}</div>
          <Badge>{data.status}</Badge></div>
        <div className="mt-4 h-2 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-violet-500 transition-all" style={{ width: `${data.progress}%` }} /></div>
        <div className="mt-4 grid grid-cols-3 gap-3 text-sm">
          <div><p className="text-xs text-slate-500">Requested</p><p className="font-medium">{fmtDate(data.requested_deadline)}</p></div>
          <div><p className="text-xs text-slate-500">Estimated</p><p className="font-medium">{fmtDate(data.estimated_deadline)}</p></div>
          <div><p className="text-xs text-slate-500">Confirmed by shop</p><p className="font-medium">{fmtDate(data.approved_deadline)}</p></div>
        </div>
        <h3 className="mt-6 mb-3 text-sm font-semibold">Progress</h3>
        <TrackingTimeline t={data.tracking} />
      </Card>}
    </div>
  )
}

import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Send, Bot, ArrowLeft, Plus, FileUp, MessageSquare, Store, ShieldCheck } from 'lucide-react'
import { api, fmtTime } from '../../api'
import { Badge, Button, Card, CardHeader, Empty, ErrorBox, PageHeader, Spinner, useLoad } from '../../components/ui'
import { Message, SummaryCard, QuoteCard, quickReplies, FileReport } from '../CustomerPortal'
import { ShopAvatar } from './Shops'

export function ChatList() {
  const { data, loading, error } = useLoad(() => api('/api/customer/conversations', { auth: 'customer' }))
  return (
    <>
      <PageHeader title="My chats" subtitle="One conversation per shop. Each uses only that shop's services and prices."
        action={<Link to="/app/shops" className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"><Plus className="h-4 w-4" />Chat with another shop</Link>} />
      <Card>{loading ? <Spinner /> : error ? <div className="p-4"><ErrorBox error={error} /></div> : !data.conversations.length
        ? <Empty icon={MessageSquare} title="No conversations yet" text="Open a shop in Explore Shops and click Chat." />
        : <ul className="divide-y divide-slate-100">{data.conversations.map(c => (
          <li key={c.code}><Link to={c.code} className="flex items-center gap-3 px-5 py-3.5 hover:bg-slate-50">
            <ShopAvatar shop={c.shop} size="h-11 w-11" />
            <div className="min-w-0 flex-1"><div className="flex items-center gap-2"><p className="font-medium">{c.shop.name}</p>{c.current_order && <Badge>{c.current_order.status}</Badge>}</div>
              <p className="truncate text-sm text-slate-500">{c.last_message || 'No messages yet'}</p></div>
            <span className="shrink-0 text-xs text-slate-400">{fmtTime(c.last_activity_at)}</span></Link></li>))}</ul>}
      </Card>
    </>
  )
}

export function ChatRoom() {
  const { code } = useParams()
  const [conv, setConv] = useState(null), [err, setErr] = useState(null), [loadErr, setLoadErr] = useState(null)
  const [shop, setShop] = useState(null)
  const [input, setInput] = useState(''), [busy, setBusy] = useState(false)
  const listRef = useRef(null)
  const base = `/api/customer/conversations/${code}`
  useEffect(() => {
    setConv(null); setLoadErr(null)
    api(base, { auth: 'customer' }).then(c => { setConv(c); api(`/api/customer/shops/${c.shop.slug}`).then(setShop).catch(() => {}) }).catch(e => setLoadErr(e.message))
  }, [base])
  useEffect(() => { const el = listRef.current; if (el) el.scrollTop = el.scrollHeight }, [conv?.messages?.length, busy])  // scroll only the message list
  // poll while waiting on the shop owner so approval/status updates appear
  const status = conv?.current_order?.status
  useEffect(() => {
    if (!conv || ['New Enquiry', 'Collecting Requirements', 'Awaiting Customer Confirmation'].includes(status)) return
    const t = setInterval(() => api(base, { auth: 'customer' }).then(setConv).catch(() => {}), 8000)
    return () => clearInterval(t)
  }, [base, status, conv])

  const act = async (path, body, optimistic) => {
    setBusy(true); setErr(null)
    if (optimistic) setConv(c => ({ ...c, messages: [...c.messages, { role: 'customer', content: optimistic, at: new Date().toISOString() }] }))
    try { const r = await api(base + path, { method: 'POST', auth: 'customer', body }); setConv(r.conversation || r) }
    catch (e) { setErr(e.message); api(base, { auth: 'customer' }).then(setConv).catch(() => {}) } finally { setBusy(false) }
  }
  const send = (text) => { const m = (text ?? input).trim(); if (!m || busy) return; setInput(''); act('/messages', { message: m }, m) }
  const confirm = () => act('/confirm')
  const upload = async (file) => {
    if (!file) return
    setBusy(true); setErr(null)
    const form = new FormData(); form.append('file', file)
    try { const r = await api(base + '/files', { method: 'POST', auth: 'customer', form }); setConv(r.conversation) } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }

  if (loadErr) return <Card><Empty title="Conversation not found" text={loadErr} /></Card>
  if (!conv) return <Spinner />
  const order = conv.current_order
  const biz = shop ? { products: shop.products } : null
  return (
    <div className="grid min-w-0 gap-5 lg:grid-cols-[minmax(0,1fr)_370px]">
      <Card className="flex h-[calc(100vh-150px)] min-h-[480px] min-w-0 flex-col">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-4 py-3">
          <div className="flex min-w-0 items-center gap-2.5">
            <Link to="/app/chats" className="rounded-md p-1 text-slate-400 hover:bg-slate-100 lg:hidden"><ArrowLeft className="h-5 w-5" /></Link>
            <ShopAvatar shop={conv.shop} size="h-9 w-9" />
            <div className="min-w-0"><Link to={`/app/shops/${conv.shop.slug}`} className="block truncate text-sm font-semibold hover:text-indigo-700">{conv.shop.name}</Link>
              <p className="flex items-center gap-1 text-xs text-slate-500"><Bot className="h-3 w-3" />Shop's AI order assistant · {conv.code}</p></div>
          </div>
          <div className="flex items-center gap-2">{order && <Badge>{order.status}</Badge>}
            {conv.can_start_new_order && <Button size="sm" variant="secondary" onClick={() => act('/new-order')} disabled={busy}><Plus className="h-3.5 w-3.5" />New order</Button>}</div>
        </div>
        <div ref={listRef} className="flex-1 space-y-4 overflow-y-auto px-4 py-5">
          {conv.messages.map((m, i) => <Message key={i} m={m} />)}
          {busy && <div className="flex items-center gap-2 text-xs text-slate-500"><Bot className="h-4 w-4" />{conv.shop.name}'s agents are working…</div>}
        </div>
        <div className="border-t border-slate-100 p-3">
          <ErrorBox error={err} />
          <div className="mb-2 flex flex-wrap gap-1.5">{order && biz && quickReplies(order, biz).map(q => <button key={q} disabled={busy} onClick={() => q === 'Confirm' ? confirm() : send(q)}
            className="rounded-full border border-slate-200 bg-white px-3 py-1 text-xs text-slate-700 hover:border-indigo-300 hover:text-indigo-700">{q}</button>)}</div>
          <form onSubmit={e => { e.preventDefault(); send() }} className="flex gap-2">
            <input className="input" value={input} onChange={e => setInput(e.target.value)} maxLength={1000} placeholder={`Message ${conv.shop.name}'s assistant…`} />
            <Button disabled={!input.trim()} loading={busy}><Send className="h-4 w-4" /></Button>
          </form>
        </div>
      </Card>
      <div className="min-w-0 space-y-4 lg:h-[calc(100vh-150px)] lg:overflow-y-auto lg:pr-1">
        <p className="flex items-start gap-1.5 rounded-lg bg-indigo-50 px-3 py-2 text-xs text-indigo-800"><ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" />This chat is permanently linked to {conv.shop.name}. Quotes use only this shop's price list, and the owner approves every order.</p>
        {order && <SummaryCard order={order} />}
        {order?.quotation && <QuoteCard order={order} onConfirm={confirm} busy={busy} />}
        {order?.spec?.design === 'Customer File' && ['New Enquiry', 'Collecting Requirements', 'Awaiting Customer Confirmation', 'Awaiting Owner Approval'].includes(order.status) && (
          <Card><CardHeader title="Design file" subtitle="PDF, JPG or PNG · max 15 MB" icon={FileUp} />
            <div className="space-y-3 p-4">
              <label className="flex cursor-pointer flex-col items-center rounded-lg border-2 border-dashed border-slate-300 px-4 py-4 text-center text-sm text-slate-500 hover:border-indigo-400">
                <FileUp className="mb-1 h-5 w-5" />{order.files?.length ? 'Replace with a new version' : 'Upload your design'}<input type="file" className="hidden" accept=".pdf,.png,.jpg,.jpeg" onChange={e => upload(e.target.files[0])} /></label>
              <p className="text-[11px] text-slate-500">Automatic checks can't confirm a file is print-ready. The shop also reviews it before printing.</p>
              {order.files?.map(f => <FileReport key={f.id} f={f} />)}
            </div></Card>)}
        {conv.orders?.length > 1 && <Card><CardHeader title="Orders in this chat" icon={Store} />
          <ul className="divide-y divide-slate-100">{conv.orders.map(o => <li key={o.id} className="flex items-center justify-between px-5 py-2 text-sm"><span>{o.ref}</span><Badge>{o.status}</Badge></li>)}</ul>
          <Link to="/app/orders" className="block border-t border-slate-100 px-5 py-2 text-xs font-medium text-indigo-600">View in My Orders →</Link></Card>}
      </div>
    </div>
  )
}

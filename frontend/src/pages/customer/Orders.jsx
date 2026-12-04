import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Package, Eye, Scale, MessageSquare, Star } from 'lucide-react'
import { api, inr, fmtDate, fmtTime } from '../../api'
import { Badge, Button, Card, Empty, ErrorBox, Modal, PageHeader, Spinner, Tabs, useLoad } from '../../components/ui'
import { TrackingTimeline, InvoiceView, ArtworkReport } from '../../components/orderParts'
import { SpecGrid, QuoteTable } from '../owner/OrderDetail'
import { useCustomer } from './CustomerLayout'

export default function Orders() {
  const { data, loading, error, reload } = useLoad(() => api('/api/customer/orders', { auth: 'customer' }))
  const [open, setOpen] = useState(null), [pick, setPick] = useState([]), [compare, setCompare] = useState(false)
  const toggle = (id) => setPick(p => p.includes(id) ? p.filter(x => x !== id) : p.length < 3 ? [...p, id] : p)
  if (loading) return <Spinner />
  if (error) return <ErrorBox error={error} />
  const orders = data.orders
  return (
    <>
      <PageHeader title="My orders" subtitle="All your orders across shops."
        action={pick.length >= 2 && <Button onClick={() => setCompare(true)}><Scale className="h-4 w-4" />Compare {pick.length} quotes</Button>} />
      {!orders.length ? <Card><Empty icon={Package} title="No orders yet" text="Chat with a shop to get your first quotation." /></Card> : <>
        <p className="mb-2 text-xs text-slate-500">Tip: tick 2–3 quoted orders (e.g. the same job at different shops) to compare them side by side.</p>
        <Card className="overflow-x-auto"><table className="w-full">
          <thead className="bg-slate-50"><tr>{['', 'Order', 'Shop', 'Item', 'Date', 'Quotation', 'Status', ''].map((h, i) => <th key={i} className="th">{h}</th>)}</tr></thead>
          <tbody className="divide-y divide-slate-100">{orders.map(o => (
            <tr key={o.id} className="hover:bg-slate-50/60">
              <td className="td"><input type="checkbox" disabled={!o.quotation} checked={pick.includes(o.id)} onChange={() => toggle(o.id)} title={o.quotation ? 'Select to compare' : 'No quotation yet'} /></td>
              <td className="td"><p className="font-medium">{o.order_code || o.enquiry_ref}</p></td>
              <td className="td">{o.shop.name}</td>
              <td className="td">{o.product ? `${o.quantity?.toLocaleString('en-IN') ?? ''} ${o.product}` : <span className="text-slate-400">Not specified yet</span>}</td>
              <td className="td whitespace-nowrap">{fmtDate(o.created_at)}</td>
              <td className="td">{o.quotation ? <>{inr(o.quotation.total)} <span className="text-xs text-slate-400">v{o.quotation.version}</span></> : <span className="text-slate-400">—</span>}</td>
              <td className="td"><Badge>{o.status}</Badge></td>
              <td className="td"><Button size="sm" variant="secondary" onClick={() => setOpen(o.id)}><Eye className="h-3.5 w-3.5" />Details</Button></td>
            </tr>))}</tbody></table></Card></>}
      <OrderModal id={open} onClose={() => { setOpen(null); reload(true) }} />
      {compare && <CompareModal orders={orders.filter(o => pick.includes(o.id))} onClose={() => setCompare(false)} />}
    </>
  )
}

function OrderModal({ id, onClose }) {
  const [tab, setTab] = useState('track')
  const { data: o, loading, error, reload } = useLoad(() => id ? api(`/api/customer/orders/${id}`, { auth: 'customer' }) : Promise.resolve(null), [id])
  return (
    <Modal open={!!id} onClose={onClose} wide title={o ? `${o.order_code || o.enquiry_ref} · ${o.shop.name}` : 'Order'}>
      {loading ? <Spinner /> : error ? <ErrorBox error={error} /> : o && <div className="space-y-5">
        <div className="flex flex-wrap items-center gap-3"><Badge>{o.status}</Badge><span className="text-xs text-slate-500">Placed {fmtTime(o.created_at)}</span>
          {o.conversation_code && <Link to={`/app/chats/${o.conversation_code}`} className="ml-auto inline-flex items-center gap-1 text-sm font-medium text-indigo-600"><MessageSquare className="h-4 w-4" />Open chat</Link>}</div>
        <Tabs value={tab} onChange={setTab} tabs={[['track', 'Tracking'], ['details', 'Details & quote'], ['invoice', 'Invoice & payments'], ['artwork', 'Artwork']]} />
        {tab === 'track' && <TrackingTimeline t={o.tracking} />}
        {tab === 'invoice' && <InvoiceView inv={o.invoice} pdfPath={`/api/customer/orders/${o.id}/invoice.pdf`} auth="customer" />}
        {tab === 'artwork' && (o.files?.length ? <div className="space-y-2">{o.files.map(f => <ArtworkReport key={f.id} f={f} />)}
          {o.conversation_code && <Link to={`/app/chats/${o.conversation_code}`} className="text-sm font-medium text-indigo-600">Upload a new version in the chat →</Link>}</div> : <p className="text-sm text-slate-500">No artwork uploaded for this order.</p>)}
        {tab === 'details' && <>
        <SpecGrid spec={o.spec} />
        <div className="grid grid-cols-3 gap-3 rounded-lg bg-slate-50 p-3 text-sm">
          <div><p className="text-xs text-slate-500">You requested</p><p className="font-medium">{fmtDate(o.requested_deadline)}</p></div>
          <div><p className="text-xs text-slate-500">Estimated</p><p className="font-medium">{fmtDate(o.estimated_deadline)}</p></div>
          <div><p className="text-xs text-slate-500">Confirmed by shop</p><p className="font-medium">{fmtDate(o.approved_deadline)}</p></div>
        </div>
        {o.quotation ? <div><p className="mb-1 text-xs font-semibold uppercase text-slate-500">Quotation v{o.quotation.version}</p><QuoteTable q={o.quotation} /></div> : <p className="text-sm text-slate-500">No quotation yet.</p>}

        </>}
        <ReviewBox o={o} onSaved={reload} />
      </div>}
    </Modal>
  )
}

function ReviewBox({ o, onSaved }) {
  const { toast } = useCustomer()
  const [rating, setRating] = useState(o.review?.rating || 0), [comment, setComment] = useState(o.review?.comment || '')
  const [editing, setEditing] = useState(!o.review), [busy, setBusy] = useState(false), [err, setErr] = useState(null)
  if (!o.can_review) return <p className="rounded-lg bg-slate-50 p-3 text-xs text-slate-500">You can rate {o.shop.name} after this order is completed.</p>
  const save = async () => {
    if (!rating) return setErr('Choose a star rating')
    setBusy(true); setErr(null)
    try { await api(`/api/customer/orders/${o.id}/review`, { method: o.review ? 'PUT' : 'POST', auth: 'customer', body: { rating, comment } }); toast('Thanks for your review!'); setEditing(false); onSaved(true) }
    catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <div className="rounded-lg border border-slate-200 p-4">
      <p className="mb-2 text-sm font-semibold">{o.review && !editing ? 'Your review' : `Rate ${o.shop.name}`}</p>
      <div className="flex gap-1">{[1, 2, 3, 4, 5].map(i => <button key={i} disabled={!editing} onClick={() => setRating(i)}><Star className={`h-6 w-6 ${i <= rating ? 'fill-amber-400 text-amber-400' : 'text-slate-300'}`} /></button>)}</div>
      {editing ? <><textarea className="input mt-2" rows={3} maxLength={1000} placeholder="How was the print quality and service? (optional)" value={comment} onChange={e => setComment(e.target.value)} />
        <ErrorBox error={err} /><div className="mt-2 flex justify-end"><Button size="sm" loading={busy} onClick={save}>{o.review ? 'Update review' : 'Submit review'}</Button></div></>
        : <>{o.review?.comment && <p className="mt-2 text-sm text-slate-700">{o.review.comment}</p>}<button className="mt-2 text-xs text-indigo-600 hover:underline" onClick={() => setEditing(true)}>Edit review</button></>}
    </div>
  )
}

function CompareModal({ orders, onClose }) {
  const rows = [['Shop', o => o.shop.name], ['Item', o => `${o.quantity ?? ''} ${o.product ?? ''}`], ['Paper', o => o.spec.paper_gsm ? `${o.spec.paper_gsm} GSM` : '—'],
    ['Sides', o => o.spec.sides || '—'], ['Finishing', o => o.spec.finishing || o.spec.folding || '—'], ['Subtotal', o => inr(o.quotation.subtotal)],
    ['Tax', o => `${inr(o.quotation.tax_amount)} (${o.quotation.tax_percent}%)`], ['Total', o => <b className="text-indigo-700">{inr(o.quotation.total)}</b>],
    ['Estimated date', o => fmtDate(o.estimated_deadline)], ['Status', o => <Badge>{o.status}</Badge>]]
  const cheapest = Math.min(...orders.map(o => o.quotation.total))
  return (
    <Modal open onClose={onClose} wide title="Compare quotations">
      <div className="overflow-x-auto"><table className="w-full text-sm"><tbody>{rows.map(([l, f]) => <tr key={l} className="border-b border-slate-100">
        <td className="py-2 pr-4 text-slate-500">{l}</td>{orders.map(o => <td key={o.id} className={`py-2 pr-4 ${o.quotation.total === cheapest && l === 'Total' ? 'bg-emerald-50' : ''}`}>{f(o)}</td>)}</tr>)}</tbody></table></div>
      <p className="mt-3 text-xs text-slate-500">Each quote comes from that shop's own price list. Compare details too, not just the total: paper, finishing and dates can differ.</p>
    </Modal>
  )
}

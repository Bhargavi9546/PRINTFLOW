import { useEffect, useMemo, useState } from 'react'
import { useParams, useSearchParams, useNavigate, Link } from 'react-router-dom'
import { MapPin, Clock, Phone, Mail, Star, FileText, MessageSquare, PackageSearch, CheckCircle2, Copy, HelpCircle, Upload, Store } from 'lucide-react'
import { api } from '../api'
import { Button, Card, ErrorBox, Logo, Spinner } from '../components/ui'
import { OrderFlow, TrackOrder, setSlug, store, ModeBadge } from './CustomerPortal'

// Labels + plain-language help for printing terms (for customers who don't know them)
const FIELDS = {
  size: ['Size', 'The finished size of each printed piece.'],
  paper_gsm: ['Paper thickness (GSM)', 'GSM = paper weight. Higher means thicker: 90–130 is like a flyer, 250–350 feels like a sturdy card.'],
  color: ['Colour', 'Full colour for photos and logos; black & white is cheaper.'],
  sides: ['Printed sides', 'Print on the front only, or on both sides.'],
  finishing: ['Finishing', 'Lamination is a thin film that protects the print. Matte = smooth, no shine. Glossy = shiny.'],
  folding: ['Folding', 'Bi-fold folds once (4 panels); tri-fold folds twice (6 panels).'],
  design: ['Design', 'Upload your own ready file, or ask the shop to design it (extra charge).'],
}
const GSM_LABEL = (g) => `${g} GSM`

export default function ShopPage() {
  const { slug, ref } = useParams()
  const [sp] = useSearchParams()
  const nav = useNavigate()
  const fromQr = sp.get('src') === 'qr'
  setSlug(slug)
  const [shop, setShop] = useState(null), [err, setErr] = useState(null)
  const [session, setSession] = useState(() => store.get())
  const [tab, setTab] = useState('form')
  const [done, setDone] = useState(null)

  // channel is remembered for this visit so orders placed after scanning are labelled "QR"
  const channelKey = `pf_channel_${slug}`
  if (fromQr) sessionStorage.setItem(channelKey, 'qr')
  const viaQr = sessionStorage.getItem(channelKey) === 'qr'

  useEffect(() => {
    // count a QR page-open once per browser session, not on every refresh
    const countKey = `pf_qr_counted_${slug}`
    const count = fromQr && !sessionStorage.getItem(countKey)
    api(`/api/public/business/${slug}${count ? '?src=qr' : ''}`)
      .then(b => {
        if (count) sessionStorage.setItem(countKey, '1')
        if (b.redirected_from) { if (viaQr) sessionStorage.setItem(`pf_channel_${b.slug}`, 'qr'); nav(`/shop/${b.slug}${ref ? `/r/${ref}?t=${sp.get('t') || ''}` : ''}`, { replace: true }); return }
        setShop(b)
      })
      .catch(e => setErr(e.status === 404 ? e.message : 'We could not reach PrintFlow. Please check your connection and try again.'))
  }, [slug]) // eslint-disable-line

  // secure link from the confirmation: /shop/<slug>/r/<ref>?t=<token>
  useEffect(() => {
    if (ref && sp.get('t')) { store.set({ ref, token: sp.get('t') }); setSession(store.get()) }
  }, [ref]) // eslint-disable-line

  if (err) return <ErrorPage msg={err} />
  if (!shop) return <Spinner label="Opening shop…" />
  const secureLink = session ? `${window.location.origin}/shop/${shop.slug}/r/${session.ref}?t=${session.token}` : null

  return (
    <div className="min-h-screen bg-slate-50">
      <ShopHeader shop={shop} />
      <main className="mx-auto max-w-5xl px-4 pb-16">
        {session ? <>
          {done && <Card className="fade-in mb-4 border-emerald-200 bg-emerald-50/50 p-4">
            <p className="flex items-center gap-2 font-semibold text-emerald-800"><CheckCircle2 className="h-5 w-5" />Request received! Reference {done.ref}</p>
            <p className="mt-1 text-sm text-emerald-900">The shop's assistant is checking your details below. Prices shown are <b>estimates</b> until {shop.name} approves your order.</p>
          </Card>}
          <Card className="mb-4 p-4 text-sm">
            <p className="font-medium">Your private link to this request</p>
            <p className="text-xs text-slate-500">Save or bookmark it. Anyone with this link can see your request, so don't share it publicly.</p>
            <div className="mt-2 flex gap-2"><input readOnly className="input text-xs" value={secureLink} onFocus={e => e.target.select()} />
              <Button size="sm" variant="secondary" onClick={() => navigator.clipboard?.writeText(secureLink)}><Copy className="h-3.5 w-3.5" />Copy</Button></div>
          </Card>
          <OrderFlow key={session.ref} biz={shop} channel={viaQr ? 'qr' : 'web_chat'} onReset={() => { setSession(null); setDone(null); nav(`/shop/${shop.slug}`, { replace: true }) }} />
        </> : <>
          <div className="mb-4 grid grid-cols-3 gap-1 rounded-xl bg-white p-1 shadow-sm ring-1 ring-slate-200">
            {[['form', 'Request a quote', FileText], ['chat', 'Chat with us', MessageSquare], ['track', 'Track order', PackageSearch]].map(([k, l, I]) =>
              <button key={k} onClick={() => setTab(k)} className={`flex flex-col items-center gap-0.5 rounded-lg px-2 py-2 text-xs font-medium sm:flex-row sm:justify-center sm:gap-2 sm:text-sm ${tab === k ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-50'}`}><I className="h-4 w-4" />{l}</button>)}
          </div>
          {tab === 'form' && <OrderForm shop={shop} channel={viaQr ? 'qr' : 'web_form'} onDone={(r) => { store.set({ ref: r.enquiry_ref, token: r.token }); setSession(store.get()); setDone({ ref: r.enquiry_ref }); window.scrollTo(0, 0) }} />}
          {tab === 'chat' && <OrderFlow biz={shop} channel={viaQr ? 'qr' : 'web_chat'} onReset={() => setSession(null)} />}
          {tab === 'track' && <TrackOrder />}
        </>}
        <ShopDetails shop={shop} />
      </main>
    </div>
  )
}

function ErrorPage({ msg }) {
  return (
    <div className="flex min-h-screen items-center justify-center p-4"><Card className="max-w-md p-6 text-center">
      <Store className="mx-auto mb-3 h-8 w-8 text-slate-400" /><h1 className="text-lg font-semibold">Shop not available</h1>
      <p className="mt-1 text-sm text-slate-600">{msg}</p><Link to="/" className="mt-4 inline-block text-sm font-medium text-indigo-600">Browse other print shops →</Link></Card></div>
  )
}

function ShopHeader({ shop }) {
  return (
    <header className="mb-5 bg-gradient-to-br from-indigo-600 to-violet-600 text-white">
      <div className="mx-auto max-w-5xl px-4 pb-6 pt-4">
        <div className="mb-4 flex items-center justify-between"><span className="rounded-full bg-white/15 px-2.5 py-1 text-[11px] font-medium">Order online via PrintFlow</span>
          {shop.label && <span className="hidden sm:block"><ModeBadge mode={shop.mode} label={shop.label} /></span>}</div>
        <div className="flex items-center gap-4">
          {shop.logo_url ? <img src={shop.logo_url} alt="" className="h-16 w-16 rounded-2xl bg-white object-cover" />
            : <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-white text-2xl font-bold text-indigo-700">{shop.name[0]}</div>}
          <div className="min-w-0"><h1 className="text-2xl font-semibold leading-tight">{shop.name}</h1>
            {shop.rating?.count ? <p className="mt-0.5 flex items-center gap-1 text-sm text-indigo-100"><Star className="h-4 w-4 fill-amber-300 text-amber-300" />{shop.rating.average} · {shop.rating.count} review(s)</p> : null}
            {(shop.city || shop.address) && <p className="mt-0.5 flex items-center gap-1 truncate text-sm text-indigo-100"><MapPin className="h-3.5 w-3.5 shrink-0" />{[shop.address, shop.city].filter(Boolean).join(', ')}</p>}</div>
        </div>
        {shop.description && <p className="mt-3 text-sm text-indigo-50">{shop.description}</p>}
        <div className="mt-3 flex flex-wrap gap-1.5">{shop.products.map(p => <span key={p.name} className="rounded-full bg-white/15 px-2.5 py-0.5 text-xs">{p.name}</span>)}</div>
      </div>
    </header>
  )
}

function ShopDetails({ shop }) {
  const rows = [[Clock, 'Hours', shop.opening_hours], [Phone, 'Phone', shop.phone && <a href={`tel:${shop.phone}`} className="text-indigo-600">{shop.phone}</a>],
    [Mail, 'Email', shop.email && <a href={`mailto:${shop.email}`} className="text-indigo-600">{shop.email}</a>],
    [MapPin, 'Address', [shop.address, shop.city, shop.pincode].filter(Boolean).join(', ')]]
  return (
    <div className="mt-8 grid gap-4 md:grid-cols-2">
      <Card className="p-5"><h2 className="mb-3 font-semibold">Shop details</h2>
        <ul className="space-y-2.5 text-sm">{rows.map(([I, l, v]) => <li key={l} className="flex gap-2.5"><I className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" /><div><p className="text-xs text-slate-500">{l}</p><p className={v ? '' : 'text-slate-400'}>{v || 'Not provided by the shop'}</p></div></li>)}</ul>
        {shop.latitude != null && <a target="_blank" rel="noreferrer" href={`https://www.google.com/maps?q=${shop.latitude},${shop.longitude}`} className="mt-3 inline-block text-sm font-medium text-indigo-600">Directions ↗</a>}</Card>
      <Card className="p-5"><h2 className="mb-3 font-semibold">Reviews</h2>
        {shop.reviews.length ? <ul className="space-y-3">{shop.reviews.slice(0, 4).map((r, i) => <li key={i} className="text-sm"><p className="text-amber-500">{'★'.repeat(r.rating)}<span className="text-slate-300">{'★'.repeat(5 - r.rating)}</span> <span className="text-xs text-slate-400">{r.customer}</span></p>{r.comment && <p className="text-slate-700">{r.comment}</p>}</li>)}</ul>
          : <p className="text-sm text-slate-500">No reviews yet. Reviews come from customers with completed orders.</p>}</Card>
      {shop.images?.length > 0 && <Card className="p-5 md:col-span-2"><h2 className="mb-3 font-semibold">Our work</h2>
        <div className="flex gap-3 overflow-x-auto pb-1">{shop.images.map(i => <img key={i.id} src={i.url} alt={i.caption || ''} className="h-32 w-32 shrink-0 rounded-lg object-cover ring-1 ring-slate-200" />)}</div></Card>}
      <div className="flex justify-center md:col-span-2"><Logo /></div>
    </div>
  )
}

function OrderForm({ shop, channel, onDone }) {
  const [f, setF] = useState({ name: '', mobile: '', email: '', product: shop.products[0]?.name || '', quantity: '', needed_by: '', fulfilment: 'pickup', delivery_address: '', notes: '' })
  const [spec, setSpec] = useState({}), [file, setFile] = useState(null)
  const [err, setErr] = useState(null), [busy, setBusy] = useState(false), [touched, setTouched] = useState(false)
  const product = shop.products.find(p => p.name === f.product)
  const specFields = useMemo(() => (product?.fields || []).filter(k => FIELDS[k] && product.options?.[k]?.length), [product])
  const minDate = new Date().toLocaleDateString('en-CA')
  const set = k => e => setF({ ...f, [k]: e.target.value })
  if (!shop.products.length) return <Card className="p-6 text-center text-sm text-slate-600">This shop hasn't listed any printing services yet. Please contact them directly.</Card>

  const errors = {}
  if (f.name.trim().length < 2) errors.name = 'Enter your name'
  if (f.mobile.replace(/\D/g, '').length < 10) errors.mobile = 'Enter a 10-digit mobile number'
  if (f.email && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(f.email)) errors.email = 'Check the email address'
  if (!(+f.quantity > 0)) errors.quantity = 'Enter how many you need'
  if (!f.needed_by) errors.needed_by = 'Choose a date'
  if (f.fulfilment === 'delivery' && f.delivery_address.trim().length < 8) errors.delivery_address = 'Enter the full delivery address'
  if (file && !/\.(pdf|png|jpe?g)$/i.test(file.name)) errors.file = 'Only PDF, JPG or PNG files'
  if (file && file.size > 15 * 1024 * 1024) errors.file = 'File is larger than 15 MB'
  const show = (k) => touched && errors[k] && <p className="mt-1 text-xs text-rose-600">{errors[k]}</p>

  const submit = async (e) => {
    e.preventDefault(); setTouched(true); setErr(null)
    if (Object.keys(errors).length) return
    setBusy(true)
    const body = { ...f, quantity: +f.quantity, email: f.email.trim() || null, delivery_address: f.fulfilment === 'delivery' ? f.delivery_address : null, notes: f.notes || null, channel }
    for (const k of specFields) { const v = spec[k]; body[k] = !v || v === 'not_sure' ? null : k === 'paper_gsm' ? +v : v }
    try {
      const r = await api(`/api/public/shops/${shop.slug}/requests`, { method: 'POST', body })
      if (file) {
        const form = new FormData(); form.append('token', r.token); form.append('file', file)
        try { await api(`/api/public/enquiries/${r.enquiry_ref}/files`, { method: 'POST', form }) } catch (ue) { alert(`Your request was sent, but the file upload failed: ${ue.message}. You can upload it again on the next screen.`) }
      }
      onDone(r)
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <Card className="p-5">
      <h2 className="text-lg font-semibold">Request a quotation</h2>
      <p className="mb-4 text-sm text-slate-500">No account needed. Not sure about a detail? Choose "Not sure": our assistant will help you in the next step.</p>
      <form onSubmit={submit} noValidate className="space-y-5">
        <fieldset className="grid gap-3 sm:grid-cols-3">
          <div><label className="label" htmlFor="f-name">Your name *</label><input id="f-name" className="input" autoComplete="name" value={f.name} onChange={set('name')} />{show('name')}</div>
          <div><label className="label" htmlFor="f-mob">Mobile number *</label><input id="f-mob" className="input" inputMode="tel" autoComplete="tel" value={f.mobile} onChange={set('mobile')} placeholder="98765 43210" />{show('mobile')}</div>
          <div><label className="label" htmlFor="f-email">Email (optional)</label><input id="f-email" type="email" className="input" autoComplete="email" value={f.email} onChange={set('email')} />{show('email')}</div>
        </fieldset>
        <fieldset className="grid gap-3 sm:grid-cols-2">
          <div><label className="label" htmlFor="f-prod">What do you want to print? *</label>
            <select id="f-prod" className="input" value={f.product} onChange={e => { setF({ ...f, product: e.target.value }); setSpec({}) }}>{shop.products.map(p => <option key={p.name}>{p.name}</option>)}</select></div>
          <div><label className="label" htmlFor="f-qty">Quantity *</label><input id="f-qty" type="number" min={1} inputMode="numeric" className="input" value={f.quantity} onChange={set('quantity')} placeholder="e.g. 500" />{show('quantity')}</div>
        </fieldset>
        {specFields.length > 0 && <fieldset className="grid gap-3 rounded-lg bg-slate-50 p-3 sm:grid-cols-2">
          <legend className="px-1 text-xs font-semibold uppercase text-slate-500">{f.product} options</legend>
          {specFields.map(k => <div key={k}><label className="label flex items-center gap-1" htmlFor={`f-${k}`}>{FIELDS[k][0]}<span title={FIELDS[k][1]}><HelpCircle className="h-3.5 w-3.5 text-slate-400" /></span></label>
            <select id={`f-${k}`} className="input" value={spec[k] || ''} onChange={e => setSpec({ ...spec, [k]: e.target.value })}>
              <option value="">Choose…</option>{product.options[k].map(o => <option key={o} value={o}>{k === 'paper_gsm' ? GSM_LABEL(o) : o}</option>)}<option value="not_sure">Not sure, please help</option></select>
            <p className="mt-0.5 text-[11px] text-slate-500">{FIELDS[k][1]}</p></div>)}
        </fieldset>}
        <fieldset className="grid gap-3 sm:grid-cols-2">
          <div><label className="label" htmlFor="f-date">Needed by *</label><input id="f-date" type="date" min={minDate} className="input" value={f.needed_by} onChange={set('needed_by')} />{show('needed_by')}
            <p className="mt-0.5 text-[11px] text-slate-500">The shop will confirm if this date is possible.</p></div>
          <div><span className="label">Pickup or delivery</span><div className="flex gap-2">{[['pickup', 'I will pick up'], ['delivery', 'Deliver to me']].map(([v, l]) =>
            <label key={v} className={`flex flex-1 cursor-pointer items-center justify-center rounded-lg border px-3 py-2 text-sm ${f.fulfilment === v ? 'border-indigo-500 bg-indigo-50 text-indigo-700' : 'border-slate-300'}`}>
              <input type="radio" name="ful" className="sr-only" checked={f.fulfilment === v} onChange={() => setF({ ...f, fulfilment: v })} />{l}</label>)}</div>
            {f.fulfilment === 'delivery' && <p className="mt-0.5 text-[11px] text-slate-500">Delivery charges, if any, are added by the shop.</p>}</div>
        </fieldset>
        {f.fulfilment === 'delivery' && <div><label className="label" htmlFor="f-addr">Delivery address *</label><textarea id="f-addr" rows={2} className="input" value={f.delivery_address} onChange={set('delivery_address')} />{show('delivery_address')}</div>}
        <div><label className="label" htmlFor="f-notes">Anything else? (optional)</label><textarea id="f-notes" rows={2} maxLength={1000} className="input" value={f.notes} onChange={set('notes')} placeholder="Text to print, special paper, colours…" /></div>
        <div><label className="label">Design file (optional)</label>
          <label className="flex cursor-pointer items-center gap-2 rounded-lg border-2 border-dashed border-slate-300 px-3 py-3 text-sm text-slate-600 hover:border-indigo-400"><Upload className="h-4 w-4" />{file ? file.name : 'Attach PDF, JPG or PNG (max 15 MB)'}
            <input type="file" className="hidden" accept=".pdf,.png,.jpg,.jpeg" onChange={e => setFile(e.target.files[0] || null)} /></label>{show('file')}
          <p className="mt-0.5 text-[11px] text-slate-500">We check it automatically, and the shop reviews it before printing.</p></div>
        <ErrorBox error={err} />
        {touched && Object.keys(errors).length > 0 && <p className="text-sm text-rose-600">Please fix the highlighted fields.</p>}
        <Button className="w-full" loading={busy}>Get my estimate</Button>
        <p className="text-center text-[11px] text-slate-500">Prices come from {shop.name}'s own price list and are final only after the shop approves your order. Your details are shared only with {shop.name}.</p>
      </form>
    </Card>
  )
}

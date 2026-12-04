import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Search, MapPin, Star, MessageSquare, Phone, Mail, Clock, Navigation, Store, ArrowLeft, LocateFixed } from 'lucide-react'
import { api, fmtDate } from '../../api'
import { Button, Card, Empty, ErrorBox, PageHeader, Spinner, useLoad } from '../../components/ui'
import { useCustomer } from './CustomerLayout'

export function Stars({ value, size = 'h-4 w-4' }) {
  return <span className="inline-flex">{[1, 2, 3, 4, 5].map(i => <Star key={i} className={`${size} ${i <= Math.round(value || 0) ? 'fill-amber-400 text-amber-400' : 'text-slate-300'}`} />)}</span>
}

export function RatingText({ rating }) {
  if (!rating?.count) return <span className="text-xs text-slate-400">No reviews yet</span>
  return <span className="inline-flex items-center gap-1 text-xs text-slate-600"><Stars value={rating.average} size="h-3.5 w-3.5" /><b>{rating.average}</b> ({rating.count})</span>
}

export function ShopAvatar({ shop, size = 'h-12 w-12 text-lg' }) {
  return shop.logo_url
    ? <img src={shop.logo_url} alt="" className={`${size} shrink-0 rounded-xl object-cover`} />
    : <div className={`${size} flex shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 font-semibold text-white`}>{shop.name[0]}</div>
}

// Opens (or resumes) this customer's conversation with this shop, then goes to it
export function useStartChat() {
  const nav = useNavigate(), { toast } = useCustomer()
  const [busy, setBusy] = useState(null)
  const start = async (slug) => {
    setBusy(slug)
    try { const c = await api('/api/customer/conversations', { method: 'POST', auth: 'customer', body: { shop_slug: slug } }); nav(`/app/chats/${c.code}`) }
    catch (e) { toast(e.message, 'error') } finally { setBusy(null) }
  }
  return [start, busy]
}

export function ShopCard({ s, onChat, busy }) {
  return (
    <Card className="flex flex-col p-4 transition hover:shadow-md">
      <div className="flex gap-3">
        <ShopAvatar shop={s} />
        <div className="min-w-0 flex-1">
          <Link to={`/app/shops/${s.slug}`} className="font-semibold text-slate-900 hover:text-indigo-700">{s.name}</Link>
          <p className="flex items-center gap-1 truncate text-xs text-slate-500"><MapPin className="h-3 w-3 shrink-0" />{[s.city, s.pincode].filter(Boolean).join(' · ') || 'Location not provided'}
            {s.distance_km != null && <span className="ml-1 font-medium text-indigo-600">· {s.distance_km} km</span>}</p>
          <div className="mt-0.5"><RatingText rating={s.rating} /></div>
        </div>
      </div>
      {s.description && <p className="mt-3 line-clamp-2 text-sm text-slate-600">{s.description}</p>}
      <div className="mt-3 flex flex-wrap gap-1">{s.services.map(x => <span key={x} className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">{x}</span>)}
        {!s.services.length && <span className="text-xs text-slate-400">No services listed yet</span>}</div>
      {s.match && s.match !== 'distance' && <p className="mt-2 text-[11px] text-slate-400">Matched by {s.match}</p>}
      <div className="mt-auto flex gap-2 pt-4">
        <Link to={`/app/shops/${s.slug}`} className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-center text-sm font-medium text-slate-700 hover:bg-slate-50">View profile</Link>
        <Button className="flex-1" size="md" loading={busy === s.slug} onClick={() => onChat(s.slug)}><MessageSquare className="h-4 w-4" />Chat</Button>
      </div>
    </Card>
  )
}

export function Explore() {
  const { me } = useCustomer()
  const [f, setF] = useState({ q: new URLSearchParams(location.search).get('q') || '', service: '', city: '', pincode: '' })
  const [geo, setGeo] = useState(null), [geoMsg, setGeoMsg] = useState(null)
  const [start, busy] = useStartChat()
  const qs = new URLSearchParams(Object.entries({ ...f, pincode: f.pincode.length === 6 ? f.pincode : '', ...(geo || {}) }).filter(([, v]) => v !== '' && v != null)).toString()
  const { data, loading, error } = useLoad(() => api(`/api/customer/shops?${qs}`), [qs])
  const useMyLocation = () => {
    if (!navigator.geolocation) return setGeoMsg('Your browser does not support location. Use city or PIN code instead.')
    setGeoMsg('Getting your location…')
    navigator.geolocation.getCurrentPosition(p => { setGeo({ lat: p.coords.latitude.toFixed(5), lng: p.coords.longitude.toFixed(5) }); setGeoMsg('Sorted by distance from your current location.') },
      () => setGeoMsg('Location permission denied. Use city or PIN code instead.'), { timeout: 10000 })
  }
  return (
    <>
      <PageHeader title="Explore print shops" subtitle="Pick a shop and chat with its own AI order assistant." />
      <Card className="mb-5 p-4">
        <div className="grid gap-3 md:grid-cols-[1fr_180px_160px_140px_auto]">
          <div className="relative"><Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" /><input className="input pl-9" placeholder="Search shop name…" value={f.q} onChange={e => setF({ ...f, q: e.target.value })} /></div>
          <select className="input" value={f.service} onChange={e => setF({ ...f, service: e.target.value })}><option value="">All services</option>{data?.services?.map(s => <option key={s}>{s}</option>)}</select>
          <select className="input" value={f.city} onChange={e => setF({ ...f, city: e.target.value })}><option value="">All cities</option>{data?.cities?.map(s => <option key={s}>{s}</option>)}</select>
          <input className="input" placeholder="PIN code" maxLength={6} value={f.pincode} onChange={e => setF({ ...f, pincode: e.target.value.replace(/\D/g, '') })} />
          <Button variant="secondary" onClick={geo ? () => { setGeo(null); setGeoMsg(null) } : useMyLocation}><LocateFixed className="h-4 w-4" />{geo ? 'Clear location' : 'Near me'}</Button>
        </div>
        {geoMsg && <p className="mt-2 text-xs text-slate-500">{geoMsg}</p>}
        {f.pincode.length > 0 && f.pincode.length < 6 && <p className="mt-2 text-xs text-slate-500">Enter all 6 digits of the PIN code.</p>}
        {!geo && !f.pincode && !f.city && me.pincode && <button className="mt-2 text-xs text-indigo-600 hover:underline" onClick={() => setF({ ...f, pincode: me.pincode })}>Use my saved PIN {me.pincode}</button>}
      </Card>
      {loading ? <Spinner /> : error ? <ErrorBox error={error} /> : !data.shops.length
        ? <Card><Empty icon={Store} title="No shops match" text="Try another service, city or PIN code. PIN search matches the same PIN or postal region; it doesn't measure exact distance." /></Card>
        : <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{data.shops.map(s => <ShopCard key={s.slug} s={s} onChat={start} busy={busy} />)}</div>}
    </>
  )
}

export function ShopProfile() {
  const { slug } = useParams()
  const { data: s, loading, error } = useLoad(() => api(`/api/customer/shops/${slug}`), [slug])
  const [start, busy] = useStartChat()
  if (loading) return <Spinner />
  if (error) return <ErrorBox error={error} />
  const loc = [s.address, s.city, s.pincode].filter(Boolean).join(', ')
  const info = [[MapPin, 'Address', loc], [Clock, 'Opening hours', s.opening_hours], [Phone, 'Phone', s.phone], [Mail, 'Email', s.email]]
  return (
    <>
      <Link to="/app/shops" className="mb-4 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-indigo-700"><ArrowLeft className="h-4 w-4" />All shops</Link>
      <Card className="mb-5 p-6">
        <div className="flex flex-wrap items-start gap-4">
          <ShopAvatar shop={s} size="h-16 w-16 text-2xl" />
          <div className="min-w-0 flex-1"><h1 className="text-2xl font-semibold tracking-tight">{s.name}</h1>
            <div className="mt-1"><RatingText rating={s.rating} /></div>
            <p className="mt-2 max-w-2xl text-sm text-slate-600">{s.description || <span className="text-slate-400">This shop hasn't added a description yet.</span>}</p></div>
          <Button loading={busy === s.slug} onClick={() => start(s.slug)}><MessageSquare className="h-4 w-4" />Chat with Shop Agent</Button>
        </div>
      </Card>
      <div className="grid gap-5 lg:grid-cols-[1fr_340px]">
        <div className="space-y-5">
          <Card className="p-5"><h2 className="mb-3 font-semibold">Printing services</h2>
            {s.products.length ? <div className="grid gap-3 sm:grid-cols-2">{s.products.map(p => (
              <div key={p.name} className="rounded-lg border border-slate-200 p-3"><p className="font-medium">{p.name}</p>
                <dl className="mt-1 space-y-0.5 text-xs text-slate-500">{Object.entries(p.options).map(([k, v]) => <div key={k}><span className="capitalize">{k.replace('_', ' ').replace('paper gsm', 'Paper (GSM)')}:</span> {v.join(', ')}</div>)}</dl></div>))}</div>
              : <p className="text-sm text-slate-500">No services listed yet.</p>}
            <p className="mt-3 text-xs text-slate-500">Prices are quoted by the shop's assistant from its own rate card once you share your requirements.</p></Card>
          {s.images?.length > 0 && <Card className="p-5"><h2 className="mb-3 font-semibold">Photos & past work</h2>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">{s.images.map(i => <a key={i.id} href={i.url} target="_blank" rel="noreferrer" className="overflow-hidden rounded-lg border border-slate-200">
              <img src={i.url} alt={i.caption || ''} className="aspect-square w-full object-cover" />{i.caption && <p className="truncate px-2 py-1 text-xs text-slate-600">{i.caption}</p>}</a>)}</div></Card>}
          <Card className="p-5"><h2 className="mb-3 font-semibold">Reviews</h2>
            {s.reviews.length ? <ul className="divide-y divide-slate-100">{s.reviews.map((r, i) => <li key={i} className="py-3"><div className="flex items-center justify-between"><Stars value={r.rating} /><span className="text-xs text-slate-400">{r.customer} · {fmtDate(r.at)}</span></div>
              {r.comment && <p className="mt-1 text-sm text-slate-700">{r.comment}</p>}</li>)}</ul>
              : <Empty title="No reviews yet" text="Reviews appear here after customers complete orders with this shop." />}</Card>
        </div>
        <Card className="h-fit p-5"><h2 className="mb-3 font-semibold">Shop details</h2>
          <ul className="space-y-3 text-sm">{info.map(([I, l, v]) => <li key={l} className="flex gap-2.5"><I className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" /><div><p className="text-xs text-slate-500">{l}</p><p className={v ? 'text-slate-800' : 'text-slate-400'}>{v || 'Not provided by the shop'}</p></div></li>)}</ul>
          {s.latitude != null && <a target="_blank" rel="noreferrer" href={`https://www.google.com/maps?q=${s.latitude},${s.longitude}`} className="mt-4 inline-flex items-center gap-1.5 text-sm font-medium text-indigo-600 hover:underline"><Navigation className="h-4 w-4" />Open in Maps</a>}
        </Card>
      </div>
    </>
  )
}

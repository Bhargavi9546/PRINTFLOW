import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Search, MessageSquare, Package, CheckCircle2, MapPin, Clock } from 'lucide-react'
import { api, fmtTime } from '../../api'
import { Card, CardHeader, Empty, ErrorBox, Spinner, Stat, useLoad } from '../../components/ui'
import { useCustomer } from './CustomerLayout'
import { ShopAvatar, ShopCard, useStartChat } from './Shops'

export default function Home() {
  const { me } = useCustomer()
  const nav = useNavigate()
  const [q, setQ] = useState('')
  const { data, loading, error } = useLoad(() => api('/api/customer/home', { auth: 'customer' }))
  const [start, busy] = useStartChat()
  if (loading) return <Spinner />
  if (error) return <ErrorBox error={error} />
  return (
    <>
      <div className="mb-6 rounded-2xl bg-gradient-to-br from-indigo-600 to-violet-600 p-6 text-white shadow-sm sm:p-8">
        <h1 className="text-2xl font-semibold tracking-tight">Hi {me.name.split(' ')[0]}, what are we printing today?</h1>
        <p className="mt-1 text-sm text-indigo-100">Find a shop, chat with its assistant and get a quote in minutes.</p>
        <form onSubmit={e => { e.preventDefault(); nav(`/app/shops${q ? `?q=${encodeURIComponent(q)}` : ''}`) }} className="mt-5 flex max-w-xl gap-2">
          <div className="relative flex-1"><Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input className="input pl-9 text-slate-800" placeholder="Search print shops…" value={q} onChange={e => setQ(e.target.value)} /></div>
          <button className="rounded-lg bg-white px-4 text-sm font-medium text-indigo-700 hover:bg-indigo-50">Search</button>
        </form>
      </div>
      <div className="mb-6 grid grid-cols-3 gap-3">
        <Link to="chats"><Stat label="My chats" value={data.counts.chats} icon={MessageSquare} /></Link>
        <Link to="orders"><Stat label="Active orders" value={data.counts.active_orders} icon={Package} tone="violet" /></Link>
        <Link to="orders"><Stat label="Completed" value={data.counts.completed_orders} icon={CheckCircle2} tone="green" /></Link>
      </div>
      <Card className="mb-6"><CardHeader title="Recently contacted shops" subtitle="Pick up where you left off" icon={Clock} />
        {data.recent_shops.length ? <ul className="divide-y divide-slate-100">{data.recent_shops.map(c => (
          <li key={c.code}><Link to={`/app/chats/${c.code}`} className="flex items-center gap-3 px-5 py-3 hover:bg-slate-50">
            <ShopAvatar shop={c.shop} size="h-10 w-10" />
            <div className="min-w-0 flex-1"><p className="font-medium">{c.shop.name}</p><p className="truncate text-sm text-slate-500">{c.last_message}</p></div>
            <span className="shrink-0 text-xs text-slate-400">{fmtTime(c.last_contacted_at)}</span></Link></li>))}</ul>
          : <Empty icon={MessageSquare} title="You haven't contacted any shop yet" text="Open a shop below or in Explore Shops and start a chat." />}
      </Card>
      <div className="mb-3 flex items-end justify-between">
        <div><h2 className="font-semibold">Nearby shops</h2>
          <p className="text-xs text-slate-500">{data.nearby_basis ? `Based on ${data.nearby_basis}${data.nearby_basis.startsWith('PIN') ? ' (matched by PIN/postal region, not exact distance)' : ''}` : 'Add your city or PIN code in Profile to see nearby shops.'}</p></div>
        <Link to="shops" className="text-sm font-medium text-indigo-600">Explore all →</Link>
      </div>
      {data.nearby.length ? <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{data.nearby.map(s => <ShopCard key={s.slug} s={s} onChat={start} busy={busy} />)}</div>
        : <Card><Empty icon={MapPin} title={data.nearby_basis ? 'No shops found near you yet' : 'Location not set'} text={data.nearby_basis ? 'Try Explore Shops to see every shop.' : 'Go to Profile and add your city or PIN code, or use "Near me" in Explore Shops.'} /></Card>}
    </>
  )
}

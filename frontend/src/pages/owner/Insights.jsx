import { useState } from 'react'
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, Legend } from 'recharts'
import { Sparkles, Send, IndianRupee, Wallet, AlertCircle, ClipboardList, CheckCircle2, Info } from 'lucide-react'
import { api, inr } from '../../api'
import { Button, Card, CardHeader, ErrorBox, Spinner, Stat, useLoad } from '../../components/ui'

const PRESETS = [['today', 'Today'], ['this_week', 'This week'], ['this_month', 'This month'], ['last_month', 'Last month'],
  ['last_30_days', 'Last 30 days'], ['this_year', 'This year'], ['all_time', 'All time']]
const EXAMPLES = ['What were my total sales this month?', 'Which product was ordered most?', 'Which orders are delayed?',
  'Which customers have pending payments?', 'Which product generated the highest revenue?', 'Which materials are running low?',
  'How many orders were completed this week?', 'What is my current pending payment amount?']

export default function Insights() {
  const [per, setPer] = useState('this_month'), [custom, setCustom] = useState({ start: '', end: '' })
  const qs = per === 'custom' && custom.start && custom.end ? `start=${custom.start}&end=${custom.end}` : `period=${per === 'custom' ? 'this_month' : per}`
  const { data, loading, error } = useLoad(() => api(`/api/owner/insights/summary?${qs}`, { auth: true }), [qs])
  const [q, setQ] = useState(''), [ans, setAns] = useState(null), [asking, setAsking] = useState(false), [askErr, setAskErr] = useState(null)
  const ask = async (question) => {
    const text = (question ?? q).trim(); if (!text) return
    setQ(text); setAsking(true); setAskErr(null)
    try { setAns(await api('/api/owner/insights/ask', { method: 'POST', auth: true, body: { question: text, ...(data ? { start: data.period.from, end: data.period.to } : {}) } })) }
    catch (e) { setAskErr(e.message) } finally { setAsking(false) }
  }
  return (
    <div className="mb-8">
      <Card className="mb-4 p-5">
        <div className="mb-3 flex items-center gap-2"><div className="rounded-lg bg-violet-50 p-1.5 text-violet-600"><Sparkles className="h-4 w-4" /></div>
          <div><h2 className="font-semibold">Ask about your business</h2><p className="text-xs text-slate-500">Answers come from your shop's own records. The AI only picks which report to run; it never makes up numbers.</p></div></div>
        <form onSubmit={e => { e.preventDefault(); ask() }} className="flex gap-2"><input className="input" maxLength={300} placeholder="e.g. Which customers have pending payments?" value={q} onChange={e => setQ(e.target.value)} />
          <Button loading={asking}><Send className="h-4 w-4" />Ask</Button></form>
        <div className="mt-2 flex flex-wrap gap-1.5">{EXAMPLES.map(x => <button key={x} onClick={() => ask(x)} className="rounded-full border border-slate-200 px-2.5 py-1 text-xs text-slate-600 hover:border-violet-300 hover:text-violet-700">{x}</button>)}</div>
        <div className="mt-3"><ErrorBox error={askErr} /></div>
        {ans && <div className="fade-in mt-3 rounded-lg bg-violet-50 p-4">
          <p className="text-sm text-slate-800">{ans.answer}</p>
          <p className="mt-2 flex items-center gap-1 text-[11px] text-slate-500"><Info className="h-3 w-3" />{ans.tool ? <>Report: {ans.tool_label} · Period: {ans.period?.label} · </> : null}{ans.mode === 'ai' ? 'Question understood by AI' : 'Question matched by keywords (Demo Mode)'}</p>
          {Array.isArray(ans.data) && ans.data.length > 0 && ans.tool !== 'total_sales' && ans.tool !== 'payments_received' && ans.tool !== 'orders_created' &&
            <div className="mt-2 max-h-56 overflow-auto rounded bg-white"><table className="w-full text-xs"><thead><tr>{Object.keys(ans.data[0]).filter(k => !k.endsWith('_id') && k !== 'id').map(k => <th key={k} className="px-2 py-1 text-left font-medium capitalize text-slate-500">{k.replace('_', ' ')}</th>)}</tr></thead>
              <tbody>{ans.data.map((r, i) => <tr key={i} className="border-t border-slate-100">{Object.entries(r).filter(([k]) => !k.endsWith('_id') && k !== 'id').map(([k, v]) => <td key={k} className="px-2 py-1">{typeof v === 'number' && /balance|revenue|amount/.test(k) ? inr(v) : String(v)}</td>)}</tr>)}</tbody></table></div>}
        </div>}
      </Card>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        {PRESETS.map(([k, l]) => <button key={k} onClick={() => setPer(k)} className={`rounded-lg px-3 py-1.5 text-xs font-medium ${per === k ? 'bg-indigo-600 text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50'}`}>{l}</button>)}
        <button onClick={() => setPer('custom')} className={`rounded-lg px-3 py-1.5 text-xs font-medium ${per === 'custom' ? 'bg-indigo-600 text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200'}`}>Custom</button>
        {per === 'custom' && <><input type="date" className="input w-auto py-1" value={custom.start} onChange={e => setCustom({ ...custom, start: e.target.value })} /><span className="text-xs">to</span><input type="date" className="input w-auto py-1" value={custom.end} onChange={e => setCustom({ ...custom, end: e.target.value })} /></>}
      </div>
      {loading ? <Spinner /> : error ? <ErrorBox error={error} /> : <>
        <p className="mb-3 text-sm text-slate-600">Period: <b>{data.label}</b> ({data.period.from} to {data.period.to})</p>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
          <Stat label="Revenue (approved orders)" value={inr(data.revenue)} icon={IndianRupee} tone="green" hint={`${data.revenue_orders} order(s)`} />
          <Stat label="Payments received" value={inr(data.payments_received)} icon={Wallet} hint={data.refunds ? `after ${inr(data.refunds)} refunds` : 'money actually recorded'} />
          <Stat label="Outstanding today" value={inr(data.outstanding_now)} icon={AlertCircle} tone="amber" hint="all approved orders" />
          <Stat label="New orders" value={data.orders_created} icon={ClipboardList} tone="sky" />
          <Stat label="Completed" value={data.orders_completed} icon={CheckCircle2} tone="green" />
        </div>
        <Card className="mt-4"><CardHeader title="Revenue vs payments received" subtitle="Per day in the selected period" />
          <div className="h-64 p-4">{data.daily.length ? <ResponsiveContainer><BarChart data={data.daily}><CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
            <XAxis dataKey="day" tick={{ fontSize: 11, fill: '#64748b' }} tickFormatter={d => d.slice(5)} axisLine={false} tickLine={false} />
            <YAxis tick={{ fontSize: 11, fill: '#64748b' }} width={55} tickFormatter={v => '₹' + (v >= 1000 ? (v / 1000).toFixed(0) + 'k' : v)} axisLine={false} tickLine={false} />
            <Tooltip formatter={(v) => inr(v)} /><Legend wrapperStyle={{ fontSize: 12 }} />
            <Bar dataKey="revenue" name="Revenue" fill="#6366f1" radius={[3, 3, 0, 0]} /><Bar dataKey="received" name="Received" fill="#10b981" radius={[3, 3, 0, 0]} /></BarChart></ResponsiveContainer>
            : <p className="py-16 text-center text-sm text-slate-400">No sales or payments in this period.</p>}</div>
          <p className="border-t border-slate-100 px-5 py-2 text-[11px] text-slate-500">{data.definitions.revenue}. {data.definitions.payments_received}. {data.definitions.outstanding_now}.</p></Card>
      </>}
    </div>
  )
}

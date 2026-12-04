import { useEffect, useState } from 'react'
import { Bot, ClipboardCheck, ListChecks, MessageSquare, Calculator, Boxes, CalendarClock, FolderKanban, RefreshCw, ArrowDown } from 'lucide-react'
import { api, fmtTime } from '../../api'
import { Button, Card, CardHeader, Empty, ErrorBox, PageHeader, Spinner, useLoad } from '../../components/ui'

const AGENTS = {
  'Order Intake Agent': [ClipboardCheck, 'bg-sky-50 text-sky-600'], 'Requirement Collection Agent': [ListChecks, 'bg-indigo-50 text-indigo-600'],
  'Customer Communication Agent': [MessageSquare, 'bg-violet-50 text-violet-600'], 'Quotation Agent': [Calculator, 'bg-emerald-50 text-emerald-600'],
  'Inventory Management Agent': [Boxes, 'bg-amber-50 text-amber-600'], 'Production Scheduling Agent': [CalendarClock, 'bg-cyan-50 text-cyan-600'],
  'Order Management Agent': [FolderKanban, 'bg-pink-50 text-pink-600'],
}

export function ActivityFeed({ events, compact }) {
  if (!events?.length) return <Empty icon={Bot} title="No agent activity yet" text="Start an order in the customer portal and watch the agents work here." />
  return (
    <ul className={`divide-y divide-slate-100 ${compact ? 'max-h-96 overflow-y-auto' : ''}`}>
      {events.map(e => { const [Icon, tone] = AGENTS[e.agent] || [Bot, 'bg-slate-100 text-slate-600']
        return <li key={e.id} className="flex gap-3 px-5 py-3">
          <div className={`mt-0.5 h-fit rounded-lg p-1.5 ${tone}`}><Icon className="h-4 w-4" /></div>
          <div className="min-w-0 flex-1"><p className="text-sm"><span className="font-medium">{e.agent}</span> <span className="text-slate-600">{e.action}</span></p>
            <p className="text-xs text-slate-400">{e.order_ref && <>{e.order_ref} · </>}{fmtTime(e.at)} · run {e.run_id}{e.detail?.mode && <> · {e.detail.mode === 'ai' ? 'LLM' : 'Demo Mode'}</>}</p></div>
        </li> })}
    </ul>
  )
}

const FLOW = ['Order Intake', 'Requirement Collection', '◇ route', 'Quotation (pricing engine)', 'Inventory check', 'Production scheduling', 'Order management', 'Customer confirms', 'Owner approval (human)']

export default function Activity() {
  const { data, loading, error, reload } = useLoad(() => api('/api/owner/activity?limit=150', { auth: true }))
  const [auto, setAuto] = useState(true)
  useEffect(() => { if (!auto) return; const t = setInterval(() => reload(true), 5000); return () => clearInterval(t) }, [auto, reload])
  return (
    <>
      <PageHeader title="Agent activity" subtitle="Real events written by each LangGraph node while processing customer messages."
        action={<div className="flex items-center gap-3"><label className="flex items-center gap-1.5 text-sm text-slate-600"><input type="checkbox" checked={auto} onChange={e => setAuto(e.target.checked)} />Auto-refresh</label>
          <Button variant="secondary" size="sm" onClick={() => reload()}><RefreshCw className="h-3.5 w-3.5" />Refresh</Button></div>} />
      <div className="grid gap-6 lg:grid-cols-[1fr_300px]">
        <Card>{loading ? <Spinner /> : error ? <div className="p-4"><ErrorBox error={error} /></div> : <ActivityFeed events={data.events} />}</Card>
        <Card className="h-fit"><CardHeader title="Workflow graph" subtitle="LangGraph orchestration" />
          <div className="flex flex-col items-center gap-1 p-4">{FLOW.map((s, i) => <div key={s} className="flex flex-col items-center">
            <div className={`rounded-lg border px-3 py-1.5 text-center text-xs font-medium ${s.startsWith('◇') ? 'border-amber-300 bg-amber-50 text-amber-800' : s.includes('human') ? 'border-emerald-300 bg-emerald-50 text-emerald-800' : 'border-indigo-200 bg-indigo-50 text-indigo-800'}`}>
              {s.startsWith('◇') ? 'Conditional route: missing → ask · conflict → clarify · complete → quote' : s}</div>
            {i < FLOW.length - 1 && <ArrowDown className="my-0.5 h-3.5 w-3.5 text-slate-300" />}</div>)}
            <p className="mt-3 text-center text-[11px] text-slate-500">Pricing, inventory and scheduling are deterministic backend tools. The LLM (AI Mode) only extracts details and phrases questions.</p>
          </div></Card>
      </div>
    </>
  )
}

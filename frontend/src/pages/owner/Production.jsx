import { useState } from 'react'
import { ArrowRight, Eye, ChevronLeft, ChevronRight, AlertTriangle, Plus, Play, Check } from 'lucide-react'
import { api, fmtDate } from '../../api'
import { Badge, Button, Card, Empty, ErrorBox, Modal, PageHeader, Spinner, Tabs, useLoad } from '../../components/ui'
import OrderDetail from './OrderDetail'
import { useOwner } from './OwnerLayout'

export default function Production() {
  const { can } = useOwner()
  const [tab, setTab] = useState('board')
  return (
    <>
      <PageHeader title="Production management" subtitle="Move orders through production, plan tasks and machines. Customers see each status update." />
      <Tabs value={tab} onChange={setTab} tabs={[['board', 'Order board'], ['calendar', 'Calendar & tasks'], ['machines', 'Machines']]} />
      {tab === 'board' ? <Board /> : tab === 'calendar' ? <Calendar /> : <Machines canEdit={can('manage_machines')} />}
    </>
  )
}

const iso = (d) => d.toISOString().slice(0, 10)
const addDays = (s, n) => { const d = new Date(s + 'T00:00'); d.setDate(d.getDate() + n); return d.toLocaleDateString('en-CA') }

function Calendar() {
  const { can, toast } = useOwner()
  const [start, setStart] = useState(new Date().toLocaleDateString('en-CA')), [days, setDays] = useState(7)
  const { data, loading, error, reload } = useLoad(() => api(`/api/owner/production/calendar?start=${start}&days=${days}`, { auth: true }), [start, days])
  const [edit, setEdit] = useState(null), [busy, setBusy] = useState(null)
  const plan = can('manage_schedule')
  const patch = async (t, body, msg) => {
    setBusy(t.id)
    try { await api(`/api/owner/production/tasks/${t.id}`, { method: 'PATCH', auth: true, body }); toast(msg); reload(true) }
    catch (e) { toast(e.message, 'error') } finally { setBusy(null) }
  }
  return (
    <>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Button size="sm" variant="secondary" onClick={() => setStart(addDays(start, -days))}><ChevronLeft className="h-4 w-4" /></Button>
        <input type="date" className="input w-auto py-1" value={start} onChange={e => e.target.value && setStart(e.target.value)} />
        <Button size="sm" variant="secondary" onClick={() => setStart(addDays(start, days))}><ChevronRight className="h-4 w-4" /></Button>
        <select className="input w-auto py-1" value={days} onChange={e => setDays(+e.target.value)}><option value={1}>Day</option><option value={7}>Week</option><option value={14}>2 weeks</option></select>
        <Button size="sm" variant="ghost" onClick={() => setStart(new Date().toLocaleDateString('en-CA'))}>Today</Button>
        {data && <span className="text-xs text-slate-500">Capacity from {data.capacity_source}. {data.note}</span>}
      </div>
      {loading ? <Spinner /> : error ? <ErrorBox error={error} /> : <>
        {data.conflicts.length > 0 && <Card className="mb-4 border-amber-200 p-4"><p className="mb-2 flex items-center gap-1.5 text-sm font-semibold text-amber-800"><AlertTriangle className="h-4 w-4" />{data.conflicts.length} scheduling conflict(s)</p>
          <ul className="space-y-1 text-sm text-amber-900">{data.conflicts.map((c, i) => <li key={i}>• {c.message}</li>)}</ul></Card>}
        <div className={`grid gap-3 ${days === 1 ? '' : 'md:grid-cols-2 xl:grid-cols-4'}`}>
          {data.days.map(d => { const pct = d.capacity ? Math.round(100 * d.booked / d.capacity) : 0
            return <Card key={d.day} className={`p-3 ${!d.working ? 'opacity-60' : ''}`}>
              <div className="mb-2 flex items-center justify-between"><p className="text-sm font-semibold">{new Date(d.day + 'T00:00').toLocaleDateString('en-IN', { weekday: 'short', day: '2-digit', month: 'short' })}</p>
                <span className={`text-xs ${pct > 100 ? 'font-semibold text-rose-600' : pct > 80 ? 'text-amber-600' : 'text-slate-500'}`}>{d.working ? `${d.booked}/${d.capacity} min` : 'Closed'}</span></div>
              <div className="mb-2 h-1.5 rounded-full bg-slate-100"><div className={`h-full rounded-full ${pct > 100 ? 'bg-rose-500' : pct > 80 ? 'bg-amber-500' : 'bg-emerald-500'}`} style={{ width: `${Math.min(pct, 100)}%` }} /></div>
              <div className="space-y-2">{d.tasks.length ? d.tasks.map(t => (
                <div key={t.id} className={`rounded-lg border p-2 text-xs ${t.late ? 'border-rose-200 bg-rose-50/50' : 'border-slate-200'}`}>
                  <div className="flex items-center justify-between gap-1"><span className="font-semibold">{t.order}</span><div className="flex gap-1">{t.priority === 'urgent' && <Badge>urgent</Badge>}<Badge>{t.status}</Badge></div></div>
                  <p className="text-slate-600">{t.stage} · {t.quantity} {t.product} · {t.minutes} min</p>
                  <p className="text-slate-500">{t.machine || 'No machine'} · {t.assignee || 'Unassigned'}</p>
                  <p className={t.late ? 'text-rose-600' : 'text-slate-400'}>Due {t.due}{t.late && ' (task is after due date)'}</p>
                  <div className="mt-1.5 flex flex-wrap gap-1">
                    {t.status === 'Scheduled' && <Button size="sm" variant="secondary" loading={busy === t.id} onClick={() => patch(t, { status: 'In Progress' }, 'Task started')}><Play className="h-3 w-3" />Start</Button>}
                    {t.status === 'In Progress' && <Button size="sm" variant="success" loading={busy === t.id} onClick={() => patch(t, { status: 'Done' }, 'Task done')}><Check className="h-3 w-3" />Done</Button>}
                    {plan && t.status !== 'Done' && <Button size="sm" variant="ghost" onClick={() => setEdit(t)}>Plan</Button>}
                  </div>
                </div>)) : <p className="py-2 text-center text-xs text-slate-400">No tasks</p>}</div>
            </Card> })}
        </div>
        {edit && <PlanModal t={edit} data={data} onClose={() => setEdit(null)} onSave={(body) => { patch(edit, body, 'Task updated'); setEdit(null) }} />}
      </>}
    </>
  )
}

function PlanModal({ t, data, onClose, onSave }) {
  const [f, setF] = useState({ day: t.day, machine_id: t.machine_id || '', assignee_id: t.assignee_id || '', stage: t.stage })
  const save = () => onSave({ day: f.day, stage: f.stage, ...(f.machine_id ? { machine_id: +f.machine_id } : { clear_machine: true }), ...(f.assignee_id ? { assignee_id: +f.assignee_id } : { clear_assignee: true }) })
  return (
    <Modal open onClose={onClose} title={`Plan task · ${t.order}`}>
      <div className="space-y-3">
        <div className="grid grid-cols-2 gap-3">
          <div><label className="label">Day</label><input type="date" className="input" min={new Date().toLocaleDateString('en-CA')} value={f.day} onChange={e => setF({ ...f, day: e.target.value })} /></div>
          <div><label className="label">Stage</label><select className="input" value={f.stage} onChange={e => setF({ ...f, stage: e.target.value })}>{['Design', 'Printing', 'Lamination', 'Cutting', 'Folding', 'Packing'].map(x => <option key={x}>{x}</option>)}</select></div>
          <div><label className="label">Machine</label><select className="input" value={f.machine_id} onChange={e => setF({ ...f, machine_id: e.target.value })}><option value="">None</option>{data.machines.map(m => <option key={m.id} value={m.id}>{m.name}</option>)}</select></div>
          <div><label className="label">Employee</label><select className="input" value={f.assignee_id} onChange={e => setF({ ...f, assignee_id: e.target.value })}><option value="">Unassigned</option>{data.employees.map(m => <option key={m.id} value={m.id}>{m.name}</option>)}</select></div>
        </div>
        <p className="text-xs text-slate-500">Due {t.due}. Moving a task after the due date will show a conflict; it won't change the date promised to the customer.</p>
        <div className="flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={save}>Save</Button></div>
      </div>
    </Modal>
  )
}

function Machines({ canEdit }) {
  const { toast } = useOwner()
  const { data, loading, error, reload } = useLoad(() => api('/api/owner/machines', { auth: true }))
  const [f, setF] = useState(null)
  const save = async () => {
    try { await api(f.id ? `/api/owner/machines/${f.id}` : '/api/owner/machines', { method: f.id ? 'PUT' : 'POST', auth: true, body: { name: f.name, kind: f.kind, daily_minutes: +f.daily_minutes, active: f.active } }); toast('Machine saved'); setF(null); reload(true) }
    catch (e) { toast(e.message, 'error') }
  }
  if (loading) return <Spinner />
  if (error) return <ErrorBox error={error} />
  return (
    <>
      <div className="mb-4 flex items-center justify-between"><p className="text-sm text-slate-600">Daily printing capacity: <b>{data.capacity} min</b> (from {data.capacity_source}). Only active <b>Printer</b> machines count toward capacity.</p>
        {canEdit && <Button onClick={() => setF({ name: '', kind: 'Printer', daily_minutes: 480, active: true })}><Plus className="h-4 w-4" />Add machine</Button>}</div>
      <Card>{data.machines.length ? <table className="w-full"><thead className="bg-slate-50"><tr>{['Machine', 'Type', 'Minutes per day', 'Status', ''].map(h => <th key={h} className="th">{h}</th>)}</tr></thead>
        <tbody className="divide-y divide-slate-100">{data.machines.map(m => <tr key={m.id}><td className="td font-medium">{m.name}</td><td className="td">{m.kind}</td><td className="td">{m.daily_minutes}</td>
          <td className="td">{m.active ? <Badge>In Stock</Badge> : <Badge>Cancelled</Badge>}</td><td className="td">{canEdit && <Button size="sm" variant="secondary" onClick={() => setF(m)}>Edit</Button>}</td></tr>)}</tbody></table>
        : <Empty title="No machines yet" text="Without machines, scheduling uses the daily capacity from Pricing > Business settings." />}</Card>
      {f && <Modal open onClose={() => setF(null)} title={f.id ? 'Edit machine' : 'Add machine'}>
        <div className="space-y-3">
          <div><label className="label">Name</label><input className="input" value={f.name} onChange={e => setF({ ...f, name: e.target.value })} /></div>
          <div className="grid grid-cols-2 gap-3"><div><label className="label">Type</label><select className="input" value={f.kind} onChange={e => setF({ ...f, kind: e.target.value })}>{['Printer', 'Finishing', 'Cutting', 'Other'].map(k => <option key={k}>{k}</option>)}</select></div>
            <div><label className="label">Working minutes per day</label><input type="number" min={30} max={1440} className="input" value={f.daily_minutes} onChange={e => setF({ ...f, daily_minutes: e.target.value })} /></div></div>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.active} onChange={e => setF({ ...f, active: e.target.checked })} />Active</label>
          <div className="flex justify-end gap-2"><Button variant="secondary" onClick={() => setF(null)}>Cancel</Button><Button onClick={save} disabled={f.name.trim().length < 2}>Save</Button></div>
        </div></Modal>}
    </>
  )
}

const LABEL = { 'In Production': 'Start production', 'Quality Check': 'Send to QC', 'Ready for Collection': 'Mark ready',
  'Dispatched': 'Out for delivery', 'Delivered': 'Delivered', 'Completed': 'Complete', 'Approved for Production': 'Design done', 'In Production ': 'Back to production' }

function Board() {
  const { toast } = useOwner()
  const { data, loading, error, reload } = useLoad(() => api('/api/owner/production', { auth: true }))
  const [busy, setBusy] = useState(null), [view, setView] = useState(null)
  const move = async (o, status) => {
    setBusy(o.id + status)
    try { await api(`/api/owner/orders/${o.id}/status`, { method: 'POST', auth: true, body: { status } }); toast(`${o.order_code} → ${status}`); reload(true) }
    catch (e) { toast(e.message, 'error') } finally { setBusy(null) }
  }
  if (loading) return <Spinner />
  if (error) return <ErrorBox error={error} />
  return (
    <>

      <div className="flex gap-4 overflow-x-auto pb-4">
        {data.columns.map(col => (
          <div key={col.status} className="w-64 shrink-0">
            <div className="mb-2 flex items-center justify-between px-1"><p className="text-sm font-semibold text-slate-700">{col.status}</p><span className="rounded-full bg-slate-200 px-2 text-xs font-medium text-slate-600">{col.orders.length}</span></div>
            <div className="min-h-32 space-y-2 rounded-xl bg-slate-100/70 p-2">
              {col.orders.map(o => (
                <Card key={o.id} className="fade-in p-3">
                  <div className="flex items-start justify-between"><p className="text-sm font-semibold">{o.order_code}</p><button onClick={() => setView(o.id)} className="text-slate-400 hover:text-indigo-600"><Eye className="h-4 w-4" /></button></div>
                  <p className="text-xs text-slate-600">{o.quantity?.toLocaleString('en-IN')} {o.product}</p>
                  <p className="text-xs text-slate-500">{o.customer_name}</p>
                  <p className="mt-1 text-xs">Due <b>{fmtDate(o.approved_deadline)}</b></p>
                  <div className="mt-2 h-1.5 rounded-full bg-slate-100"><div className="h-full rounded-full bg-indigo-500" style={{ width: `${o.progress}%` }} /></div>
                  <p className="text-[11px] text-slate-400">{o.fulfilment === 'delivery' ? 'Delivery' : 'Pickup'}{o.priority === 'urgent' && ' · URGENT'}</p>
                  <div className="mt-2 flex flex-wrap gap-1">{(data.next[col.status] || []).filter(n => o.fulfilment === 'delivery' || !['Dispatched', 'Delivered'].includes(n)).map(n => (
                    <Button key={n} size="sm" variant={n === 'In Production' && col.status === 'Quality Check' ? 'ghost' : 'secondary'} loading={busy === o.id + n} onClick={() => move(o, n)}>
                      {n === 'In Production' && col.status === 'Quality Check' ? 'Rework' : (LABEL[n] || n)}<ArrowRight className="h-3 w-3" /></Button>))}</div>
                </Card>))}
              {!col.orders.length && <p className="py-6 text-center text-xs text-slate-400">No orders</p>}
            </div>
          </div>))}
      </div>
      <Card className="mt-2 p-5">
        <p className="mb-3 text-sm font-semibold">Capacity (next 10 working days)</p>
        <div className="flex items-end gap-2">{data.capacity.map(c => (
          <div key={c.day} className="flex flex-1 flex-col items-center gap-1">
            <span className="text-[10px] text-slate-500">{c.utilisation}%</span>
            <div className="flex h-24 w-full items-end rounded bg-slate-100"><div className={`w-full rounded ${c.utilisation > 85 ? 'bg-rose-400' : c.utilisation > 60 ? 'bg-amber-400' : 'bg-emerald-400'}`} style={{ height: `${Math.min(c.utilisation, 100)}%` }} /></div>
            <span className="text-[10px] text-slate-500">{new Date(c.day + 'T00:00').toLocaleDateString('en-IN', { day: '2-digit', month: 'short' })}</span></div>))}</div>
      </Card>
      <OrderDetail id={view} onClose={() => setView(null)} />
    </>
  )
}

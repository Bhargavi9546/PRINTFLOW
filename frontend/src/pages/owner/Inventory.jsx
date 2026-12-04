import { useState } from 'react'
import { Plus, AlertTriangle, Truck, PackageCheck, X } from 'lucide-react'
import { api, fmtTime, fmtDate, inr } from '../../api'
import { Badge, Button, Card, CardHeader, Empty, ErrorBox, Modal, PageHeader, Spinner, Stat, Tabs, useLoad } from '../../components/ui'
import { useOwner } from './OwnerLayout'

function Stock() {
  const { toast, can } = useOwner()
  const isOwner = can('manage_inventory')
  const { data, loading, error, reload } = useLoad(() => api('/api/owner/inventory', { auth: true }))
  const [adding, setAdding] = useState(false), [delta, setDelta] = useState({})
  const update = async (item) => {
    const add = Number(delta[item.id]); if (!add) return
    try { await api(`/api/owner/inventory/${item.id}`, { method: 'PATCH', auth: true, body: { add } }); setDelta({ ...delta, [item.id]: '' }); toast(`${item.name} updated`); reload(true) }
    catch (e) { toast(e.message, 'error') }
  }
  if (loading) return <Spinner />
  if (error) return <ErrorBox error={error} />
  return (
    <>
      {isOwner && <div className="mb-4 flex justify-end"><Button onClick={() => setAdding(true)}><Plus className="h-4 w-4" />Add material</Button></div>}
      {data.alerts.length > 0 && <Card className="mb-5 border-amber-200">
        <CardHeader title={`${data.alerts.length} low-stock alert(s)`} subtitle="Suggested replenishment" icon={AlertTriangle} />
        <div className="grid gap-2 p-4 md:grid-cols-2">{data.alerts.map(a => <div key={a.id} className="flex items-center justify-between rounded-lg bg-amber-50 px-3 py-2 text-sm">
          <span><b>{a.name}</b> · {a.quantity} {a.unit} left</span><span className="text-xs text-amber-800">{a.suggestion}</span></div>)}</div></Card>}
      <Card className="overflow-x-auto">
        <table className="w-full">
          <thead className="bg-slate-50"><tr>{['Material', 'Type', 'GSM / spec', 'Available', 'Minimum', 'Status', 'Update stock (+/-)'].map(h => <th key={h} className="th">{h}</th>)}</tr></thead>
          <tbody className="divide-y divide-slate-100">{data.items.map(i => (
            <tr key={i.id} className="hover:bg-slate-50/60">
              <td className="td"><p className="font-medium">{i.name}</p><p className="text-xs text-slate-400">Updated {fmtTime(i.updated_at)}</p></td>
              <td className="td capitalize">{i.material_type}</td><td className="td">{i.gsm ? `${i.gsm} GSM` : i.specification}</td>
              <td className="td font-medium">{i.quantity.toLocaleString('en-IN')} {i.unit}</td><td className="td text-slate-500">{i.min_level} {i.unit}</td>
              <td className="td"><Badge>{i.status}</Badge></td>
              <td className="td"><div className="flex gap-1.5"><input type="number" className="input w-24 py-1" placeholder="+500" value={delta[i.id] ?? ''} onChange={e => setDelta({ ...delta, [i.id]: e.target.value })} />
                <Button size="sm" variant="secondary" onClick={() => update(i)} disabled={!Number(delta[i.id])}>Apply</Button></div></td>
            </tr>))}</tbody>
        </table>
      </Card>
      {adding && <AddModal onClose={() => setAdding(false)} onDone={() => { setAdding(false); toast('Material added'); reload(true) }} />}
    </>
  )
}

export default function Inventory() {
  const [tab, setTab] = useState('stock')
  return (
    <>
      <PageHeader title="Inventory" subtitle="Stock used by the Inventory Agent for every quotation, plus your suppliers and purchases." />
      <Tabs value={tab} onChange={setTab} tabs={[['stock', 'Stock'], ['suppliers', 'Suppliers'], ['purchases', 'Purchases']]} />
      {tab === 'stock' ? <Stock /> : tab === 'suppliers' ? <Suppliers /> : <Purchases />}
    </>
  )
}

function Suppliers() {
  const { can, toast } = useOwner()
  const { data, loading, error, reload } = useLoad(() => api('/api/owner/suppliers', { auth: true }))
  const [f, setF] = useState(null)
  const save = async () => {
    const body = Object.fromEntries(['name', 'contact_person', 'phone', 'email', 'address', 'notes'].map(k => [k, (f[k] || '').trim() || null]))
    try { await api(f.id ? `/api/owner/suppliers/${f.id}` : '/api/owner/suppliers', { method: f.id ? 'PUT' : 'POST', auth: true, body: { ...body, name: f.name, active: f.active ?? true } }); toast('Supplier saved'); setF(null); reload(true) }
    catch (e) { toast(e.message, 'error') }
  }
  if (loading) return <Spinner />
  if (error) return <ErrorBox error={error} />
  return (
    <>
      {can('manage_suppliers') && <div className="mb-4 flex justify-end"><Button onClick={() => setF({ name: '' })}><Plus className="h-4 w-4" />Add supplier</Button></div>}
      {data.suppliers.length ? <div className="grid gap-4 md:grid-cols-2">{data.suppliers.map(s => (
        <Card key={s.id} className="p-4"><div className="flex items-start justify-between"><div><p className="font-semibold">{s.name}</p>
          <p className="text-xs text-slate-500">{[s.contact_person, s.phone, s.email].filter(Boolean).join(' · ') || 'No contact details'}</p>{s.address && <p className="text-xs text-slate-500">{s.address}</p>}</div>
          {can('manage_suppliers') && <Button size="sm" variant="ghost" onClick={() => setF(s)}>Edit</Button>}</div>
          <p className="mt-2 text-sm">Total purchases received: <b>{inr(s.total_spent)}</b></p>
          <p className="mt-1 text-xs text-slate-500">Supplies: {s.materials.join(', ') || 'no linked materials'}</p></Card>))}</div>
        : <Card><Empty icon={Truck} title="No suppliers yet" text="Add the shops you buy paper, ink and lamination from." /></Card>}
      {f && <Modal open onClose={() => setF(null)} title={f.id ? 'Edit supplier' : 'Add supplier'}>
        <div className="space-y-3">{[['name', 'Supplier name *'], ['contact_person', 'Contact person'], ['phone', 'Phone'], ['email', 'Email'], ['address', 'Address'], ['notes', 'Notes']].map(([k, l]) =>
          <div key={k}><label className="label">{l}</label><input className="input" value={f[k] || ''} onChange={e => setF({ ...f, [k]: e.target.value })} /></div>)}
          <div className="flex justify-end gap-2"><Button variant="secondary" onClick={() => setF(null)}>Cancel</Button><Button disabled={(f.name || '').trim().length < 2} onClick={save}>Save</Button></div></div></Modal>}
    </>
  )
}

function Purchases() {
  const { can, toast } = useOwner()
  const { data, loading, error, reload } = useLoad(() => api('/api/owner/purchases', { auth: true }))
  const [creating, setCreating] = useState(false), [busy, setBusy] = useState(null)
  const act = async (p, what) => {
    const msg = what === 'receive' ? `Mark ${p.number} as received? This adds the quantities to your stock (only once).` : `Cancel ${p.number}?`
    if (!window.confirm(msg)) return
    setBusy(p.id + what)
    try { await api(`/api/owner/purchases/${p.id}/${what}`, { method: 'POST', auth: true }); toast(what === 'receive' ? 'Received. Stock updated.' : 'Purchase cancelled'); reload(true) }
    catch (e) { toast(e.message, 'error') } finally { setBusy(null) }
  }
  if (loading) return <Spinner />
  if (error) return <ErrorBox error={error} />
  const s = data.summary
  return (
    <>
      <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Pending purchases" value={s.pending} /><Stat label="Pending value" value={inr(s.pending_value)} tone="amber" />
        <Stat label="Spent this month" value={inr(s.spent_this_month)} tone="violet" /><Stat label="Spent (all time)" value={inr(s.spent_total)} tone="slate" /></div>
      {can('manage_suppliers') && <div className="mb-4 flex justify-end"><Button onClick={() => setCreating(true)}><Plus className="h-4 w-4" />New purchase order</Button></div>}
      <Card className="overflow-x-auto">{data.purchases.length ? <table className="w-full"><thead className="bg-slate-50"><tr>{['PO', 'Supplier', 'Items', 'Total', 'Status', 'Dates', ''].map(h => <th key={h} className="th">{h}</th>)}</tr></thead>
        <tbody className="divide-y divide-slate-100">{data.purchases.map(p => <tr key={p.id}>
          <td className="td font-medium">{p.number}</td><td className="td">{p.supplier}</td>
          <td className="td text-xs">{p.items.map((i, k) => <div key={k}>{i.quantity} {i.unit} {i.item} @ {inr(i.unit_cost)}</div>)}</td>
          <td className="td">{inr(p.total_cost)}</td><td className="td"><Badge>{p.status}</Badge></td>
          <td className="td text-xs text-slate-500">Ordered {fmtDate(p.created_at)} by {p.created_by}{p.received_at && <div>Received {fmtDate(p.received_at)} by {p.received_by}</div>}</td>
          <td className="td">{p.status === 'Pending' && <div className="flex gap-1">{can('receive_purchases') && <Button size="sm" variant="success" loading={busy === p.id + 'receive'} onClick={() => act(p, 'receive')}><PackageCheck className="h-3.5 w-3.5" />Received</Button>}
            {can('manage_suppliers') && <Button size="sm" variant="ghost" loading={busy === p.id + 'cancel'} onClick={() => act(p, 'cancel')}><X className="h-3.5 w-3.5" /></Button>}</div>}</td></tr>)}</tbody></table>
        : <Empty title="No purchase orders yet" />}</Card>
      {creating && <NewPO onClose={() => setCreating(false)} onDone={() => { setCreating(false); toast('Purchase order created'); reload(true) }} />}
    </>
  )
}

function NewPO({ onClose, onDone }) {
  const sup = useLoad(() => api('/api/owner/suppliers', { auth: true }))
  const inv = useLoad(() => api('/api/owner/inventory', { auth: true }))
  const [f, setF] = useState({ supplier_id: '', notes: '', items: [{ inventory_item_id: '', quantity: '', unit_cost: '' }] })
  const [err, setErr] = useState(null)
  if (sup.loading || inv.loading) return <Modal open onClose={onClose} title="New purchase order"><Spinner /></Modal>
  const setItem = (i, k, v) => setF({ ...f, items: f.items.map((x, j) => j === i ? { ...x, [k]: v } : x) })
  const total = f.items.reduce((a, x) => a + (+x.quantity || 0) * (+x.unit_cost || 0), 0)
  const save = async () => {
    setErr(null)
    try { await api('/api/owner/purchases', { method: 'POST', auth: true, body: { supplier_id: +f.supplier_id, notes: f.notes || null, items: f.items.map(x => ({ inventory_item_id: +x.inventory_item_id, quantity: +x.quantity, unit_cost: +x.unit_cost })) } }); onDone() }
    catch (e) { setErr(e.message) }
  }
  const valid = f.supplier_id && f.items.every(x => x.inventory_item_id && +x.quantity > 0 && x.unit_cost !== '' && +x.unit_cost >= 0)
  return (
    <Modal open onClose={onClose} wide title="New purchase order">
      <div className="space-y-3">
        <div><label className="label">Supplier</label><select className="input" value={f.supplier_id} onChange={e => setF({ ...f, supplier_id: e.target.value })}><option value="">Choose…</option>{sup.data.suppliers.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select></div>
        {f.items.map((x, i) => <div key={i} className="grid grid-cols-[1fr_110px_110px_auto] gap-2">
          <select className="input" value={x.inventory_item_id} onChange={e => { const it = inv.data.items.find(m => m.id === +e.target.value); setItem(i, 'inventory_item_id', e.target.value) }}><option value="">Material…</option>{inv.data.items.map(m => <option key={m.id} value={m.id}>{m.name} ({m.quantity} {m.unit})</option>)}</select>
          <input type="number" min={0} className="input" placeholder="Qty" value={x.quantity} onChange={e => setItem(i, 'quantity', e.target.value)} />
          <input type="number" min={0} step="0.01" className="input" placeholder="₹ / unit" value={x.unit_cost} onChange={e => setItem(i, 'unit_cost', e.target.value)} />
          <Button variant="ghost" disabled={f.items.length === 1} onClick={() => setF({ ...f, items: f.items.filter((_, j) => j !== i) })}><X className="h-4 w-4" /></Button></div>)}
        <Button size="sm" variant="secondary" onClick={() => setF({ ...f, items: [...f.items, { inventory_item_id: '', quantity: '', unit_cost: '' }] })}><Plus className="h-3.5 w-3.5" />Add item</Button>
        <input className="input" placeholder="Notes (optional)" value={f.notes} onChange={e => setF({ ...f, notes: e.target.value })} />
        <p className="text-sm">Total: <b>{inr(total)}</b></p>
        <ErrorBox error={err} />
        <div className="flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button disabled={!valid} onClick={save}>Create purchase order</Button></div>
      </div>
    </Modal>
  )
}

function AddModal({ onClose, onDone }) {
  const [f, setF] = useState({ name: '', material_type: 'paper', gsm: '', specification: '', quantity: '', unit: 'sheets', min_level: '', lamination_kind: 'matte', ink_kind: 'color' })
  const [err, setErr] = useState(null), [busy, setBusy] = useState(false)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setErr(null)
    try { await api('/api/owner/inventory', { method: 'POST', auth: true, body: { ...f, gsm: f.gsm ? Number(f.gsm) : null, quantity: Number(f.quantity), min_level: Number(f.min_level || 0) } }); onDone() }
    catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <Modal open onClose={onClose} title="Add material">
      <form onSubmit={submit} className="space-y-3">
        <div><label className="label">Name</label><input className="input" required value={f.name} onChange={set('name')} placeholder="e.g. Art Card 400 GSM" /></div>
        <div className="grid grid-cols-2 gap-3">
          <div><label className="label">Type</label><select className="input" value={f.material_type} onChange={set('material_type')}>{['paper', 'ink', 'lamination', 'finishing'].map(t => <option key={t}>{t}</option>)}</select></div>
          {f.material_type === 'paper' && <div><label className="label">GSM</label><input type="number" className="input" required value={f.gsm} onChange={set('gsm')} /></div>}
          {f.material_type === 'lamination' && <div><label className="label">Kind</label><select className="input" value={f.lamination_kind} onChange={set('lamination_kind')}><option value="matte">Matte</option><option value="gloss">Gloss</option></select></div>}
          {f.material_type === 'ink' && <div><label className="label">Kind</label><select className="input" value={f.ink_kind} onChange={set('ink_kind')}><option value="color">CMYK</option><option value="bw">Black</option></select></div>}
          <div><label className="label">Specification</label><input className="input" value={f.specification} onChange={set('specification')} /></div>
          <div><label className="label">Unit</label><input className="input" value={f.unit} onChange={set('unit')} /></div>
          <div><label className="label">Quantity</label><input type="number" className="input" required min={0} value={f.quantity} onChange={set('quantity')} /></div>
          <div><label className="label">Minimum level</label><input type="number" className="input" min={0} value={f.min_level} onChange={set('min_level')} /></div>
        </div>
        <ErrorBox error={err} />
        <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button loading={busy}>Add</Button></div>
      </form>
    </Modal>
  )
}

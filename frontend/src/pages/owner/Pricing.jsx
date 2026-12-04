import { useEffect, useState } from 'react'
import { Save, Plus, Calculator } from 'lucide-react'
import { api, inr } from '../../api'
import { Button, Card, CardHeader, ErrorBox, Modal, PageHeader, Spinner, useLoad } from '../../components/ui'
import { useOwner } from './OwnerLayout'

const CATS = ['printing', 'material', 'finishing', 'design', 'urgent', 'discount']

export default function Pricing() {
  const { toast, can } = useOwner()
  const isOwner = can('manage_pricing')
  const { data, loading, error, reload } = useLoad(() => api('/api/owner/pricing', { auth: true }))
  const [tab, setTab] = useState(0), [vals, setVals] = useState({}), [biz, setBiz] = useState({}), [saving, setSaving] = useState(false)
  const [addProduct, setAddProduct] = useState(false), [addRule, setAddRule] = useState(false)
  useEffect(() => { if (data) { setBiz(data.business); setVals(Object.fromEntries(data.products.flatMap(p => p.rules.map(r => [r.id, r.value])))) } }, [data])
  if (loading) return <Spinner />
  if (error) return <ErrorBox error={error} />
  const p = data.products[tab]
  const dirty = data.products.flatMap(x => x.rules).filter(r => Number(vals[r.id]) !== r.value)
  const bizDirty = Object.keys(data.business).some(k => Number(biz[k]) !== data.business[k])
  const save = async () => {
    setSaving(true)
    try {
      const r = await api('/api/owner/pricing', { method: 'PUT', auth: true, body: { rules: dirty.map(r => ({ id: r.id, value: Number(vals[r.id]) })), ...Object.fromEntries(Object.entries(biz).map(([k, v]) => [k, Number(v)])) } })
      toast(`Saved ${r.saved} change(s). New quotations use these rates.`); reload(true)
    } catch (e) { toast(e.message, 'error') } finally { setSaving(false) }
  }
  return (
    <>
      <PageHeader title="Pricing configuration" subtitle="The Quotation Agent prices every order from these saved rates. The AI never invents prices."
        action={isOwner && <div className="flex gap-2"><Button variant="secondary" onClick={() => setAddProduct(true)}><Plus className="h-4 w-4" />Add product</Button>
          <Button onClick={save} loading={saving} disabled={!dirty.length && !bizDirty}><Save className="h-4 w-4" />Save changes{dirty.length + (bizDirty ? 1 : 0) ? ` (${dirty.length + (bizDirty ? 1 : 0)})` : ''}</Button></div>} />
      <Card className="mb-5 p-5"><p className="mb-3 text-sm font-semibold">Business settings</p>
        <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
          {[['tax_percent', 'GST / tax (%)'], ['advance_percent', 'Advance required (%)'], ['daily_capacity_minutes', 'Daily press capacity (min)'], ['restock_lead_days', 'Restock lead time (days)']].map(([k, l]) =>
            <div key={k}><label className="label">{l}</label><input type="number" step="any" className="input" disabled={!isOwner} value={biz[k] ?? ''} onChange={e => setBiz({ ...biz, [k]: e.target.value })} /></div>)}
        </div></Card>
      <div className="mb-4 flex gap-1 border-b border-slate-200">{data.products.map((x, i) => <button key={x.id} onClick={() => setTab(i)}
        className={`border-b-2 px-4 py-2 text-sm font-medium ${tab === i ? 'border-indigo-600 text-indigo-700' : 'border-transparent text-slate-500 hover:text-slate-800'}`}>{x.name}</button>)}</div>
      <div className="grid gap-5 lg:grid-cols-[1fr_340px]">
        <Card>
          <CardHeader title={`${p.name} rates`} subtitle={`Options: ${Object.entries(p.options).map(([k, v]) => `${k}: ${v.join('/')}`).join(' · ')}`}
            action={isOwner && <Button size="sm" variant="secondary" onClick={() => setAddRule(true)}><Plus className="h-3.5 w-3.5" />Add charge</Button>} />
          {CATS.map(c => {
            const rules = p.rules.filter(r => r.category === c); if (!rules.length) return null
            return <div key={c} className="border-b border-slate-100 px-5 py-3 last:border-0">
              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">{c}</p>
              <div className="space-y-2">{rules.map(r => <div key={r.id} className="flex items-center justify-between gap-4">
                <span className="text-sm text-slate-700">{r.label}</span>
                <div className="flex items-center gap-1.5"><span className="text-xs text-slate-400">{r.key.includes('percent') ? '%' : r.key.includes('days') ? 'days' : r.key.includes('threshold') ? 'qty' : '₹'}</span>
                  <input type="number" step="any" min={0} disabled={!isOwner} className={`input w-28 py-1 text-right ${Number(vals[r.id]) !== r.value ? 'border-indigo-400 bg-indigo-50' : ''}`} value={vals[r.id] ?? ''} onChange={e => setVals({ ...vals, [r.id]: e.target.value })} /></div>
              </div>)}</div></div>
          })}
          <p className="px-5 py-3 text-xs text-slate-500">Production time: {p.setup_minutes} min setup + {p.minutes_per_100} min per 100 units · {p.units_per_sheet} units per press sheet</p>
        </Card>
        <QuoteCalculator product={p} />
      </div>
      {addProduct && <AddProduct onClose={() => setAddProduct(false)} onDone={() => { setAddProduct(false); toast('Product added'); reload(true) }} />}
      {addRule && <AddRule product={p} onClose={() => setAddRule(false)} onDone={() => { setAddRule(false); toast('Charge added'); reload(true) }} />}
    </>
  )
}

function QuoteCalculator({ product }) {
  const o = product.options
  const init = () => ({ quantity: 500, ...Object.fromEntries(Object.entries(o).map(([k, v]) => [k, v[0]])), urgent: false })
  const [s, setS] = useState(init), [res, setRes] = useState(null), [err, setErr] = useState(null)
  useEffect(() => { setS(init()); setRes(null) }, [product.id]) // eslint-disable-line
  const run = async () => {
    setErr(null)
    const d = new Date(); d.setDate(d.getDate() + (s.urgent ? 1 : 10))
    try { setRes(await api('/api/owner/pricing/preview', { method: 'POST', auth: true, body: { ...s, product: product.name, requested_deadline: d.toISOString().slice(0, 10) } })) }
    catch (e) { setErr(e.message) }
  }
  return (
    <Card className="h-fit"><CardHeader title="Test the pricing engine" subtitle="Uses the saved rates" icon={Calculator} />
      <div className="space-y-2 p-4">
        <div><label className="label">Quantity</label><input type="number" className="input" value={s.quantity} onChange={e => setS({ ...s, quantity: Number(e.target.value) })} /></div>
        {Object.entries(o).map(([k, v]) => <div key={k}><label className="label capitalize">{k.replace('_', ' ')}</label>
          <select className="input" value={s[k]} onChange={e => setS({ ...s, [k]: k === 'paper_gsm' ? Number(e.target.value) : e.target.value })}>{v.map(x => <option key={x}>{x}</option>)}</select></div>)}
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={s.urgent} onChange={e => setS({ ...s, urgent: e.target.checked })} />Urgent (due tomorrow)</label>
        <Button className="w-full" variant="secondary" onClick={run}>Calculate</Button>
        <ErrorBox error={err} />
        {res && <div className="fade-in mt-2 space-y-1 text-xs">{res.line_items.map((l, i) => <div key={i} className="flex justify-between"><span className="text-slate-600">{l.label}</span><span>{inr(l.amount)}</span></div>)}
          <div className="flex justify-between border-t border-slate-100 pt-1"><span>Tax {res.tax_percent}%</span><span>{inr(res.tax_amount)}</span></div>
          <div className="flex justify-between text-sm font-semibold"><span>Total</span><span className="text-indigo-700">{inr(res.total)}</span></div></div>}
      </div></Card>
  )
}

function AddRule({ product, onClose, onDone }) {
  const [f, setF] = useState({ key: '', label: '', category: 'finishing', value: '' }), [err, setErr] = useState(null)
  const submit = async (e) => {
    e.preventDefault(); setErr(null)
    try { await api(`/api/owner/pricing/products/${product.id}/rules`, { method: 'POST', auth: true, body: { ...f, value: Number(f.value) } }); onDone() } catch (e) { setErr(e.message) }
  }
  return (
    <Modal open onClose={onClose} title={`Add charge · ${product.name}`}>
      <form onSubmit={submit} className="space-y-3">
        <div><label className="label">Key (engine name)</label><input className="input" required pattern="[a-z0-9_]{3,60}" value={f.key} onChange={e => setF({ ...f, key: e.target.value })} placeholder="e.g. paper_400 for a new 400 GSM paper" />
          <p className="mt-1 text-xs text-slate-500">Engine keys: paper_&lt;gsm&gt;, base_charge, print_color_per_unit, print_bw_per_unit, double_sided_per_unit, lamination_matte_per_unit, lamination_gloss_per_unit, folding_per_unit, design_charge, urgent_percent, bulk_discount_percent. Adding paper_400 also adds 400 GSM as an option.</p></div>
        <div><label className="label">Label</label><input className="input" required value={f.label} onChange={e => setF({ ...f, label: e.target.value })} /></div>
        <div className="grid grid-cols-2 gap-3"><div><label className="label">Category</label><select className="input" value={f.category} onChange={e => setF({ ...f, category: e.target.value })}>{CATS.map(c => <option key={c}>{c}</option>)}</select></div>
          <div><label className="label">Value</label><input type="number" step="any" min={0} className="input" required value={f.value} onChange={e => setF({ ...f, value: e.target.value })} /></div></div>
        <ErrorBox error={err} />
        <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button>Add charge</Button></div>
      </form>
    </Modal>
  )
}

function AddProduct({ onClose, onDone }) {
  const [f, setF] = useState({ name: '', keywords: '', sizes: 'A4, A5', gsm_options: '130, 170', has_sides: true, has_lamination: false, has_folding: false,
    units_per_sheet: 2, setup_minutes: 30, minutes_per_100: 8, base_charge: 300, print_color_per_unit: 2, paper_price_per_unit: 1 })
  const [err, setErr] = useState(null), [busy, setBusy] = useState(false)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setErr(null)
    const list = (s) => s.split(',').map(x => x.trim()).filter(Boolean)
    try {
      await api('/api/owner/pricing/products', { method: 'POST', auth: true, body: { ...f, keywords: list(f.keywords || f.name), sizes: list(f.sizes), gsm_options: list(f.gsm_options).map(Number),
        units_per_sheet: Number(f.units_per_sheet), setup_minutes: Number(f.setup_minutes), minutes_per_100: Number(f.minutes_per_100), base_charge: Number(f.base_charge),
        print_color_per_unit: Number(f.print_color_per_unit), paper_price_per_unit: Number(f.paper_price_per_unit) } })
      onDone()
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <Modal open onClose={onClose} title="Add printing product">
      <form onSubmit={submit} className="space-y-3">
        <div className="grid grid-cols-2 gap-3">
          <div><label className="label">Product name</label><input className="input" required value={f.name} onChange={set('name')} placeholder="Posters" /></div>
          <div><label className="label">Chat keywords (comma separated)</label><input className="input" value={f.keywords} onChange={set('keywords')} placeholder="poster, posters" /></div>
          <div><label className="label">Sizes</label><input className="input" required value={f.sizes} onChange={set('sizes')} /></div>
          <div><label className="label">GSM options</label><input className="input" required value={f.gsm_options} onChange={set('gsm_options')} /></div>
          <div><label className="label">Base charge (₹)</label><input type="number" className="input" value={f.base_charge} onChange={set('base_charge')} /></div>
          <div><label className="label">Colour print per unit (₹)</label><input type="number" step="any" className="input" value={f.print_color_per_unit} onChange={set('print_color_per_unit')} /></div>
          <div><label className="label">Paper per unit (₹)</label><input type="number" step="any" className="input" value={f.paper_price_per_unit} onChange={set('paper_price_per_unit')} /></div>
          <div><label className="label">Units per press sheet</label><input type="number" step="any" className="input" value={f.units_per_sheet} onChange={set('units_per_sheet')} /></div>
          <div><label className="label">Setup minutes</label><input type="number" className="input" value={f.setup_minutes} onChange={set('setup_minutes')} /></div>
          <div><label className="label">Minutes per 100 units</label><input type="number" step="any" className="input" value={f.minutes_per_100} onChange={set('minutes_per_100')} /></div>
        </div>
        <div className="flex flex-wrap gap-4 text-sm">{[['has_sides', 'Single/double sided'], ['has_lamination', 'Lamination'], ['has_folding', 'Folding']].map(([k, l]) =>
          <label key={k} className="flex items-center gap-1.5"><input type="checkbox" checked={f[k]} onChange={set(k)} />{l}</label>)}</div>
        <ErrorBox error={err} />
        <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button loading={busy}>Add product</Button></div>
      </form>
    </Modal>
  )
}

import { useEffect, useState } from 'react'
import { Save, ExternalLink, LocateFixed, ImagePlus, Trash2 } from 'lucide-react'
import { api } from '../../api'
import { Button, Card, ErrorBox, PageHeader, Spinner, useLoad } from '../../components/ui'
import { useOwner } from './OwnerLayout'

const FIELDS = [['name', 'Shop name', 'text'], ['description', 'Description', 'area'], ['address', 'Street address', 'text'],
  ['city', 'City', 'text'], ['pincode', 'PIN code', 'text'], ['phone', 'Phone', 'text'], ['email', 'Email', 'email'],
  ['opening_hours', 'Opening hours (e.g. Mon–Sat, 9 AM – 8 PM)', 'text'], ['latitude', 'Latitude (optional, for distance)', 'number'],
  ['longitude', 'Longitude (optional)', 'number'], ['logo_url', 'Logo image URL (optional, https://…)', 'text']]

export default function ShopProfile() {
  const { toast, can } = useOwner()
  const isOwner = can('manage_profile')
  const { data, loading, error } = useLoad(() => api('/api/owner/shop-profile', { auth: true }))
  const [f, setF] = useState(null), [busy, setBusy] = useState(false), [err, setErr] = useState(null)
  useEffect(() => { if (data) setF(data) }, [data])
  if (loading || !f) return error ? <ErrorBox error={error} /> : <Spinner />
  const save = async (e) => {
    e.preventDefault(); setBusy(true); setErr(null)
    const body = Object.fromEntries(FIELDS.map(([k, , t]) => [k, t === 'number' ? (f[k] === '' || f[k] == null ? null : Number(f[k])) : (f[k] ?? '')]))
    body.listed = f.listed
    try { setF(await api('/api/owner/shop-profile', { method: 'PUT', auth: true, body })); toast('Shop profile saved') } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <>
      <PageHeader title="Shop profile" subtitle="What customers see in the PrintFlow marketplace. Your AI assistant only shares what you fill in here."
        action={<a href={`/app/shops/${f.slug}`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 text-sm font-medium text-indigo-600"><ExternalLink className="h-4 w-4" />View as customer</a>} />
      <Card className="max-w-3xl p-6">
        <form onSubmit={save} className="grid gap-4 sm:grid-cols-2">
          {FIELDS.map(([k, label, t]) => <div key={k} className={t === 'area' || k === 'address' ? 'sm:col-span-2' : ''}><label className="label">{label}</label>
            {t === 'area' ? <textarea className="input" rows={3} maxLength={1000} disabled={!isOwner} value={f[k] ?? ''} onChange={e => setF({ ...f, [k]: e.target.value })} />
              : <input className="input" type={t} step="any" disabled={!isOwner} required={k === 'name'} pattern={k === 'pincode' ? '\\d{6}' : undefined} value={f[k] ?? ''} onChange={e => setF({ ...f, [k]: e.target.value })} />}</div>)}
          <label className="flex items-center gap-2 text-sm sm:col-span-2"><input type="checkbox" disabled={!isOwner} checked={f.listed} onChange={e => setF({ ...f, listed: e.target.checked })} />Show my shop in the marketplace</label>
          <div className="sm:col-span-2"><ErrorBox error={err} /></div>
          {isOwner && <div className="flex flex-wrap items-center gap-3 sm:col-span-2">
            <Button type="button" variant="secondary" size="sm" onClick={() => navigator.geolocation ? navigator.geolocation.getCurrentPosition(p => setF(x => ({ ...x, latitude: +p.coords.latitude.toFixed(6), longitude: +p.coords.longitude.toFixed(6) })), () => toast('Location permission denied. Type the coordinates instead.', 'error')) : toast('Location not supported', 'error')}>
              <LocateFixed className="h-4 w-4" />Use my current location</Button>
            {f.latitude && f.longitude && <a className="text-sm text-indigo-600 hover:underline" target="_blank" rel="noreferrer" href={`https://www.openstreetmap.org/?mlat=${f.latitude}&mlon=${f.longitude}#map=17/${f.latitude}/${f.longitude}`}>Check the pin on the map ↗</a>}
            <span className="text-xs text-slate-500">Tip: in Google Maps, long-press your shop and copy the numbers shown.</span></div>}
          {isOwner && <div className="sm:col-span-2"><Button loading={busy}><Save className="h-4 w-4" />Save profile</Button></div>}
        </form>
      </Card>
      <Gallery canEdit={isOwner} />
    </>
  )
}

function Gallery({ canEdit }) {
  const { toast } = useOwner()
  const { data, loading, reload } = useLoad(() => api('/api/owner/shop-images', { auth: true }))
  const [cap, setCap] = useState(''), [busy, setBusy] = useState(false)
  const upload = async (file) => {
    if (!file) return
    setBusy(true)
    const form = new FormData(); form.append('file', file); form.append('caption', cap)
    try { await api('/api/owner/shop-images', { method: 'POST', auth: true, form }); setCap(''); toast('Photo added'); reload(true) }
    catch (e) { toast(e.message, 'error') } finally { setBusy(false) }
  }
  const del = async (id) => {
    if (!window.confirm('Delete this photo?')) return
    try { await api(`/api/owner/shop-images/${id}`, { method: 'DELETE', auth: true }); reload(true) } catch (e) { toast(e.message, 'error') }
  }
  return (
    <Card className="mt-5 max-w-3xl p-6">
      <h2 className="mb-1 font-semibold">Shop photos & portfolio</h2><p className="mb-4 text-sm text-slate-500">Show your shop and past work (JPG/PNG, up to 5 MB, max 12 photos).</p>
      {loading ? <Spinner /> : <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">{data.images.map(i => <div key={i.id} className="group relative overflow-hidden rounded-lg border border-slate-200">
        <img src={i.url} alt={i.caption || ''} className="aspect-square w-full object-cover" />{i.caption && <p className="truncate px-2 py-1 text-xs text-slate-600">{i.caption}</p>}
        {canEdit && <button onClick={() => del(i.id)} className="absolute right-1 top-1 rounded bg-white/90 p-1 text-rose-600 opacity-0 group-hover:opacity-100"><Trash2 className="h-4 w-4" /></button>}</div>)}
        {!data.images.length && <p className="col-span-full text-sm text-slate-400">No photos yet.</p>}</div>}
      {canEdit && <div className="mt-4 flex flex-wrap items-center gap-2"><input className="input w-64" placeholder="Caption (optional)" maxLength={150} value={cap} onChange={e => setCap(e.target.value)} />
        <label className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium hover:bg-slate-50 ${busy ? 'opacity-50' : ''}`}><ImagePlus className="h-4 w-4" />{busy ? 'Uploading…' : 'Add photo'}
          <input type="file" accept=".jpg,.jpeg,.png" className="hidden" disabled={busy} onChange={e => upload(e.target.files[0])} /></label></div>}
    </Card>
  )
}

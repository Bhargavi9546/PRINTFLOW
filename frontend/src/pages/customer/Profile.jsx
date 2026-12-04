import { useState } from 'react'
import { LocateFixed } from 'lucide-react'
import { api, setCustomerToken, fmtDate } from '../../api'
import { Button, Card, ErrorBox, PageHeader } from '../../components/ui'
import NotificationPrefs from '../../components/NotificationPrefs'
import { useCustomer } from './CustomerLayout'

export default function Profile() {
  const { me, setMe, toast } = useCustomer()
  const [f, setF] = useState({ name: me.name, phone: me.phone || '', city: me.city || '', pincode: me.pincode || '', latitude: me.latitude, longitude: me.longitude })
  const [err, setErr] = useState(null), [busy, setBusy] = useState(false), [geoMsg, setGeoMsg] = useState(null)
  const [pw, setPw] = useState({ current_password: '', new_password: '' }), [pwErr, setPwErr] = useState(null), [prefs, setPrefs] = useState(false)
  const set = k => e => setF({ ...f, [k]: e.target.value })
  const save = async (e) => {
    e.preventDefault(); setBusy(true); setErr(null)
    try {
      const body = { ...f, phone: f.phone.trim() || null, city: f.city.trim() || null, pincode: f.pincode.trim() || null }
      setMe(await api('/api/customer/me', { method: 'PUT', auth: 'customer', body })); toast('Profile saved')
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  const locate = () => {
    if (!navigator.geolocation) return setGeoMsg('Location is not supported in this browser.')
    setGeoMsg('Getting your location…')
    navigator.geolocation.getCurrentPosition(p => { setF(x => ({ ...x, latitude: +p.coords.latitude.toFixed(5), longitude: +p.coords.longitude.toFixed(5) })); setGeoMsg('Location captured. Click Save to keep it.') },
      () => setGeoMsg('Permission denied. City and PIN code will be used instead.'), { timeout: 10000 })
  }
  const changePw = async (e) => {
    e.preventDefault(); setPwErr(null)
    try { const r = await api('/api/customer/me/password', { method: 'PUT', auth: 'customer', body: pw }); setCustomerToken(r.token); setPw({ current_password: '', new_password: '' }); toast('Password changed. Other devices were logged out.') }
    catch (e) { setPwErr(e.message) }
  }
  return (
    <>
      <PageHeader title="Profile" subtitle={`Member since ${fmtDate(me.created_at)}`} />
      <div className="grid gap-5 lg:grid-cols-2">
        <Card className="p-5"><h2 className="mb-4 font-semibold">Your details</h2>
          <form onSubmit={save} className="space-y-3.5">
            <div><label className="label">Full name</label><input className="input" required minLength={2} value={f.name} onChange={set('name')} /></div>
            <div><label className="label">Email (login, can't be changed)</label><input className="input bg-slate-50" disabled value={me.email} /></div>
            <div><label className="label">Phone</label><input className="input" value={f.phone} onChange={set('phone')} /></div>
            <div className="grid grid-cols-2 gap-3">
              <div><label className="label">City</label><input className="input" value={f.city} onChange={set('city')} /></div>
              <div><label className="label">PIN code</label><input className="input" pattern="\d{6}" title="6 digits" value={f.pincode} onChange={set('pincode')} /></div>
            </div>
            <div className="rounded-lg bg-slate-50 p-3 text-sm">
              <div className="flex items-center justify-between gap-2"><span className="text-slate-600">{f.latitude != null ? `Saved location: ${f.latitude}, ${f.longitude}` : 'Exact location not saved'}</span>
                <div className="flex gap-1">{f.latitude != null && <Button type="button" size="sm" variant="ghost" onClick={() => setF({ ...f, latitude: null, longitude: null })}>Remove</Button>}
                  <Button type="button" size="sm" variant="secondary" onClick={locate}><LocateFixed className="h-3.5 w-3.5" />Use my location</Button></div></div>
              {geoMsg && <p className="mt-1 text-xs text-slate-500">{geoMsg}</p>}
              <p className="mt-1 text-xs text-slate-400">Used only to sort shops by distance. Without it, nearby shops are matched by city or PIN code.</p>
            </div>
            <ErrorBox error={err} />
            <Button loading={busy}>Save profile</Button>
          </form></Card>
        <Card className="h-fit p-5"><h2 className="mb-4 font-semibold">Change password</h2>
          <form onSubmit={changePw} className="space-y-3.5">
            <div><label className="label">Current password</label><input type="password" className="input" required value={pw.current_password} onChange={e => setPw({ ...pw, current_password: e.target.value })} /></div>
            <div><label className="label">New password (min 8)</label><input type="password" className="input" required minLength={8} value={pw.new_password} onChange={e => setPw({ ...pw, new_password: e.target.value })} /></div>
            <ErrorBox error={pwErr} />
            <Button variant="secondary">Change password</Button>
          </form>
          <div className="mt-6 border-t border-slate-100 pt-4"><h2 className="mb-1 font-semibold">Notifications</h2><p className="mb-3 text-sm text-slate-500">Choose which order updates you see.</p>
            <Button variant="secondary" onClick={() => setPrefs(true)}>Notification preferences</Button></div></Card>
        <NotificationPrefs open={prefs} onClose={() => setPrefs(false)} base="/api/customer/notification-preferences" auth="customer" />
      </div>
    </>
  )
}

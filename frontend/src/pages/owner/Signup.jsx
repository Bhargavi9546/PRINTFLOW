import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { Store, CheckCircle2 } from 'lucide-react'
import { api, setToken } from '../../api'
import { Button, Card, ErrorBox, Logo } from '../../components/ui'

export default function Signup() {
  const nav = useNavigate()
  const [f, setF] = useState({ shop_name: '', full_name: '', username: '', password: '', confirm: '' })
  const [err, setErr] = useState(null), [busy, setBusy] = useState(false)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const submit = async (e) => {
    e.preventDefault(); setErr(null)
    if (f.password !== f.confirm) return setErr('Passwords do not match')
    setBusy(true)
    try {
      const { confirm, ...body } = f
      const r = await api('/api/auth/register', { method: 'POST', body })
      setToken(r.token); nav('/owner?welcome=1')
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-slate-50 to-indigo-50 p-4">
      <div className="grid w-full max-w-4xl items-center gap-10 md:grid-cols-2">
        <div className="hidden md:block">
          <Logo />
          <h1 className="mt-6 text-3xl font-semibold tracking-tight text-slate-900">Set up your print shop in a minute.</h1>
          <p className="mt-3 text-slate-600">Create your own workspace. Your orders, prices, stock and customers stay private to your shop.</p>
          <ul className="mt-6 space-y-2.5 text-sm text-slate-700">
            {['Starts with a ready price list for visiting cards, brochures and flyers', 'Edit prices and add products any time',
              'Your own customer order link', 'Stock starts at zero: add your real stock'].map(t =>
              <li key={t} className="flex items-start gap-2"><CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" />{t}</li>)}
          </ul>
        </div>
        <Card className="p-6">
          <div className="mb-5 flex items-center gap-2.5"><div className="rounded-lg bg-indigo-50 p-2 text-indigo-600"><Store className="h-5 w-5" /></div>
            <div><h2 className="text-lg font-semibold">Create your shop account</h2><p className="text-sm text-slate-500">For print shop owners</p></div></div>
          <form onSubmit={submit} className="space-y-3.5">
            <div><label className="label">Shop name</label><input className="input" required minLength={3} value={f.shop_name} onChange={set('shop_name')} placeholder="e.g. Sri Sai Digital Prints" /></div>
            <div><label className="label">Your name</label><input className="input" required minLength={2} value={f.full_name} onChange={set('full_name')} /></div>
            <div><label className="label">Username</label><input className="input" required minLength={3} pattern="[A-Za-z0-9_.]+" title="Letters, numbers, _ and . only" value={f.username} onChange={set('username')} /></div>
            <div className="grid grid-cols-2 gap-3">
              <div><label className="label">Password (min 8)</label><input type="password" className="input" required minLength={8} value={f.password} onChange={set('password')} /></div>
              <div><label className="label">Confirm password</label><input type="password" className="input" required minLength={8} value={f.confirm} onChange={set('confirm')} /></div>
            </div>
            <ErrorBox error={err} />
            <Button className="w-full" loading={busy}>Create shop</Button>
          </form>
          <p className="mt-4 text-center text-sm text-slate-600">Already have an account? <Link to="/owner/login" className="font-medium text-indigo-600 hover:underline">Sign in</Link></p>
        </Card>
      </div>
    </div>
  )
}

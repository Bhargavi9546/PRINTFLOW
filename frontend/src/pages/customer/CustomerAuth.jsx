import { useState } from 'react'
import { Link, useNavigate, Navigate } from 'react-router-dom'
import { Search, MessageSquare, Receipt, Store, CheckCircle2 } from 'lucide-react'
import { api, getCustomerToken, setCustomerToken } from '../../api'
import { Button, Card, ErrorBox, Logo } from '../../components/ui'

export function Landing() {
  if (getCustomerToken()) return <Navigate to="/app" replace />
  return (
    <div className="min-h-screen bg-gradient-to-b from-white to-indigo-50/60">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4">
        <Logo />
        <div className="flex items-center gap-2 text-sm">
          <Link to="/owner/login" className="hidden px-3 py-2 text-slate-600 hover:text-indigo-700 sm:block">For print shops</Link>
          <Link to="/login" className="rounded-lg px-3 py-2 font-medium text-slate-700 hover:bg-slate-100">Log in</Link>
          <Link to="/register" className="rounded-lg bg-indigo-600 px-4 py-2 font-medium text-white shadow-sm hover:bg-indigo-700">Sign up</Link>
        </div>
      </header>
      <section className="mx-auto max-w-6xl px-4 pb-16 pt-10 text-center sm:pt-16">
        <h1 className="mx-auto max-w-3xl text-4xl font-semibold tracking-tight text-slate-900 sm:text-5xl">Find a print shop near you and order in a chat.</h1>
        <p className="mx-auto mt-4 max-w-2xl text-slate-600">Every shop on PrintFlow has its own AI order assistant. It asks only what's missing and quotes from that shop's real price list. The shop owner confirms every order.</p>
        <div className="mt-8 flex flex-wrap justify-center gap-3">
          <Link to="/register" className="rounded-lg bg-indigo-600 px-5 py-2.5 font-medium text-white shadow-sm hover:bg-indigo-700">Create free account</Link>
          <Link to="/login" className="rounded-lg border border-slate-300 bg-white px-5 py-2.5 font-medium text-slate-700 hover:bg-slate-50">I have an account</Link>
        </div>
        <div className="mx-auto mt-14 grid max-w-4xl gap-4 text-left sm:grid-cols-3">
          {[[Search, 'Discover shops', 'Search by name, service, city or PIN code, or use your location.'],
            [MessageSquare, 'Chat with the shop’s agent', 'Each shop’s assistant uses only that shop’s services and prices.'],
            [Receipt, 'Track every order', 'See quotes, approval status and progress in one place.']].map(([I, t, d]) =>
            <Card key={t} className="p-5"><div className="mb-3 w-fit rounded-lg bg-indigo-50 p-2 text-indigo-600"><I className="h-5 w-5" /></div><p className="font-semibold">{t}</p><p className="mt-1 text-sm text-slate-600">{d}</p></Card>)}
        </div>
        <p className="mt-10 text-sm text-slate-500"><Store className="mr-1 inline h-4 w-4" />Own a print shop? <Link to="/owner/signup" className="font-medium text-indigo-600 hover:underline">List your shop</Link></p>
      </section>
    </div>
  )
}

function AuthShell({ title, subtitle, children, footer }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-slate-50 to-indigo-50 p-4">
      <div className="w-full max-w-md">
        <Link to="/" className="mb-6 flex justify-center"><Logo /></Link>
        <Card className="p-6"><h1 className="text-lg font-semibold">{title}</h1><p className="mb-5 text-sm text-slate-500">{subtitle}</p>{children}</Card>
        <p className="mt-4 text-center text-sm text-slate-600">{footer}</p>
      </div>
    </div>
  )
}

export function CustomerLogin() {
  const nav = useNavigate()
  const [f, setF] = useState({ email: '', password: '' }), [err, setErr] = useState(null), [busy, setBusy] = useState(false)
  if (getCustomerToken()) return <Navigate to="/app" replace />
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setErr(null)
    try { const r = await api('/api/customer/auth/login', { method: 'POST', body: f }); setCustomerToken(r.token); nav('/app') }
    catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <AuthShell title="Welcome back" subtitle="Log in to your PrintFlow customer account."
      footer={<>New here? <Link to="/register" className="font-medium text-indigo-600 hover:underline">Create an account</Link> · <Link to="/owner/login" className="text-slate-500 hover:underline">Shop owner login</Link></>}>
      <form onSubmit={submit} className="space-y-4">
        <div><label className="label">Email</label><input type="email" className="input" required value={f.email} onChange={e => setF({ ...f, email: e.target.value })} /></div>
        <div><label className="label">Password</label><input type="password" className="input" required value={f.password} onChange={e => setF({ ...f, password: e.target.value })} /></div>
        <ErrorBox error={err} />
        <Button className="w-full" loading={busy}>Log in</Button>
        <p className="rounded-lg bg-slate-50 p-2.5 text-xs text-slate-500">Demo customer: <code>demo@printflow.test</code> / <code>demo1234</code></p>
      </form>
    </AuthShell>
  )
}

export function CustomerRegister() {
  const nav = useNavigate()
  const [f, setF] = useState({ name: '', email: '', phone: '', city: '', pincode: '', password: '', confirm: '' })
  const [err, setErr] = useState(null), [busy, setBusy] = useState(false)
  if (getCustomerToken()) return <Navigate to="/app" replace />
  const set = k => e => setF({ ...f, [k]: e.target.value })
  const submit = async (e) => {
    e.preventDefault(); setErr(null)
    if (f.password !== f.confirm) return setErr('Passwords do not match')
    setBusy(true)
    try {
      const { confirm, ...b } = f
      const body = Object.fromEntries(Object.entries(b).map(([k, v]) => [k, v.trim() || null]))
      const r = await api('/api/customer/auth/register', { method: 'POST', body }); setCustomerToken(r.token); nav('/app')
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <AuthShell title="Create your account" subtitle="Order from any print shop on PrintFlow."
      footer={<>Already registered? <Link to="/login" className="font-medium text-indigo-600 hover:underline">Log in</Link></>}>
      <form onSubmit={submit} className="space-y-3.5">
        <div><label className="label">Full name</label><input className="input" required minLength={2} value={f.name} onChange={set('name')} /></div>
        <div><label className="label">Email</label><input type="email" className="input" required value={f.email} onChange={set('email')} /></div>
        <div><label className="label">Phone (optional)</label><input className="input" value={f.phone} onChange={set('phone')} placeholder="9876543210" /></div>
        <div className="grid grid-cols-2 gap-3">
          <div><label className="label">City (optional)</label><input className="input" value={f.city} onChange={set('city')} /></div>
          <div><label className="label">PIN code (optional)</label><input className="input" pattern="\d{6}" title="6 digits" value={f.pincode} onChange={set('pincode')} /></div>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div><label className="label">Password (min 8)</label><input type="password" className="input" required minLength={8} value={f.password} onChange={set('password')} /></div>
          <div><label className="label">Confirm</label><input type="password" className="input" required minLength={8} value={f.confirm} onChange={set('confirm')} /></div>
        </div>
        <ErrorBox error={err} />
        <Button className="w-full" loading={busy}>Create account</Button>
        <p className="flex items-start gap-1.5 text-xs text-slate-500"><CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-500" />City and PIN code help us show nearby shops. You can change them later.</p>
      </form>
    </AuthShell>
  )
}

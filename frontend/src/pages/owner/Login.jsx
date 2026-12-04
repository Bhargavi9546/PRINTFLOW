import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { api, setToken } from '../../api'
import { Button, Card, ErrorBox, Logo } from '../../components/ui'

export default function Login() {
  const nav = useNavigate()
  const [f, setF] = useState({ username: 'owner', password: '' })
  const [err, setErr] = useState(null), [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setErr(null)
    try { const r = await api('/api/auth/login', { method: 'POST', body: f }); setToken(r.token); nav('/owner') }
    catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-slate-50 to-indigo-50 p-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex justify-center"><Logo /></div>
        <Card className="p-6">
          <h1 className="text-lg font-semibold">Shop owner sign in</h1>
          <p className="mb-5 text-sm text-slate-500">Manage enquiries, approvals and production.</p>
          <form onSubmit={submit} className="space-y-4">
            <div><label className="label">Username</label><input className="input" value={f.username} onChange={e => setF({ ...f, username: e.target.value })} required /></div>
            <div><label className="label">Password</label><input type="password" className="input" value={f.password} onChange={e => setF({ ...f, password: e.target.value })} required /></div>
            <ErrorBox error={err} />
            <Button className="w-full" loading={busy}>Sign in</Button>
          </form>
          <p className="mt-4 text-center text-sm text-slate-600">New print shop? <Link to="/owner/signup" className="font-medium text-indigo-600 hover:underline">Create an account</Link></p>
          <div className="mt-5 rounded-lg bg-slate-50 p-3 text-xs text-slate-600">
            <p className="font-medium">Demo accounts</p>
            <p>Owner: <code>owner / owner123</code> · Staff: <code>staff / staff123</code></p>
            <p>Second business (isolation demo): <code>coastal / coastal123</code></p>
          </div>
        </Card>
        <p className="mt-4 text-center text-sm"><Link to="/" className="text-indigo-600 hover:underline">← Back to PrintFlow</Link></p>
      </div>
    </div>
  )
}

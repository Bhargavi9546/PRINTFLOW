import { useState } from 'react'
import { Plus, ShieldCheck } from 'lucide-react'
import { api, fmtTime } from '../../api'
import { Badge, Button, Card, Empty, ErrorBox, Modal, PageHeader, Spinner, Tabs, useLoad } from '../../components/ui'
import { useOwner } from './OwnerLayout'

const PERM_LABEL = (p) => p.replace(/_/g, ' ')

export default function Employees() {
  const { toast, me } = useOwner()
  const { data, loading, error, reload } = useLoad(() => api('/api/owner/employees', { auth: true }))
  const [tab, setTab] = useState('team'), [f, setF] = useState(null), [logFor, setLogFor] = useState('')
  const log = useLoad(() => tab === 'log' ? api(`/api/owner/activity-log${logFor ? `?employee_id=${logFor}` : ''}`, { auth: true }) : Promise.resolve(null), [tab, logFor])
  if (loading) return <Spinner />
  if (error) return <ErrorBox error={error} />
  const save = async () => {
    try {
      if (f.id) {
        const body = { full_name: f.full_name, ...(f.role !== 'owner' ? { role: f.role, active: f.active } : {}), ...(f.password ? { password: f.password } : {}) }
        await api(`/api/owner/employees/${f.id}`, { method: 'PATCH', auth: true, body })
      } else await api('/api/owner/employees', { method: 'POST', auth: true, body: { username: f.username, full_name: f.full_name, password: f.password, role: f.role, email: f.email || null } })
      toast('Employee saved'); setF(null); reload(true)
    } catch (e) { toast(e.message, 'error') }
  }
  const toggle = async (u) => {
    if (!window.confirm(`${u.active ? 'Deactivate' : 'Reactivate'} ${u.full_name}? ${u.active ? 'They will be logged out immediately.' : ''}`)) return
    try { await api(`/api/owner/employees/${u.id}`, { method: 'PATCH', auth: true, body: { active: !u.active } }); reload(true) } catch (e) { toast(e.message, 'error') }
  }
  return (
    <>
      <PageHeader title="Employees & roles" subtitle="Add staff accounts for your shop. Permissions are checked on the server for every action."
        action={<Button onClick={() => setF({ username: '', full_name: '', password: '', role: 'order_staff', email: '' })}><Plus className="h-4 w-4" />Add employee</Button>} />
      <Tabs value={tab} onChange={setTab} tabs={[['team', 'Team'], ['roles', 'What each role can do'], ['log', 'Activity log']]} />
      {tab === 'team' && <Card className="overflow-x-auto"><table className="w-full"><thead className="bg-slate-50"><tr>{['Name', 'Username', 'Role', 'Status', ''].map(h => <th key={h} className="th">{h}</th>)}</tr></thead>
        <tbody className="divide-y divide-slate-100">{data.employees.map(u => <tr key={u.id} className={u.active ? '' : 'opacity-60'}>
          <td className="td font-medium">{u.full_name}{u.username === me.user.username && <span className="ml-1 text-xs text-slate-400">(you)</span>}</td><td className="td text-slate-500">{u.username}</td>
          <td className="td"><Badge>{u.role_label}</Badge></td><td className="td">{u.active ? 'Active' : 'Deactivated'}</td>
          <td className="td"><div className="flex gap-1"><Button size="sm" variant="secondary" onClick={() => setF({ ...u, password: '' })}>Edit</Button>
            {u.role !== 'owner' && <Button size="sm" variant="ghost" onClick={() => toggle(u)}>{u.active ? 'Deactivate' : 'Reactivate'}</Button>}
            <Button size="sm" variant="ghost" onClick={() => { setLogFor(String(u.id)); setTab('log') }}>Activity</Button></div></td></tr>)}</tbody></table></Card>}
      {tab === 'roles' && <div className="grid gap-4 md:grid-cols-2">{data.roles.map(r => <Card key={r.role} className="p-4"><p className="mb-2 flex items-center gap-1.5 font-semibold"><ShieldCheck className="h-4 w-4 text-indigo-600" />{r.label}</p>
        <div className="flex flex-wrap gap-1">{r.permissions.map(p => <span key={p} className="rounded-full bg-slate-100 px-2 py-0.5 text-xs capitalize text-slate-600">{PERM_LABEL(p)}</span>)}</div></Card>)}</div>}
      {tab === 'log' && <>
        <select className="input mb-3 w-64" value={logFor} onChange={e => setLogFor(e.target.value)}><option value="">Everyone</option>{data.employees.map(u => <option key={u.id} value={u.id}>{u.full_name}</option>)}</select>
        <Card>{log.loading ? <Spinner /> : !log.data?.entries.length ? <Empty title="No activity recorded" /> :
          <ul className="divide-y divide-slate-100">{log.data.entries.map(e => <li key={e.id} className="px-5 py-2.5 text-sm"><b>{e.actor}</b> <span className="text-slate-600">{e.action.replace(/_/g, ' ')}</span>{e.order && <span className="text-slate-500"> · {e.order}</span>}
            <span className="float-right text-xs text-slate-400">{fmtTime(e.at)}</span>
            {e.detail && Object.keys(e.detail).length > 0 && <code className="block truncate text-xs text-slate-400">{JSON.stringify(e.detail)}</code>}</li>)}</ul>}</Card></>}
      {f && <Modal open onClose={() => setF(null)} title={f.id ? `Edit ${f.full_name}` : 'Add employee'}>
        <div className="space-y-3">
          {!f.id && <div><label className="label">Username (for login)</label><input className="input" pattern="[A-Za-z0-9_.]+" value={f.username} onChange={e => setF({ ...f, username: e.target.value })} /></div>}
          <div><label className="label">Full name</label><input className="input" value={f.full_name} onChange={e => setF({ ...f, full_name: e.target.value })} /></div>
          {f.role !== 'owner' && <div><label className="label">Role</label><select className="input" value={f.role} disabled={f.username === me.user.username} onChange={e => setF({ ...f, role: e.target.value })}>
            {data.roles.filter(r => r.role !== 'owner').map(r => <option key={r.role} value={r.role}>{r.label}</option>)}</select></div>}
          <div><label className="label">{f.id ? 'New password (leave empty to keep)' : 'Password (min 8)'}</label><input type="password" className="input" value={f.password} onChange={e => setF({ ...f, password: e.target.value })} /></div>
          <p className="text-xs text-slate-500">Share the username and password with the employee. They log in at the same owner login page.</p>
          <div className="flex justify-end gap-2"><Button variant="secondary" onClick={() => setF(null)}>Cancel</Button>
            <Button onClick={save} disabled={f.full_name.trim().length < 2 || (!f.id && (f.username.length < 3 || f.password.length < 8)) || (f.password && f.password.length < 8)}>Save</Button></div>
        </div></Modal>}
    </>
  )
}

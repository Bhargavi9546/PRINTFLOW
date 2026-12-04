import { useEffect, useState } from 'react'
import { api } from '../api'
import { Button, ErrorBox, Modal, Spinner } from './ui'

// Shared by owners/staff and customers. Email/WhatsApp are shown honestly as "not set up".
export default function NotificationPrefs({ open, onClose, base, auth }) {
  const [d, setD] = useState(null), [err, setErr] = useState(null), [busy, setBusy] = useState(false)
  useEffect(() => { if (open) api(base, { auth }).then(setD).catch(e => setErr(e.message)) }, [open, base, auth])
  if (!open) return null
  const save = async () => {
    setBusy(true); setErr(null)
    try { setD(await api(base, { method: 'PUT', auth, body: Object.fromEntries(d.kinds.map(k => [k.kind, k.enabled])) })); onClose() }
    catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <Modal open onClose={onClose} title="Notification preferences">
      {!d ? (err ? <ErrorBox error={err} /> : <Spinner />) : <div className="space-y-4">
        <div><p className="mb-2 text-sm font-medium">Show me in-app notifications for:</p>
          <ul className="space-y-2">{d.kinds.map((k, i) => <li key={k.kind}><label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={k.enabled} onChange={e => setD({ ...d, kinds: d.kinds.map((x, j) => j === i ? { ...x, enabled: e.target.checked } : x) })} />{k.label}</label></li>)}</ul></div>
        <div className="rounded-lg bg-slate-50 p-3 text-xs text-slate-600"><p className="mb-1 font-medium">Channels</p>
          {d.channels.map(c => <p key={c.name}>{c.name === 'in_app' ? 'In-app' : c.name === 'email' ? 'Email' : 'WhatsApp'}: {c.configured ? <span className="text-emerald-700">active</span> : <span className="text-slate-400">not set up yet</span>}</p>)}</div>
        <ErrorBox error={err} />
        <div className="flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={busy} onClick={save}>Save</Button></div>
      </div>}
    </Modal>
  )
}

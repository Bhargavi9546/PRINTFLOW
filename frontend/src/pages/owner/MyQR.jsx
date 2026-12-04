import { useEffect, useState } from 'react'
import { Download, Copy, ExternalLink, AlertTriangle, QrCode, FileDown, Link2 } from 'lucide-react'
import { api, downloadFile, getToken } from '../../api'
import { Badge, Button, Card, CardHeader, ErrorBox, Modal, PageHeader, Spinner, Stat, useLoad } from '../../components/ui'
import { useOwner } from './OwnerLayout'

// Loads a protected image with the owner's login token and shows it
function AuthImage({ path, alt, className, bust }) {
  const [src, setSrc] = useState(null)
  useEffect(() => {
    let url
    fetch(path, { headers: { Authorization: `Bearer ${getToken()}` } }).then(r => r.ok ? r.blob() : null)
      .then(b => { if (b) { url = URL.createObjectURL(b); setSrc(url) } })
    return () => url && URL.revokeObjectURL(url)
  }, [path, bust])
  return src ? <img src={src} alt={alt} className={className} /> : <div className={`${className} animate-pulse bg-slate-100`} />
}

export default function MyQR() {
  const { toast } = useOwner()
  const { data, loading, error, reload } = useLoad(() => api('/api/owner/qr', { auth: true }))
  const [changing, setChanging] = useState(false), [busy, setBusy] = useState(null)
  if (loading) return <Spinner />
  if (error) return <ErrorBox error={error} />
  const dl = async (path, name, key) => {
    setBusy(key)
    try { await downloadFile(path, true, name) } catch (e) { toast(e.message, 'error') } finally { setBusy(null) }
  }
  const copy = () => { navigator.clipboard?.writeText(data.public_url); toast('Link copied') }
  const previewPath = `/shop/${data.slug}`
  const toggle = async (a) => {
    const msg = a.active ? `Switch off ${a.url}? Old printed QR codes using it will stop working.` : `Turn ${a.url} back on? It will forward to your shop again.`
    if (!window.confirm(msg)) return
    try { await api(`/api/owner/qr/old-links/${a.slug}`, { method: 'PUT', auth: true, body: { active: !a.active } }); reload(true) } catch (e) { toast(e.message, 'error') }
  }
  return (
    <>
      <PageHeader title="My QR code" subtitle="Customers scan it to open your own ordering page. It never changes unless you change your link." />
      {data.is_localhost && <div className="mb-5 flex gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900"><AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
        <p>This QR code points to <b>{data.base_url}</b>, which only works on this computer. Before printing, put the app online and set <code>PUBLIC_BASE_URL</code> in <code>backend\.env</code> to your real website address, then download the QR again.</p></div>}
      <div className="grid gap-5 lg:grid-cols-[360px_1fr]">
        <Card className="p-5 text-center">
          <AuthImage path="/api/owner/qr.png?variant=plain" alt={`QR code for ${data.shop_name}`} className="mx-auto aspect-square w-full max-w-[300px] rounded-lg ring-1 ring-slate-200" bust={data.slug} />
          <p className="mt-3 break-all text-sm font-medium text-indigo-700">{data.public_url}</p>
          <div className="mt-3 flex flex-wrap justify-center gap-2">
            <Button size="sm" variant="secondary" onClick={copy}><Copy className="h-3.5 w-3.5" />Copy link</Button>
            <a href={previewPath} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"><ExternalLink className="h-3.5 w-3.5" />Preview customer page</a>
          </div>
        </Card>
        <div className="space-y-5">
          <Card><CardHeader title="Download for printing" subtitle="Use on visiting cards, banners, counters, bills, packaging and social media" icon={Download} />
            <div className="grid gap-3 p-5 sm:grid-cols-3">
              {[['plain', 'QR code (PNG)', '2000×2000 px, white border included. Best for designs, bills and social media.', '/api/owner/qr.png?variant=plain', `${data.slug}-qr.png`],
                ['card', 'Branded card (PNG)', 'Shop name + "Scan to Place Your Printing Order" + link. 300 DPI.', '/api/owner/qr.png?variant=branded', `${data.slug}-qr-card.png`],
                ['pdf', 'A4 poster (PDF)', 'Vector QR, stays sharp at any size. For counters and walls.', '/api/owner/qr.pdf', `${data.slug}-qr-poster.pdf`]].map(([k, t, d, p, n]) =>
                <div key={k} className="flex flex-col rounded-lg border border-slate-200 p-3"><p className="text-sm font-medium">{t}</p><p className="mt-1 flex-1 text-xs text-slate-500">{d}</p>
                  <Button size="sm" className="mt-3" loading={busy === k} onClick={() => dl(p, n, k)}><FileDown className="h-3.5 w-3.5" />Download</Button></div>)}
            </div>
            <p className="border-t border-slate-100 px-5 py-2 text-[11px] text-slate-500">Printing tips: keep the code at least 2 × 2 cm, keep the white border around it, and don't put logos or text on top of it. Test-scan one printed copy before printing many.</p></Card>
          <div className="grid grid-cols-3 gap-3">
            <Stat label="Page opens from QR" value={data.stats.page_opens_from_qr} icon={QrCode} hint="once per visit" />
            <Stat label="Requests from QR" value={data.stats.orders_from_qr} tone="violet" />
            <Stat label="Approved from QR" value={data.stats.approved_from_qr} tone="green" />
          </div>
          <Card className="p-5"><p className="flex items-center gap-2 font-semibold"><Link2 className="h-4 w-4 text-indigo-600" />Your shop link</p>
            <p className="mt-1 text-sm text-slate-600">Your QR code always opens <b>/shop/{data.slug}</b>. You only need to change it if your shop name changes. Changing it creates a <b>new</b> QR code.</p>
            <Button size="sm" variant="secondary" className="mt-3" onClick={() => setChanging(true)}>Change link (new QR code)…</Button>
            {data.old_links.length > 0 && <div className="mt-4"><p className="mb-1 text-xs font-semibold uppercase text-slate-500">Old links</p>
              <ul className="divide-y divide-slate-100 text-sm">{data.old_links.map(a => <li key={a.slug} className="flex items-center justify-between gap-2 py-2">
                <span className="break-all">{a.url} {a.active ? <Badge>In Stock</Badge> : <Badge>Cancelled</Badge>}<span className="block text-xs text-slate-500">{a.active ? 'Still forwards to your shop: old printed QR codes keep working.' : 'Switched off: old printed QR codes show "no longer active".'}</span></span>
                <Button size="sm" variant="ghost" onClick={() => toggle(a)}>{a.active ? 'Switch off' : 'Turn on'}</Button></li>)}</ul></div>}
          </Card>
        </div>
      </div>
      {changing && <ChangeLink current={data.slug} onClose={() => setChanging(false)} onDone={() => { setChanging(false); toast('New link saved. Download your new QR code.'); reload(true) }} />}
    </>
  )
}

function ChangeLink({ current, onClose, onDone }) {
  const [slug, setSlug] = useState(current), [keep, setKeep] = useState(true), [err, setErr] = useState(null), [busy, setBusy] = useState(false)
  const clean = slug.toLowerCase().replace(/[^a-z0-9-]+/g, '-').replace(/^-+|-+$/g, '')
  const save = async () => {
    if (!window.confirm(keep ? 'Change your link? Old QR codes will keep working by forwarding to the new link.' : 'Change your link and switch off the old one? Every old printed QR code will STOP working.')) return
    setBusy(true); setErr(null)
    try { await api('/api/owner/qr/change-link', { method: 'POST', auth: true, body: { new_slug: clean, keep_old_link_working: keep } }); onDone() }
    catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <Modal open onClose={onClose} title="Change shop link">
      <div className="space-y-3">
        <div><label className="label">New link</label><div className="flex items-center gap-1 text-sm"><span className="text-slate-500">/shop/</span><input className="input" value={slug} onChange={e => setSlug(e.target.value)} /></div>
          {clean !== slug && <p className="mt-1 text-xs text-slate-500">Will be saved as <b>{clean}</b></p>}</div>
        <label className="flex items-start gap-2 rounded-lg bg-slate-50 p-3 text-sm"><input type="checkbox" className="mt-1" checked={keep} onChange={e => setKeep(e.target.checked)} />
          <span><b>Keep my old QR codes working</b> (recommended)<br /><span className="text-xs text-slate-500">Customers scanning old printed codes are forwarded to the new page. Untick only if you want old codes to stop working.</span></span></label>
        {!keep && <p className="flex gap-1.5 rounded-lg bg-rose-50 p-2 text-xs text-rose-700"><AlertTriangle className="h-4 w-4 shrink-0" />All QR codes you already printed will stop working.</p>}
        <ErrorBox error={err} />
        <div className="flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={busy} disabled={clean.length < 3 || clean === current} onClick={save}>Save new link</Button></div>
      </div>
    </Modal>
  )
}

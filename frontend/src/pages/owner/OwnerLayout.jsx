import { useEffect, useState, createContext, useContext } from 'react'
import { NavLink, Outlet, useNavigate, Link, useSearchParams } from 'react-router-dom'
import {
  LayoutDashboard, ClipboardList, BadgeCheck, Factory, Boxes, IndianRupee, Users, Wallet, BarChart3,
  Bot, Store, LogOut, UserCog, Settings, QrCode, Bell, ExternalLink, Menu, RotateCcw,
} from 'lucide-react'
import { api, getToken, setToken, fmtTime } from '../../api'
import { Logo, Spinner, Toast, useToast } from '../../components/ui'
import NotificationPrefs from '../../components/NotificationPrefs'
import { ModeBadge } from '../CustomerPortal'

// [path, label, icon, permission needed to see it]
const NAV = [
  ['', 'Overview', LayoutDashboard], ['orders', 'Orders', ClipboardList, 'view_orders'], ['approvals', 'Pending Approvals', BadgeCheck, 'approve_orders'],
  ['production', 'Production', Factory, 'view_orders'], ['inventory', 'Inventory', Boxes, 'view_inventory'], ['pricing', 'Pricing', IndianRupee, 'manage_pricing'],
  ['customers', 'Customers', Users, 'view_customers'], ['payments', 'Payments', Wallet, 'view_payments'], ['analytics', 'Analytics & Insights', BarChart3, 'view_insights'],
  ['activity', 'Agent Activity', Bot], ['profile', 'Shop Profile', Store, 'manage_profile'], ['qr', 'My QR Code', QrCode, 'manage_profile'], ['employees', 'Employees', UserCog, 'manage_employees'],
]
const Ctx = createContext(null)
export const useOwner = () => useContext(Ctx)

export default function OwnerLayout() {
  const nav = useNavigate()
  const [me, setMe] = useState(null), [mode, setMode] = useState(null), [notes, setNotes] = useState(null)
  const [openN, setOpenN] = useState(false), [mobile, setMobile] = useState(false), [prefsOpen, setPrefsOpen] = useState(false)
  const [toast, showToast] = useToast()
  const [params, setParams] = useSearchParams()

  useEffect(() => {
    if (!getToken()) { nav('/owner/login'); return }
    api('/api/auth/me', { auth: true }).then(setMe).catch(() => nav('/owner/login'))
    api('/api/public/mode').then(setMode).catch(() => {})
    const out = () => nav('/owner/login'); window.addEventListener('pf-logout', out)
    return () => window.removeEventListener('pf-logout', out)
  }, [nav])
  const loadNotes = () => api('/api/owner/notifications', { auth: true }).then(setNotes).catch(() => {})
  useEffect(() => { if (me) { loadNotes(); const t = setInterval(loadNotes, 15000); return () => clearInterval(t) } }, [me])

  if (!me) return <Spinner />
  const logout = () => { setToken(null); nav('/owner/login') }
  const reset = async () => {
    if (!window.confirm('Reset ALL demo data to the original sample data? Orders you created will be removed.')) return
    try { await api('/api/owner/demo/reset', { method: 'POST', auth: true }); showToast('Demo data reset'); setTimeout(() => window.location.reload(), 800) }
    catch (e) { showToast(e.message, 'error') }
  }
  return (
    <Ctx.Provider value={{ me, toast: showToast, isOwner: me.user.role === 'owner', can: (p) => me.user.permissions?.includes(p), refreshNotes: loadNotes }}>
      <div className="flex min-h-screen">
        <aside className={`fixed inset-y-0 left-0 z-40 w-60 shrink-0 flex-col bg-slate-900 lg:sticky lg:top-0 lg:flex lg:h-screen ${mobile ? 'flex' : 'hidden'}`}>
          <div className="px-5 py-5"><Logo dark /></div>
          <nav className="flex-1 space-y-0.5 overflow-y-auto px-3">
            {NAV.filter(([, , , perm]) => !perm || me.user.permissions?.includes(perm)).map(([to, label, Icon]) => (
              <NavLink key={to} to={to} end={to === ''} onClick={() => setMobile(false)}
                className={({ isActive }) => `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition ${isActive ? 'bg-white/10 text-white' : 'text-slate-400 hover:bg-white/5 hover:text-slate-200'}`}>
                <Icon className="h-4 w-4" />{label}
                {label === 'Pending Approvals' && notes?.notifications?.some(n => n.kind === 'approval' && !n.read) && <span className="ml-auto h-2 w-2 rounded-full bg-violet-400" />}
              </NavLink>))}
          </nav>
          <div className="border-t border-white/10 p-3">
            <Link to={`/shop/${me?.business.slug}`} target="_blank" className="flex items-center gap-2 rounded-lg px-3 py-2 text-xs text-slate-400 hover:text-white"><ExternalLink className="h-3.5 w-3.5" />Your customer order page</Link>
            {me.user.role === 'owner' && me.business.slug === 'sri-lakshmi-printers' && <button onClick={reset} className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-xs text-slate-400 hover:text-white"><RotateCcw className="h-3.5 w-3.5" />Reset demo data</button>}
            <div className="mt-2 flex items-center justify-between rounded-lg bg-white/5 px-3 py-2">
              <div className="min-w-0"><p className="truncate text-sm font-medium text-white">{me.user.name}</p><p className="text-xs text-slate-400">{me.user.role_label || me.user.role} · {me.business.name}</p></div>
              <button onClick={logout} title="Log out" className="text-slate-400 hover:text-white"><LogOut className="h-4 w-4" /></button>
            </div>
          </div>
        </aside>
        {mobile && <div className="fixed inset-0 z-30 bg-black/30 lg:hidden" onClick={() => setMobile(false)} />}
        <div className="min-w-0 flex-1">
          <header className="sticky top-0 z-20 flex items-center justify-between border-b border-slate-200 bg-white/90 px-6 py-3 backdrop-blur">
            <button className="lg:hidden" onClick={() => setMobile(true)}><Menu className="h-5 w-5" /></button>
            <p className="hidden text-sm text-slate-500 lg:block">{me.business.name}</p>
            <div className="flex items-center gap-3">
              {mode && <ModeBadge mode={mode.mode} label={mode.label} />}
              <div className="relative">
                <button onClick={() => { setOpenN(!openN); if (!openN && notes?.unread) api('/api/owner/notifications/read', { method: 'POST', auth: true }).then(loadNotes) }}
                  className="relative rounded-lg p-2 text-slate-500 hover:bg-slate-100"><Bell className="h-5 w-5" />
                  {notes?.unread > 0 && <span className="absolute right-1 top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-violet-600 px-1 text-[10px] font-semibold text-white">{notes.unread}</span>}</button>
                {openN && <div className="fade-in absolute right-0 mt-2 w-80 rounded-xl border border-slate-200 bg-white shadow-lg">
                  <div className="flex items-center justify-between border-b border-slate-100 px-4 py-2.5"><p className="text-sm font-semibold">Notifications</p>
                    <button onClick={() => { setOpenN(false); setPrefsOpen(true) }} className="flex items-center gap-1 text-xs text-slate-500 hover:text-indigo-600"><Settings className="h-3.5 w-3.5" />Preferences</button></div>
                  <ul className="max-h-80 divide-y divide-slate-100 overflow-y-auto">
                    {notes?.notifications?.length ? notes.notifications.map(n => <li key={n.id} className="px-4 py-2.5 text-sm"><p>{n.message}</p><p className="text-xs text-slate-400">{fmtTime(n.at)}</p></li>)
                      : <li className="px-4 py-6 text-center text-sm text-slate-500">No notifications</li>}
                  </ul></div>}
              </div>
            </div>
          </header>
          <main className="mx-auto max-w-7xl p-6">
            {params.get('welcome') && <div className="fade-in mb-6 flex flex-wrap items-start justify-between gap-3 rounded-xl border border-indigo-200 bg-indigo-50 p-4 text-sm text-indigo-900">
              <div><p className="font-semibold">Welcome to PrintFlow AI, {me.user.name.split(' ')[0]}! Your shop “{me.business.name}” is ready.</p>
                <p className="mt-1">Next: 1) fill in your <Link className="underline" to="profile">Shop Profile</Link> so customers can find you · 2) check your prices on <Link className="underline" to="pricing">Pricing</Link> · 3) add your real stock on <Link className="underline" to="inventory">Inventory</Link> · 4) share your customer link: <code className="rounded bg-white px-1.5 py-0.5">{window.location.origin}/shop/{me.business.slug}</code></p></div>
              <button className="text-xs text-indigo-700 hover:underline" onClick={() => setParams({})}>Dismiss</button></div>}
            <Outlet /></main>
        </div>
      </div>
      <Toast toast={toast} />
      <NotificationPrefs open={prefsOpen} onClose={() => { setPrefsOpen(false); loadNotes() }} base="/api/owner/notification-preferences" auth />
    </Ctx.Provider>
  )
}

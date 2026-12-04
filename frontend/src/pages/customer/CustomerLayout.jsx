import { useEffect, useState, createContext, useContext, useCallback } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { Home, Compass, MessageSquare, Package, UserCircle, LogOut, Bell } from 'lucide-react'
import { api, getCustomerToken, setCustomerToken, fmtTime } from '../../api'
import { Logo, Spinner, Toast, useToast } from '../../components/ui'
import { ModeBadge } from '../CustomerPortal'

const NAV = [['', 'Home', Home], ['shops', 'Explore Shops', Compass], ['chats', 'My Chats', MessageSquare],
  ['orders', 'My Orders', Package], ['profile', 'Profile', UserCircle]]
const Ctx = createContext(null)
export const useCustomer = () => useContext(Ctx)

export default function CustomerLayout() {
  const nav = useNavigate()
  const [me, setMe] = useState(null), [mode, setMode] = useState(null)
  const [toast, showToast] = useToast()
  const refreshMe = useCallback(() => api('/api/customer/me', { auth: 'customer' }).then(setMe), [])
  useEffect(() => {
    if (!getCustomerToken()) { nav('/login', { replace: true }); return }
    refreshMe().catch(() => nav('/login', { replace: true }))
    api('/api/public/mode').then(setMode).catch(() => {})
    const out = () => nav('/login', { replace: true }); window.addEventListener('pf-customer-logout', out)
    return () => window.removeEventListener('pf-customer-logout', out)
  }, [nav, refreshMe])
  if (!me) return <Spinner />
  const logout = async () => {
    try { await api('/api/customer/auth/logout', { method: 'POST', auth: 'customer' }) } catch { /* token may already be invalid */ }
    setCustomerToken(null); nav('/')
  }
  return (
    <Ctx.Provider value={{ me, setMe, refreshMe, toast: showToast }}>
      <div className="min-h-screen pb-16 md:pb-0">
        <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/90 backdrop-blur">
          <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3">
            <NavLink to="/app"><Logo /></NavLink>
            <nav className="hidden items-center gap-1 md:flex">
              {NAV.map(([to, label, I]) => <NavLink key={to} to={to} end={to === ''}
                className={({ isActive }) => `flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition ${isActive ? 'bg-indigo-50 text-indigo-700' : 'text-slate-600 hover:bg-slate-100'}`}><I className="h-4 w-4" />{label}</NavLink>)}
            </nav>
            <div className="flex items-center gap-3">
              {mode && <ModeBadge mode={mode.mode} label={mode.label} />}
              <CustomerBell />
              <span className="hidden text-sm text-slate-600 lg:block">{me.name.split(' ')[0]}</span>
              <button onClick={logout} title="Log out" className="rounded-lg p-2 text-slate-500 hover:bg-slate-100"><LogOut className="h-4 w-4" /></button>
            </div>
          </div>
        </header>
        <main className="mx-auto max-w-7xl overflow-x-hidden px-4 py-6"><Outlet /></main>
        {/* mobile bottom navigation */}
        <nav className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-5 border-t border-slate-200 bg-white md:hidden">
          {NAV.map(([to, label, I]) => <NavLink key={to} to={to} end={to === ''}
            className={({ isActive }) => `flex flex-col items-center gap-0.5 py-2 text-[10px] font-medium ${isActive ? 'text-indigo-700' : 'text-slate-500'}`}><I className="h-5 w-5" />{label.replace('My ', '').replace(' Shops', '')}</NavLink>)}
        </nav>
      </div>
      <Toast toast={toast} />
    </Ctx.Provider>
  )
}

function CustomerBell() {
  const [n, setN] = useState(null), [open, setOpen] = useState(false)
  const load = useCallback(() => api('/api/customer/notifications', { auth: 'customer' }).then(setN).catch(() => {}), [])
  useEffect(() => { load(); const t = setInterval(load, 20000); return () => clearInterval(t) }, [load])
  const toggle = () => { setOpen(!open); if (!open && n?.unread) api('/api/customer/notifications/read', { method: 'POST', auth: 'customer' }).then(load) }
  return (
    <div className="relative">
      <button onClick={toggle} className="relative rounded-lg p-2 text-slate-500 hover:bg-slate-100" title="Notifications"><Bell className="h-5 w-5" />
        {n?.unread > 0 && <span className="absolute right-1 top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-violet-600 px-1 text-[10px] font-semibold text-white">{n.unread}</span>}</button>
      {open && <div className="fade-in absolute right-0 z-40 mt-2 w-80 max-w-[90vw] rounded-xl border border-slate-200 bg-white shadow-lg">
        <p className="border-b border-slate-100 px-4 py-2.5 text-sm font-semibold">Notifications</p>
        <ul className="max-h-96 divide-y divide-slate-100 overflow-y-auto">{n?.notifications?.length ? n.notifications.map(x => <li key={x.id} className={`px-4 py-2.5 text-sm ${x.read ? '' : 'bg-indigo-50/40'}`}>
          <p>{x.message}</p><p className="text-xs text-slate-400">{x.shop && `${x.shop} · `}{fmtTime(x.at)}</p></li>) : <li className="px-4 py-6 text-center text-sm text-slate-500">No notifications yet</li>}</ul>
        <NavLink to="profile" onClick={() => setOpen(false)} className="block border-t border-slate-100 px-4 py-2 text-xs text-indigo-600">Notification preferences →</NavLink></div>}
    </div>
  )
}

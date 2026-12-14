import { ChevronsLeft, ChevronsRight, LogOut, Menu, X } from 'lucide-react'
import { useState } from 'react'
import { NavLink } from 'react-router-dom'
import NotificationBell from '../components/NotificationBell'
import { cx } from '../components/ui'
import { useAuth } from '../lib/auth'

// Shared shell: collapsible sidebar (desktop), slide-in drawer (mobile/tablet), top bar.
export default function Shell({ nav, brand, topLeft, children }) {
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem('cc_sidebar') === '1')
  const [mobile, setMobile] = useState(false)
  const { user, logout } = useAuth()
  const toggle = () => { localStorage.setItem('cc_sidebar', collapsed ? '0' : '1'); setCollapsed(!collapsed) }

  const links = (
    <nav className="flex-1 overflow-y-auto scroll-thin px-2 py-3 space-y-0.5" aria-label="Main">
      {nav.map((item) => item.section ? (
        !collapsed && <p key={item.section} className="px-3 pt-4 pb-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">{item.section}</p>
      ) : (
        <NavLink key={item.to} to={item.to} end={item.end} onClick={() => setMobile(false)} title={collapsed ? item.label : undefined}
          className={({ isActive }) => cx('flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors',
            isActive ? 'bg-brand-700 text-white' : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900')}>
          <item.icon className="h-5 w-5 shrink-0" aria-hidden />
          {!collapsed && <span className="truncate flex-1">{item.label}</span>}
          {!collapsed && item.badge}
        </NavLink>
      ))}
    </nav>
  )

  return (
    <div className="min-h-screen flex">
      {/* desktop sidebar */}
      <aside className={cx('hidden lg:flex flex-col bg-white border-r border-slate-200 sticky top-0 h-screen transition-[width]', collapsed ? 'w-[72px]' : 'w-64')}>
        <div className="h-16 flex items-center px-4 border-b border-slate-100">{brand(collapsed)}</div>
        {links}
        <button onClick={toggle} className="m-2 flex items-center justify-center gap-2 rounded-lg py-2 text-sm text-slate-500 hover:bg-slate-100" aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}>
          {collapsed ? <ChevronsRight className="h-4 w-4" /> : <><ChevronsLeft className="h-4 w-4" />Collapse</>}
        </button>
      </aside>
      {/* mobile drawer */}
      {mobile && (
        <div className="lg:hidden fixed inset-0 z-50 bg-slate-900/40" onClick={() => setMobile(false)}>
          <aside className="w-72 h-full bg-white flex flex-col" onClick={(e) => e.stopPropagation()}>
            <div className="h-16 flex items-center justify-between px-4 border-b border-slate-100">{brand(false)}
              <button onClick={() => setMobile(false)} aria-label="Close menu" className="p-2"><X className="h-5 w-5" /></button></div>
            {links}
          </aside>
        </div>
      )}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-16 bg-white/90 backdrop-blur border-b border-slate-200 sticky top-0 z-30 flex items-center gap-3 px-3 sm:px-6 no-print">
          <button className="lg:hidden p-2 rounded-lg hover:bg-slate-100" onClick={() => setMobile(true)} aria-label="Open menu"><Menu className="h-5 w-5" /></button>
          <div className="flex-1 min-w-0">{topLeft}</div>
          <NotificationBell />
          <div className="hidden sm:block text-right leading-tight">
            <p className="text-sm font-medium text-slate-800">{user?.full_name || user?.username}</p>
            <p className="text-xs text-slate-500">{user?.is_platform_admin ? 'Super Admin' : user?.email}</p>
          </div>
          <button onClick={logout} className="rounded-lg p-2 text-slate-600 hover:bg-slate-100" title="Log out" aria-label="Log out"><LogOut className="h-5 w-5" /></button>
        </header>
        <main className="flex-1 p-3 sm:p-6 max-w-[1600px] w-full mx-auto">{children}</main>
      </div>
    </div>
  )
}

export function Logo({ collapsed, sub }) {
  return (
    <div className="flex items-center gap-2.5 min-w-0">
      <img src="/favicon.svg" alt="" className="h-9 w-9 shrink-0" />
      {!collapsed && <div className="min-w-0 leading-tight"><p className="font-bold text-slate-900">Central Cafe</p>{sub && <p className="text-xs text-slate-500 truncate">{sub}</p>}</div>}
    </div>
  )
}

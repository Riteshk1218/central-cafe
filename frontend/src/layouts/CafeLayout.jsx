import { BarChart3, Bike, Boxes, ChefHat, ClipboardList, CreditCard, Globe, LayoutDashboard, LayoutGrid, Lock, Map, Receipt,
  Settings, ShoppingCart, Tag, Truck, UserCog, Users, UtensilsCrossed, Wallet, LifeBuoy } from 'lucide-react'
import { Link, Navigate, Outlet, useLocation } from 'react-router-dom'
import ErrorBoundary from '../components/ErrorBoundary'
import { ErrorBox, Spinner, UpgradeNotice } from '../components/ui'
import { useAuth } from '../lib/auth'
import { CafeProvider, useCafe } from '../lib/cafe'
import { d } from '../lib/format'
import Shell, { Logo } from './Shell'

const ICONS = { dashboard: LayoutDashboard, floor: Map, pos: ShoppingCart, orders: ClipboardList, kitchen: ChefHat, areas: LayoutGrid,
  tables: UtensilsCrossed, menu: Receipt, offers: Tag, customers: Users, employees: UserCog, inventory: Boxes, suppliers: Truck,
  expenses: Wallet, reports: BarChart3, website: Globe, integrations: Bike, subscription: CreditCard, settings: Settings }
const PATHS = { dashboard: '/app', floor: '/app/floor', pos: '/app/pos', orders: '/app/orders', kitchen: '/app/kitchen', areas: '/app/areas',
  tables: '/app/tables', menu: '/app/menu', offers: '/app/offers', customers: '/app/customers', employees: '/app/employees',
  inventory: '/app/inventory', suppliers: '/app/suppliers', expenses: '/app/expenses', reports: '/app/reports', website: '/app/website',
  integrations: '/app/integrations', subscription: '/app/subscription', settings: '/app/settings' }
const SECTIONS = { dashboard: 'Operations', areas: 'Setup', customers: 'Business', subscription: 'Account' }

function SubscriptionBanner({ sub }) {
  if (!sub) return null
  if (sub.status === 'expired') return (
    <div className="mb-4 rounded-lg bg-red-600 text-white px-4 py-2.5 text-sm flex flex-wrap items-center gap-2">
      <strong>Subscription expired.</strong> Premium features are paused, your data is safe.
      <Link to="/app/subscription" className="underline font-medium">Renew now</Link>
    </div>)
  if (sub.status === 'grace') return (
    <div className="mb-4 rounded-lg bg-orange-500 text-white px-4 py-2.5 text-sm">
      Subscription ended on {d(sub.end_date)}. Grace period until {d(sub.grace_until)}. <Link to="/app/subscription" className="underline font-medium">Renew</Link>
    </div>)
  if (sub.days_left !== null && sub.days_left <= 7) return (
    <div className="mb-4 rounded-lg bg-amber-100 text-amber-900 px-4 py-2.5 text-sm">
      Your {sub.status === 'trial' ? 'free trial' : `${sub.plan} plan`} ends in {sub.days_left} day{sub.days_left === 1 ? '' : 's'}. <Link to="/app/subscription" className="underline font-medium">Choose a plan</Link>
    </div>)
  return null
}

function Inner() {
  const { ctx, error } = useCafe()
  const { user, switchCafe } = useAuth()
  const location = useLocation()
  if (error) return <div className="p-6 max-w-lg mx-auto"><ErrorBox error={error} /></div>
  if (!ctx) return <Spinner label="Opening your cafe..." />
  const nav = []
  ctx.modules.forEach((m) => {
    if (SECTIONS[m.key]) nav.push({ section: SECTIONS[m.key] })
    nav.push({ to: PATHS[m.key], label: m.label, icon: ICONS[m.key], end: m.key === 'dashboard',
      badge: m.locked ? <Lock className="h-3.5 w-3.5 text-amber-500" aria-label="Upgrade needed" /> : null })
  })
  nav.push({ to: '/app/support', label: 'Help & Support', icon: LifeBuoy })
  const memberships = user?.memberships || []
  return (
    <Shell nav={nav} brand={(c) => <Logo collapsed={c} sub={ctx.cafe.name} />}
      topLeft={
        <div className="flex items-center gap-2 min-w-0">
          {memberships.length > 1 ? (
            <select aria-label="Switch cafe" className="h-9 rounded-lg border border-slate-300 px-2 text-sm max-w-[220px]" value={ctx.cafe.slug} onChange={(e) => switchCafe(e.target.value)}>
              {memberships.map((m) => <option key={m.cafe_slug} value={m.cafe_slug}>{m.cafe_name}</option>)}
            </select>
          ) : <span className="font-semibold text-slate-800 truncate">{ctx.cafe.name}</span>}
          <span className="hidden md:inline text-xs rounded-full bg-slate-100 px-2 py-0.5 text-slate-600">{ctx.membership.role}</span>
          {ctx.subscription.plan && <span className="hidden md:inline text-xs rounded-full bg-brand-50 text-brand-800 px-2 py-0.5">{ctx.subscription.plan} · {ctx.subscription.status}</span>}
        </div>
      }>
      <SubscriptionBanner sub={ctx.subscription} />
      <ErrorBoundary key={location.pathname}><Outlet /></ErrorBoundary>
    </Shell>
  )
}

export default function CafeLayout() {
  const { user } = useAuth()
  if (!user) return <Navigate to="/login" replace />
  if (!user.memberships.length) return <Navigate to={user.is_platform_admin ? '/admin' : '/register'} replace />
  return <CafeProvider><Inner /></CafeProvider>
}

// Gate a page by permission/feature; shows a friendly upgrade card when the plan lacks the feature.
export function Gate({ perm, feature, children }) {
  const { can, feature: has, ctx } = useCafe()
  if (perm && !can(perm)) return <div className="max-w-lg mx-auto mt-10"><ErrorBox error={{ message: 'You do not have access to this page. Ask your cafe owner.' }} /></div>
  if (feature && !has(feature)) {
    return <div className="max-w-xl mx-auto mt-10"><UpgradeNotice message={`${ctx?.feature_labels?.[feature] || feature} is not included in your ${ctx?.subscription?.plan || 'current'} plan.`} /></div>
  }
  return children
}

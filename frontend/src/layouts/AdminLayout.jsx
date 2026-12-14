import { Activity, BarChart3, Building2, CreditCard, FileText, LayoutDashboard, LifeBuoy, Megaphone, Package, Settings, Users } from 'lucide-react'
import { Navigate, Outlet, useLocation } from 'react-router-dom'
import ErrorBoundary from '../components/ErrorBoundary'
import { useAuth } from '../lib/auth'
import Shell, { Logo } from './Shell'

const NAV = [
  { to: '/admin', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { section: 'Cafes' },
  { to: '/admin/cafes', label: 'Cafes', icon: Building2 },
  { to: '/admin/users', label: 'Users', icon: Users },
  { section: 'Billing' },
  { to: '/admin/plans', label: 'Plans & Features', icon: Package },
  { to: '/admin/payments', label: 'Payment Requests', icon: CreditCard },
  { to: '/admin/invoices', label: 'Invoices', icon: FileText },
  { section: 'Platform' },
  { to: '/admin/reports', label: 'Reports', icon: BarChart3 },
  { to: '/admin/support', label: 'Support', icon: LifeBuoy },
  { to: '/admin/announcements', label: 'Announcements', icon: Megaphone },
  { to: '/admin/activity', label: 'Activity Log', icon: Activity },
  { to: '/admin/settings', label: 'Settings', icon: Settings },
]

export default function AdminLayout() {
  const { user } = useAuth()
  const location = useLocation()
  if (!user) return <Navigate to="/login" replace />
  if (!user.is_platform_admin) return <Navigate to="/app" replace />
  return (
    <Shell nav={NAV} brand={(c) => <Logo collapsed={c} sub="Super Admin" />} topLeft={<span className="font-semibold text-slate-800">Platform administration</span>}>
      <ErrorBoundary key={location.pathname}><Outlet /></ErrorBoundary>
    </Shell>
  )
}

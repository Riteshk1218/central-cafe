import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { ConfirmProvider, Spinner, ToastProvider } from './components/ui'
import AdminLayout from './layouts/AdminLayout'
import CafeLayout, { Gate } from './layouts/CafeLayout'
import { AuthProvider, useAuth } from './lib/auth'
import { storefrontSlugFromHost } from './lib/host'
import ErrorBoundary from './components/ErrorBoundary'

const Landing = lazy(() => import('./pages/auth/Landing'))
const Login = lazy(() => import('./pages/auth/Login'))
const Register = lazy(() => import('./pages/auth/Register'))
const Store = lazy(() => import('./pages/store/Store'))

const A = {
  Dashboard: lazy(() => import('./pages/admin/Dashboard')),
  Cafes: lazy(() => import('./pages/admin/Cafes')),
  CafeDetail: lazy(() => import('./pages/admin/CafeDetail')),
  Users: lazy(() => import('./pages/admin/Users')),
  Plans: lazy(() => import('./pages/admin/Plans')),
  Payments: lazy(() => import('./pages/admin/Payments')),
  Invoices: lazy(() => import('./pages/admin/Invoices')),
  Reports: lazy(() => import('./pages/admin/Reports')),
  Support: lazy(() => import('./pages/admin/Support')),
  Announcements: lazy(() => import('./pages/admin/Announcements')),
  Activity: lazy(() => import('./pages/admin/Activity')),
  Settings: lazy(() => import('./pages/admin/Settings')),
}
const C = {
  Dashboard: lazy(() => import('./pages/cafe/Dashboard')),
  Floor: lazy(() => import('./pages/cafe/FloorMap')),
  POS: lazy(() => import('./pages/cafe/POS')),
  Orders: lazy(() => import('./pages/cafe/Orders')),
  Kitchen: lazy(() => import('./pages/cafe/Kitchen')),
  Areas: lazy(() => import('./pages/cafe/Areas')),
  Tables: lazy(() => import('./pages/cafe/Tables')),
  Menu: lazy(() => import('./pages/cafe/Menu')),
  Offers: lazy(() => import('./pages/cafe/Offers')),
  Customers: lazy(() => import('./pages/cafe/Customers')),
  Employees: lazy(() => import('./pages/cafe/Employees')),
  Inventory: lazy(() => import('./pages/cafe/Inventory')),
  Suppliers: lazy(() => import('./pages/cafe/Suppliers')),
  Expenses: lazy(() => import('./pages/cafe/Expenses')),
  Reports: lazy(() => import('./pages/cafe/Reports')),
  Website: lazy(() => import('./pages/cafe/Website')),
  Integrations: lazy(() => import('./pages/cafe/Integrations')),
  Subscription: lazy(() => import('./pages/cafe/Subscription')),
  Settings: lazy(() => import('./pages/cafe/Settings')),
  Support: lazy(() => import('./pages/cafe/Support')),
  Receipt: lazy(() => import('./pages/cafe/Receipt')),
  Invoice: lazy(() => import('./pages/cafe/InvoicePrint')),
}

function Home() {
  const { user } = useAuth()
  if (!user) return <Landing />
  return <Navigate to={user.is_platform_admin && !user.memberships.length ? '/admin' : '/app'} replace />
}

function Routed() {
  const { ready } = useAuth()
  const hostSlug = storefrontSlugFromHost()
  if (hostSlug) return <Store slug={hostSlug} />  // cafe subdomain -> customer website
  if (!ready) return <Spinner />
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route path="/site/:slug/*" element={<Store />} />
      <Route path="/admin" element={<AdminLayout />}>
        <Route index element={<A.Dashboard />} />
        <Route path="cafes" element={<A.Cafes />} />
        <Route path="cafes/:id" element={<A.CafeDetail />} />
        <Route path="users" element={<A.Users />} />
        <Route path="plans" element={<A.Plans />} />
        <Route path="payments" element={<A.Payments />} />
        <Route path="invoices" element={<A.Invoices />} />
        <Route path="invoices/:id" element={<C.Invoice admin />} />
        <Route path="reports" element={<A.Reports />} />
        <Route path="support" element={<A.Support />} />
        <Route path="announcements" element={<A.Announcements />} />
        <Route path="activity" element={<A.Activity />} />
        <Route path="settings" element={<A.Settings />} />
      </Route>
      <Route path="/app" element={<CafeLayout />}>
        <Route index element={<Gate perm="dashboard.view"><C.Dashboard /></Gate>} />
        <Route path="floor" element={<Gate perm="floor.view"><C.Floor /></Gate>} />
        <Route path="pos" element={<Gate perm="orders.create"><C.POS /></Gate>} />
        <Route path="orders" element={<Gate perm="orders.view"><C.Orders /></Gate>} />
        <Route path="orders/:id/receipt" element={<Gate perm="orders.view"><C.Receipt /></Gate>} />
        <Route path="kitchen" element={<Gate perm="kitchen.view" feature="kitchen_display"><C.Kitchen /></Gate>} />
        <Route path="areas" element={<Gate perm="floor.manage_layout"><C.Areas /></Gate>} />
        <Route path="tables" element={<Gate perm="floor.manage_layout"><C.Tables /></Gate>} />
        <Route path="menu" element={<Gate perm="menu.manage"><C.Menu /></Gate>} />
        <Route path="offers" element={<Gate perm="offers.manage"><C.Offers /></Gate>} />
        <Route path="customers" element={<Gate perm="customers.view"><C.Customers /></Gate>} />
        <Route path="employees" element={<Gate perm="employees.manage"><C.Employees /></Gate>} />
        <Route path="inventory" element={<Gate perm="inventory.manage" feature="inventory"><C.Inventory /></Gate>} />
        <Route path="suppliers" element={<Gate perm="inventory.manage" feature="inventory"><C.Suppliers /></Gate>} />
        <Route path="expenses" element={<Gate perm="expenses.manage"><C.Expenses /></Gate>} />
        <Route path="reports" element={<Gate perm="reports.view" feature="reports"><C.Reports /></Gate>} />
        <Route path="website" element={<Gate perm="website.manage" feature="customer_website"><C.Website /></Gate>} />
        <Route path="integrations" element={<Gate perm="integrations.manage" feature="delivery_integrations"><C.Integrations /></Gate>} />
        <Route path="subscription" element={<Gate perm="subscription.manage"><C.Subscription /></Gate>} />
        <Route path="subscription/invoices/:id" element={<Gate perm="subscription.manage"><C.Invoice /></Gate>} />
        <Route path="settings" element={<Gate perm="settings.manage"><C.Settings /></Gate>} />
        <Route path="support" element={<C.Support />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <ToastProvider>
        <ConfirmProvider>
          <AuthProvider>
            <ErrorBoundary>
              <Suspense fallback={<Spinner />}>
                <Routed />
              </Suspense>
            </ErrorBoundary>
          </AuthProvider>
        </ConfirmProvider>
      </ToastProvider>
    </BrowserRouter>
  )
}

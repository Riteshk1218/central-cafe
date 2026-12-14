import { BarChart3, ChefHat, Globe, Map, QrCode, ShieldCheck, Tag, Users } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useEffect, useState } from 'react'
import { api } from '../../lib/api'
import { inr } from '../../lib/format'

const FEATURES = [
  [Map, 'Visual floor map', 'Drag-and-drop tables, live colours for every table status.'],
  [QrCode, 'QR table ordering', 'Guests scan, order and request the bill from their phone.'],
  [ChefHat, 'Kitchen display', 'Tickets with timers so nothing gets forgotten.'],
  [Tag, 'Offers and coupons', 'Happy hours, BOGO, festival tiers and coupon codes.'],
  [Globe, 'Your own website', 'Branded menu, offers and online ordering for every cafe.'],
  [BarChart3, 'Reports', 'Sales, products, dining areas, expenses and profit estimates.'],
  [Users, 'Staff roles', 'Owner, manager, cashier, waiter, kitchen with custom permissions.'],
  [ShieldCheck, 'Secure by design', 'Every cafe\'s data is completely separate.'],
]

export default function Landing() {
  const [plans, setPlans] = useState([])
  useEffect(() => { api('/plans/', { auth: false, cafe: false }).then((ps) => setPlans(ps.map((p) => [p.name, p.is_custom_pricing ? null : p.price_monthly, p.description]))).catch(() => {}) }, [])
  return (
    <div className="min-h-screen bg-gradient-to-b from-brand-50 to-white">
      <header className="max-w-6xl mx-auto flex items-center justify-between p-4 sm:p-6">
        <div className="flex items-center gap-2"><img src="/favicon.svg" className="h-9 w-9" alt="" /><span className="font-bold text-lg">Central Cafe</span></div>
        <div className="flex gap-2">
          <Link to="/login" className="h-10 px-4 inline-flex items-center rounded-lg text-sm font-medium text-slate-700 hover:bg-white">Log in</Link>
          <Link to="/register" className="h-10 px-4 inline-flex items-center rounded-lg text-sm font-medium bg-brand-700 text-white hover:bg-brand-800">Start free trial</Link>
        </div>
      </header>
      <section className="max-w-6xl mx-auto px-4 sm:px-6 pt-10 pb-16 text-center">
        <h1 className="text-4xl sm:text-5xl font-bold text-slate-900 tracking-tight">Run your whole cafe from one screen</h1>
        <p className="mt-4 text-lg text-slate-600 max-w-2xl mx-auto">Billing, tables, kitchen, menu, offers, staff, inventory and your own ordering website. Built for Indian cafes, simple enough for every staff member.</p>
        <div className="mt-8 flex justify-center gap-3">
          <Link to="/register" className="h-12 px-6 inline-flex items-center rounded-lg font-medium bg-brand-700 text-white hover:bg-brand-800">Create your cafe - 14 days free</Link>
        </div>
      </section>
      <section className="max-w-6xl mx-auto px-4 sm:px-6 grid sm:grid-cols-2 lg:grid-cols-4 gap-4 pb-16">
        {FEATURES.map(([Icon, t, d]) => (
          <div key={t} className="bg-white rounded-xl border border-slate-200 p-5">
            <Icon className="h-6 w-6 text-brand-700" />
            <h3 className="mt-3 font-semibold">{t}</h3>
            <p className="text-sm text-slate-600 mt-1">{d}</p>
          </div>
        ))}
      </section>
      <section className="max-w-6xl mx-auto px-4 sm:px-6 pb-20">
        <h2 className="text-2xl font-bold text-center">Simple monthly plans</h2>
        <div className="mt-6 grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {plans.map(([n, p, desc]) => (
            <div key={n} className="bg-white rounded-xl border border-slate-200 p-6 text-center">
              <p className="font-semibold">{n}</p>
              <p className="text-3xl font-bold mt-2">{p ? inr(p, { whole: true }) : 'Custom'}</p>
              <p className="text-sm text-slate-500">{p ? 'per month' : 'talk to us'}</p>
              {desc && <p className="text-xs text-slate-500 mt-3">{desc}</p>}
            </div>
          ))}
        </div>
      </section>
      <footer className="text-center text-sm text-slate-500 pb-8">© Central Cafe</footer>
    </div>
  )
}

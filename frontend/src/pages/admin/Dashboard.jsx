import { AlertCircle, Building2, CalendarClock, CheckCircle2, Clock, CreditCard, IndianRupee, PauseCircle, TrendingUp } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Card, DataTable, ErrorBox, PageHeader, Spinner, StatCard, StatusBadge } from '../../components/ui'
import { d, dt, inr } from '../../lib/format'
import { useApi } from '../../lib/hooks'

export default function AdminDashboard() {
  const { data, error, reload } = useApi('/admin/dashboard/')
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (!data) return <Spinner />
  return (
    <div className="space-y-6">
      <PageHeader title="Platform overview" subtitle="All registered cafes, subscriptions and payments at a glance." />
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
        <StatCard label="Registered cafes" value={data.total_cafes} icon={Building2} to="/admin/cafes" />
        <StatCard label="Active cafes" value={data.active_cafes} icon={CheckCircle2} tone="green" />
        <StatCard label="On trial" value={data.trial_cafes} icon={Clock} tone="blue" />
        <StatCard label="Suspended" value={data.suspended_cafes} icon={PauseCircle} tone="red" />
        <StatCard label="Active subscriptions" value={data.active_subscriptions} hint={`${data.grace_subscriptions} in grace period`} icon={TrendingUp} tone="purple" />
        <StatCard label="Expired subscriptions" value={data.expired_subscriptions} icon={AlertCircle} tone="yellow" />
        <StatCard label="Monthly recurring revenue" value={inr(data.mrr, { whole: true })} icon={IndianRupee} tone="green" />
        <StatCard label="Total collected" value={inr(data.total_revenue, { whole: true })} icon={CreditCard} tone="slate" />
      </div>
      {data.pending_payments > 0 && (
        <Link to="/admin/payments" className="block rounded-xl bg-amber-50 border border-amber-200 p-4 text-amber-900 font-medium hover:bg-amber-100">
          {data.pending_payments} payment request{data.pending_payments > 1 ? 's' : ''} waiting for verification →
        </Link>
      )}
      <div className="grid lg:grid-cols-3 gap-4">
        <Card title="Revenue by month" className="lg:col-span-2">
          {data.revenue_by_month.length ? (
            <div className="h-64"><ResponsiveContainer><BarChart data={data.revenue_by_month}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="month" tickFormatter={(m) => m?.slice(0, 7)} fontSize={12} />
              <YAxis fontSize={12} /><Tooltip formatter={(v) => inr(v)} /><Bar dataKey="total" fill="#0f766e" radius={[4, 4, 0, 0]} />
            </BarChart></ResponsiveContainer></div>
          ) : <p className="text-sm text-slate-500">No approved payments yet.</p>}
        </Card>
        <Card title="Upcoming renewals (14 days)" actions={<CalendarClock className="h-4 w-4 text-slate-400" />}>
          {data.upcoming_renewals.length === 0 ? <p className="text-sm text-slate-500">No renewals due.</p> : (
            <ul className="space-y-3">{data.upcoming_renewals.map((r) => (
              <li key={r.cafe_id} className="flex justify-between text-sm">
                <Link to={`/admin/cafes/${r.cafe_id}`} className="font-medium hover:underline">{r.cafe}</Link>
                <span className="text-slate-500">{r.plan} · {r.days_left}d</span>
              </li>))}</ul>
          )}
        </Card>
      </div>
      <div className="grid lg:grid-cols-2 gap-4">
        <Card title="Recent registrations" padded={false}>
          <div className="p-3"><DataTable rows={data.recent_registrations} sortable={false} columns={[
            { key: 'name', label: 'Cafe', render: (r) => <Link className="font-medium hover:underline" to={`/admin/cafes/${r.id}`}>{r.name}</Link> },
            { key: 'plan_name', label: 'Plan' },
            { key: 'subscription_status', label: 'Status', render: (r) => <StatusBadge status={r.subscription_status} /> },
            { key: 'created_at', label: 'Joined', render: (r) => d(r.created_at) },
          ]} /></div>
        </Card>
        <Card title="Recent platform activity">
          <ul className="space-y-2.5 max-h-80 overflow-y-auto scroll-thin">
            {data.recent_activity.map((a) => (
              <li key={a.id} className="text-sm flex justify-between gap-3">
                <span><span className="font-medium">{a.action}</span>{a.cafe && <span className="text-slate-500"> · {a.cafe}</span>}{a.message && <span className="text-slate-500"> · {a.message}</span>}</span>
                <span className="text-xs text-slate-400 whitespace-nowrap">{dt(a.at)}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </div>
  )
}

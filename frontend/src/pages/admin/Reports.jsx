import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Card, DataTable, ErrorBox, PageHeader, Spinner, StatCard } from '../../components/ui'
import { inr, label } from '../../lib/format'
import { useApi } from '../../lib/hooks'

const COLORS = ['#0f766e', '#f59e0b', '#6366f1', '#ef4444', '#10b981', '#64748b']

export default function AdminReports() {
  const { data, error } = useApi('/admin/reports/')
  if (error) return <ErrorBox error={error} />
  if (!data) return <Spinner />
  return (
    <div className="space-y-5">
      <PageHeader title="Platform reports" subtitle="Subscription revenue and growth across all cafes." />
      <div className="grid sm:grid-cols-3 gap-4">
        <StatCard label="MRR" value={inr(data.mrr, { whole: true })} />
        <StatCard label="Revenue collected (all time)" value={inr(data.revenue_by_plan.reduce((s, r) => s + Number(r.total), 0), { whole: true })} tone="green" />
        <StatCard label="Orders processed (30 days, all cafes)" value={data.platform_orders_30d} tone="blue" />
      </div>
      <div className="grid lg:grid-cols-2 gap-4">
        <Card title="Subscription revenue by month"><div className="h-64"><ResponsiveContainer><BarChart data={data.revenue_by_month}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="month" tickFormatter={(m) => m.slice(0, 7)} fontSize={12} /><YAxis fontSize={12} />
          <Tooltip formatter={(v) => inr(v)} /><Bar dataKey="total" fill="#0f766e" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer></div></Card>
        <Card title="New cafes by month"><div className="h-64"><ResponsiveContainer><BarChart data={data.registrations_by_month}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="month" tickFormatter={(m) => m.slice(0, 7)} fontSize={12} /><YAxis allowDecimals={false} fontSize={12} />
          <Tooltip /><Bar dataKey="count" fill="#f59e0b" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer></div></Card>
        <Card title="Revenue by plan"><div className="h-64"><ResponsiveContainer><PieChart>
          <Pie data={data.revenue_by_plan.map((r) => ({ name: r.plan__name, value: Number(r.total) }))} dataKey="value" nameKey="name" outerRadius={90} label>
            {data.revenue_by_plan.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}</Pie><Tooltip formatter={(v) => inr(v)} /></PieChart></ResponsiveContainer></div></Card>
        <Card title="By payment method & city" padded={false}><div className="p-3 grid sm:grid-cols-2 gap-3">
          <DataTable rows={data.revenue_by_method} rowKey="method" columns={[{ key: 'method', label: 'Method', render: (r) => label(r.method) }, { key: 'total', label: 'Total', align: 'right', render: (r) => inr(r.total) }]} />
          <DataTable rows={data.cafes_by_city} rowKey="city" columns={[{ key: 'city', label: 'City', render: (r) => r.city || 'Unknown' }, { key: 'count', label: 'Cafes', align: 'right' }]} />
        </div></Card>
      </div>
    </div>
  )
}

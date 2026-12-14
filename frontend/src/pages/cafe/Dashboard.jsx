import { AlertTriangle, CheckCircle2, ClipboardList, Clock, IndianRupee, Map, ShoppingCart, Tag, Wallet } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Alert, Button, Card, ErrorBox, PageHeader, Spinner, StatCard, StatusBadge } from '../../components/ui'
import { useCafe } from '../../lib/cafe'
import { d, inr, label, time } from '../../lib/format'
import { useApi } from '../../lib/hooks'

export default function CafeDashboard() {
  const { data, error, reload } = useApi('/cafe/dashboard/', null, { interval: 30000 })
  const { ctx, can } = useCafe()
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (!data) return <Spinner />
  const empty = data.tables.total === 0
  return (
    <div className="space-y-5">
      <PageHeader title={`Good ${new Date().getHours() < 12 ? 'morning' : new Date().getHours() < 17 ? 'afternoon' : 'evening'}!`}
        subtitle={`Here is how ${ctx.cafe.name} is doing today.`}
        actions={<>{can('orders.create') && <Link to="/app/pos"><Button icon={ShoppingCart}>New order</Button></Link>}
          {can('floor.view') && <Link to="/app/floor"><Button variant="secondary" icon={Map}>Floor map</Button></Link>}</>} />
      {data.announcements.map((a) => <Alert key={a.id} tone={a.level === 'warning' ? 'warning' : a.level === 'success' ? 'success' : 'info'}><strong>{a.title}</strong> {a.body}</Alert>)}
      {empty && can('floor.manage_layout') && (
        <Card><div className="flex flex-wrap items-center gap-4"><div className="flex-1"><h3 className="font-semibold">Let's set up your cafe</h3>
          <p className="text-sm text-slate-500">1. Create dining areas · 2. Add tables · 3. Add your menu · 4. Start billing</p></div>
          <Link to="/app/areas"><Button>Create dining areas</Button></Link><Link to="/app/menu"><Button variant="secondary">Add menu</Button></Link></div></Card>
      )}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
        <StatCard label="Today's sales" value={inr(data.today_sales, { whole: true })} hint={`Net ${inr(data.net_sales, { whole: true })} excl. GST`} icon={IndianRupee} tone="green" />
        <StatCard label="Total orders" value={data.total_orders} icon={ClipboardList} to="/app/orders" />
        <StatCard label="Pending orders" value={data.pending_orders} icon={Clock} tone="yellow" to="/app/orders" />
        <StatCard label="Completed" value={data.completed_orders} hint={`${data.cancelled_orders} cancelled`} icon={CheckCircle2} tone="blue" />
        <StatCard label="Table occupancy" value={`${data.tables.occupancy_percent}%`} hint={`${data.tables.occupied} occupied of ${data.tables.total}`} icon={Map} tone="purple" to="/app/floor" />
        <StatCard label="Available tables" value={data.tables.available} icon={CheckCircle2} tone="green" to="/app/floor" />
        <StatCard label="Expenses today" value={inr(data.expenses_today, { whole: true })} icon={Wallet} tone="red" to="/app/expenses" />
        <StatCard label="Active offers" value={data.active_offers} icon={Tag} tone="yellow" to="/app/offers" />
      </div>
      <div className="grid lg:grid-cols-3 gap-4">
        <Card title="Sales - last 7 days" className="lg:col-span-2">
          <div className="h-64"><ResponsiveContainer><AreaChart data={data.week_sales.map((x) => ({ ...x, sales: Number(x.sales) }))}>
            <defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#0f766e" stopOpacity={0.3} /><stop offset="100%" stopColor="#0f766e" stopOpacity={0} /></linearGradient></defs>
            <CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="date" tickFormatter={(v) => new Date(v).toLocaleDateString('en-IN', { weekday: 'short' })} fontSize={12} />
            <YAxis fontSize={12} /><Tooltip formatter={(v) => inr(v)} labelFormatter={d} /><Area type="monotone" dataKey="sales" stroke="#0f766e" fill="url(#g)" strokeWidth={2} />
          </AreaChart></ResponsiveContainer></div>
        </Card>
        <Card title="Subscription">
          <p className="text-lg font-semibold">{data.subscription.plan || 'No plan'}</p>
          <StatusBadge status={data.subscription.status} />
          <p className="text-sm text-slate-500 mt-2">Renews / ends on <strong>{d(data.subscription.end_date)}</strong>{data.subscription.days_left !== null && ` (${data.subscription.days_left} days)`}</p>
          {can('subscription.manage') && <Link to="/app/subscription"><Button variant="soft" className="mt-3 w-full">Manage subscription</Button></Link>}
        </Card>
      </div>
      <div className="grid lg:grid-cols-3 gap-4">
        <Card title="Popular items (30 days)">
          {data.popular_items.length === 0 ? <p className="text-sm text-slate-500">No sales yet.</p> : (
            <ol className="space-y-2">{data.popular_items.map((p, i) => (
              <li key={p.product_name} className="flex justify-between text-sm"><span><span className="text-slate-400 mr-2">{i + 1}.</span>{p.product_name}</span><span className="text-slate-500">{p.qty} sold</span></li>))}</ol>)}
        </Card>
        <Card title="Low stock alerts" actions={data.low_stock.length > 0 && <AlertTriangle className="h-4 w-4 text-amber-500" />}>
          {data.low_stock.length === 0 ? <p className="text-sm text-slate-500">All stock levels are fine.</p> : (
            <ul className="space-y-2">{data.low_stock.map((s) => <li key={s.id} className="flex justify-between text-sm"><span>{s.name}</span><span className="text-red-600 font-medium">{Number(s.stock_quantity)} {s.unit}</span></li>)}</ul>)}
        </Card>
        <Card title="Recent orders" actions={<Link to="/app/orders" className="text-sm text-brand-700 hover:underline">View all</Link>}>
          <ul className="space-y-2">{data.recent_orders.map((o) => (
            <li key={o.id} className="flex items-center justify-between text-sm gap-2">
              <span>#{o.number} <span className="text-slate-500">{o.table ? `· ${o.table}` : `· ${label(o.order_type)}`} · {time(o.created_at)}</span></span>
              <span className="flex items-center gap-2"><StatusBadge status={o.status} /><span className="font-medium">{inr(o.grand_total, { whole: true })}</span></span>
            </li>))}
            {data.recent_orders.length === 0 && <li className="text-sm text-slate-500">No orders yet today.</li>}</ul>
        </Card>
      </div>
    </div>
  )
}

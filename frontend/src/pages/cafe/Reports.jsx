import { Download, Printer } from 'lucide-react'
import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Alert, Button, Card, DataTable, ErrorBox, Field, Input, PageHeader, Spinner, StatCard, Tabs, useToast } from '../../components/ui'
import { api } from '../../lib/api'
import { d, daysAgo, inr, label, num, today } from '../../lib/format'
import { useApi } from '../../lib/hooks'

const KINDS = [
  { value: 'summary', label: 'Profit summary' }, { value: 'daily', label: 'Daily sales' }, { value: 'monthly', label: 'Monthly sales' },
  { value: 'products', label: 'Items' }, { value: 'channels', label: 'Channels' }, { value: 'areas', label: 'Dining areas' },
  { value: 'floor', label: 'Tables & occupancy' }, { value: 'payments', label: 'Payments' }, { value: 'expenses', label: 'Expenses' },
  { value: 'inventory', label: 'Inventory' },
]
const money = (k, l) => ({ key: k, label: l, align: 'right', render: (r) => inr(r[k] || 0) })
const n = (k, l) => ({ key: k, label: l, align: 'right', render: (r) => num(r[k] || 0) })

function Chart({ rows, x, y, fmt }) {
  if (!rows?.length) return null
  return (
    <div className="h-64 mb-4"><ResponsiveContainer><BarChart data={rows.map((r) => ({ ...r, [y]: Number(r[y] || 0) }))}>
      <CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey={x} fontSize={11} tickFormatter={fmt} /><YAxis fontSize={11} width={60} />
      <Tooltip formatter={(v) => inr(v)} labelFormatter={fmt} /><Bar dataKey={y} fill="#0f766e" radius={[4, 4, 0, 0]} />
    </BarChart></ResponsiveContainer></div>
  )
}

function Summary({ data }) {
  if (!data?.revenue) return <p className="text-sm text-slate-500 py-8 text-center">{EMPTY}</p>
  const r = data.revenue
  return (
    <div className="space-y-4">
      <div><h3 className="text-sm font-semibold text-slate-500 uppercase tracking-wide mb-2">Revenue</h3>
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <StatCard label="Gross sales (incl. GST)" value={inr(r.gross_sales)} hint={`${r.orders} completed orders`} />
          <StatCard label="GST collected" value={inr(r.tax_collected)} hint="Payable to government" tone="orange" />
          <StatCard label="Refunds" value={inr(r.refunds)} tone="red" />
          <StatCard label="Net revenue" value={inr(r.net_revenue)} hint={`Avg bill ${inr(r.average_bill)} · Discounts ${inr(r.discounts_given)}`} />
        </div></div>
      <div><h3 className="text-sm font-semibold text-slate-500 uppercase tracking-wide mb-2">Costs</h3>
        <div className="grid grid-cols-2 lg:grid-cols-3 gap-3">
          <StatCard label="Expenses" value={inr(data.expenses.total)} tone="red" />
          <StatCard label="Ingredient cost (estimate)" value={inr(data.costs.ingredient_cost_estimate)} hint="From recipes of items sold" tone="orange" />
          <StatCard label="Wastage (for information)" value={inr(data.costs.wastage_cost_estimate)} tone="slate" />
        </div></div>
      <Card>
        <p className="text-sm text-slate-500">Estimated profit</p>
        <p className={`text-3xl font-bold ${Number(data.estimated_profit) < 0 ? 'text-red-700' : 'text-green-700'}`}>{inr(data.estimated_profit)}</p>
        <p className="text-xs text-slate-500 mt-2">{data.note}</p>
      </Card>
    </div>
  )
}

const EMPTY = 'No data for these dates yet. Completed orders, expenses and stock changes will show up here.'
const list = (v) => (Array.isArray(v) ? v : [])

function Body({ kind, data }) {
  if (data === null || data === undefined) return <p className="text-sm text-slate-500 py-8 text-center">{EMPTY}</p>
  if (kind === 'summary') return <Summary data={data} />
  if (Array.isArray(data) && data.length === 0) return <p className="text-sm text-slate-500 py-8 text-center">{EMPTY}</p>
  if (kind === 'daily' || kind === 'monthly') {
    const fmt = (v) => (kind === 'daily' ? new Date(v).toLocaleDateString('en-IN', { day: '2-digit', month: 'short' }) : new Date(v).toLocaleDateString('en-IN', { month: 'short', year: '2-digit' }))
    return <><Chart rows={data} x="period" y="sales" fmt={fmt} />
      <DataTable rows={data} rowKey="period" columns={[{ key: 'period', label: kind === 'daily' ? 'Date' : 'Month', render: (r) => (kind === 'daily' ? d(r.period) : fmt(r.period)) }, n('orders', 'Orders'), money('discount', 'Discounts'), money('tax', 'GST'), money('sales', 'Sales')]} /></>
  }
  if (kind === 'products') return <><Chart rows={data.slice(0, 12)} x="product_name" y="sales" />
    <DataTable rows={data} rowKey="product_name" columns={[{ key: 'product_name', label: 'Item' }, n('quantity', 'Qty sold'), money('discount', 'Discounts'), money('sales', 'Sales (before discount)')]} /></>
  if (kind === 'channels') return <DataTable rows={data.map((r, i) => ({ ...r, id: i }))} columns={[{ key: 'order_type', label: 'Order type', render: (r) => label(r.order_type) }, { key: 'source', label: 'Source', render: (r) => label(r.source) }, n('orders', 'Orders'), money('sales', 'Sales')]} />
  if (kind === 'areas') return <><Chart rows={data} x="area__name" y="sales" /><DataTable rows={data} rowKey="area__name" columns={[{ key: 'area__name', label: 'Area', render: (r) => r.area__name || 'No area' }, n('orders', 'Orders'), money('sales', 'Sales')]} /></>
  if (kind === 'payments') return <DataTable rows={data} rowKey="method" columns={[{ key: 'method', label: 'Method', render: (r) => label(r.method) }, n('count', 'Payments'), money('amount', 'Amount')]} />
  if (kind === 'expenses') return <div className="space-y-4">
    <StatCard label="Total expenses" value={inr(data.total)} tone="red" />
    <div className="grid lg:grid-cols-2 gap-4">
      <Card title="By category"><DataTable rows={list(data.by_category)} rowKey="category__name" columns={[{ key: 'category__name', label: 'Category' }, n('count', 'Entries'), money('amount', 'Amount')]} /></Card>
      <Card title="By payment method"><DataTable rows={list(data.by_method)} rowKey="payment_method" columns={[{ key: 'payment_method', label: 'Method', render: (r) => label(r.payment_method) }, money('amount', 'Amount')]} /></Card>
    </div></div>
  if (kind === 'inventory') return <div className="space-y-4">
    <div className="grid grid-cols-2 gap-3"><StatCard label="Stock value" value={inr(data.total_value)} /><StatCard label="Low-stock items" value={data.low_stock_count} tone={data.low_stock_count ? 'red' : 'green'} /></div>
    <Card title="Current stock"><DataTable rows={list(data.stock)} rowKey="name" columns={[{ key: 'name', label: 'Ingredient' }, { key: 'stock_quantity', label: 'Stock', align: 'right', render: (r) => `${num(r.stock_quantity)} ${r.unit}` }, money('cost_per_unit', 'Cost/unit'), money('value', 'Value')]} /></Card>
    <Card title="Movements in period"><DataTable rows={list(data.movements).map((m, i) => ({ ...m, id: i }))} columns={[{ key: 'ingredient__name', label: 'Ingredient' }, { key: 'kind', label: 'Type', render: (r) => label(r.kind) }, n('qty', 'Quantity')]} /></Card>
  </div>
  if (kind === 'floor') return <div className="space-y-4">
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
      <StatCard label="Occupied now" value={`${data.current?.occupied ?? 0} / ${data.current?.total ?? 0}`} />
      <StatCard label="Avg time at table" value={`${data.average_occupancy_minutes} min`} />
      <StatCard label="Table turnover / day" value={data.table_turnover_per_day} />
      <StatCard label="Seatings in period" value={data.sessions} />
    </div>
    <div className="grid lg:grid-cols-2 gap-4">
      <Card title="Sales by area"><DataTable rows={list(data.sales_by_area)} rowKey="area__name" columns={[{ key: 'area__name', label: 'Area' }, n('orders', 'Orders'), money('sales', 'Sales')]} /></Card>
      <Card title="Busiest hours (seatings started)"><Chart rows={list(data.peak_hours).map((h) => ({ ...h, label: `${h.hour}:00` }))} x="label" y="sessions" /></Card>
    </div>
    <Card title="Sales by table"><DataTable rows={list(data.sales_by_table)} rowKey="table__number" columns={[{ key: 'table__number', label: 'Table' }, { key: 'area__name', label: 'Area' }, n('orders', 'Orders'), money('sales', 'Sales')]} /></Card>
  </div>
  return null
}

export default function Reports() {
  const toast = useToast()
  const [kind, setKind] = useState('summary')
  const [from, setFrom] = useState(daysAgo(29))
  const [to, setTo] = useState(today())
  const { data, error, loading } = useApi(`/cafe/reports/${kind}/`, { from, to })
  const csvAvailable = ['daily', 'monthly', 'products', 'areas', 'channels', 'payments'].includes(kind)
  const downloadCsv = async () => {
    try {
      const res = await api(`/cafe/reports/${kind}/`, { params: { from, to, format_csv: 1 }, raw: true })
      if (!res.ok) throw new Error('Export failed')
      const url = URL.createObjectURL(await res.blob())
      const a = document.createElement('a'); a.href = url; a.download = `${kind}-${from}-${to}.csv`; a.click(); URL.revokeObjectURL(url)
    } catch (e) { toast.error(e) }
  }
  return (
    <div>
      <PageHeader title="Reports" subtitle="Based on completed orders. Profit figures are estimates to help decisions, not accounting statements."
        actions={<>
          {csvAvailable && <Button variant="secondary" icon={Download} onClick={downloadCsv}>Export CSV</Button>}
          <Button variant="secondary" icon={Printer} onClick={() => window.print()}>Print</Button></>} />
      <div className="flex flex-wrap items-end gap-3 mb-4 no-print">
        <Field label="From"><Input type="date" value={from} max={to} onChange={(e) => setFrom(e.target.value)} /></Field>
        <Field label="To"><Input type="date" value={to} min={from} max={today()} onChange={(e) => setTo(e.target.value)} /></Field>
        {[[0, 'Today'], [6, '7 days'], [29, '30 days'], [89, '90 days']].map(([n2, l]) => (
          <Button key={l} size="sm" variant="ghost" onClick={() => { setFrom(daysAgo(n2)); setTo(today()) }}>{l}</Button>))}
      </div>
      <Tabs value={kind} onChange={setKind} tabs={KINDS} className="mb-4 no-print" />
      {error ? (error.isUpgrade ? <Alert tone="warning">{error.message}</Alert> : <ErrorBox error={error} />) :
        // Only draw once the answer for *this* tab has arrived: the previous tab's data has a different shape.
        loading || !data || data.kind !== kind ? <Spinner /> :
        <Card><Body kind={kind} data={data.data} /></Card>}
    </div>
  )
}

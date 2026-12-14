import { Plus } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import OrderPanel from '../../components/OrderPanel'
import { Badge, Button, Card, DataTable, ErrorBox, Input, PageHeader, Pagination, SearchBox, Select, Spinner, StatusBadge, Tabs } from '../../components/ui'
import { inr, label, time, dt } from '../../lib/format'
import { useApi, useDebounced } from '../../lib/hooks'

const TABS = [['', 'All'], ['new', 'New'], ['accepted', 'Accepted'], ['preparing', 'Preparing'], ['ready', 'Ready'], ['served', 'Served'], ['completed', 'Completed'], ['cancelled', 'Cancelled']]

export default function Orders() {
  const [params, setParams] = useSearchParams()
  const [status, setStatus] = useState('')
  const [type, setType] = useState('')
  const [source, setSource] = useState('')
  const [date, setDate] = useState('')
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const q = useDebounced(search)
  const { data, error, reload } = useApi('/cafe/orders/', { status, order_type: type, source, date, search: q, page }, { interval: 10000 })
  const [open, setOpen] = useState(params.get('open') ? Number(params.get('open')) : null)
  useEffect(() => { if (params.get('open')) setOpen(Number(params.get('open'))) }, [params])
  return (
    <div>
      <PageHeader title="Orders" subtitle="All dine-in, takeaway, delivery, website and QR orders. Auto-refreshes every 10 seconds."
        actions={<Link to="/app/pos"><Button icon={Plus}>New order</Button></Link>} />
      <Tabs tabs={TABS.map(([v, l]) => ({ value: v, label: l }))} value={status} onChange={(v) => { setStatus(v); setPage(1) }} className="mb-4" />
      <Card padded={false}>
        <div className="flex flex-wrap gap-3 p-4 border-b border-slate-100">
          <SearchBox value={search} onChange={setSearch} placeholder="Order no., customer, table..." className="w-full sm:w-64" />
          <Select value={type} onChange={(e) => setType(e.target.value)} placeholder="All types" className="w-full sm:w-40" options={['dine_in', 'takeaway', 'delivery'].map((v) => ({ value: v, label: label(v) }))} />
          <Select value={source} onChange={(e) => setSource(e.target.value)} placeholder="All channels" className="w-full sm:w-40" options={['pos', 'website', 'qr', 'swiggy', 'zomato', 'other_platform'].map((v) => ({ value: v, label: label(v) }))} />
          <Input type="date" value={date} onChange={(e) => setDate(e.target.value)} className="w-full sm:w-44" aria-label="Date" />
        </div>
        <div className="p-2 sm:p-4">
          {error ? <ErrorBox error={error} onRetry={reload} /> : !data ? <Spinner /> : (
            <DataTable rows={data.results} onRowClick={(r) => setOpen(r.id)} empty="No orders found." columns={[
              { key: 'number', label: 'Order', render: (r) => <span className="font-semibold">#{r.number}</span> },
              { key: 'created_at', label: 'Time', render: (r) => <span title={dt(r.created_at)}>{time(r.created_at)}</span> },
              { key: 'order_type', label: 'Type', render: (r) => <div className="flex gap-1"><Badge>{label(r.order_type)}</Badge>{r.source !== 'pos' && <Badge tone="purple">{label(r.source)}</Badge>}</div> },
              { key: 'table_number', label: 'Table', render: (r) => r.table_number || '-' },
              { key: 'customer_name', label: 'Customer' },
              { key: 'item_count', label: 'Items', align: 'right' },
              { key: 'grand_total', label: 'Total', align: 'right', render: (r) => inr(r.grand_total) },
              { key: 'payment_status', label: 'Payment', render: (r) => <StatusBadge status={r.payment_status} /> },
              { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> },
            ]} />)}
          {data && <Pagination page={page} count={data.count} onChange={setPage} />}
        </div>
      </Card>
      <OrderPanel open={!!open} orderId={open} onClose={() => { setOpen(null); if (params.get('open')) setParams({}) }} onChanged={() => reload(true)} />
    </div>
  )
}

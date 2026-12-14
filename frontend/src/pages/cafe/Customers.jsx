import { useState } from 'react'
import CrudPage from '../../components/CrudPage'
import { DataTable, Drawer, ErrorBox, Spinner, StatusBadge } from '../../components/ui'
import { useCafe } from '../../lib/cafe'
import { d, dt, inr } from '../../lib/format'
import { useApi } from '../../lib/hooks'

function CustomerOrders({ customer, onClose }) {
  const { data, error } = useApi(customer ? `/cafe/customers/${customer.id}/orders/` : null, null, { enabled: !!customer })
  return (
    <Drawer open={!!customer} onClose={onClose} title={customer ? `${customer.name} · order history` : ''} width="max-w-xl">
      {customer && (
        <div className="space-y-4">
          <div className="grid grid-cols-3 gap-3 text-center">
            <div className="rounded-lg bg-slate-50 p-3"><p className="text-xs text-slate-500">Orders</p><p className="font-semibold">{customer.total_orders}</p></div>
            <div className="rounded-lg bg-slate-50 p-3"><p className="text-xs text-slate-500">Total spent</p><p className="font-semibold">{inr(customer.total_spent)}</p></div>
            <div className="rounded-lg bg-slate-50 p-3"><p className="text-xs text-slate-500">Last visit</p><p className="font-semibold text-sm">{d(customer.last_order_at)}</p></div>
          </div>
          {error ? <ErrorBox error={error} /> : !data ? <Spinner /> : <DataTable rows={data} empty="No orders yet." columns={[
            { key: 'number', label: '#' }, { key: 'created_at', label: 'Date', render: (r) => dt(r.created_at) },
            { key: 'order_type', label: 'Type', render: (r) => <StatusBadge status={r.order_type} /> },
            { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> },
            { key: 'grand_total', label: 'Total', align: 'right', render: (r) => inr(r.grand_total) }]} />}
        </div>
      )}
    </Drawer>
  )
}

export default function Customers() {
  const { can } = useCafe()
  const [viewing, setViewing] = useState(null)
  const manage = can('customers.manage')
  return (
    <>
      <CrudPage title="Customers" subtitle="Everyone who ordered with a phone number. Totals count completed orders only."
        endpoint="/cafe/customers/" createLabel="Add customer" canCreate={manage} canEdit={manage} canDelete={manage}
        deleteMessage="The customer's past orders stay; only the profile is removed."
        rowActions={(r) => <button className="text-sm text-brand-700 underline px-2" onClick={() => setViewing(r)}>History</button>}
        columns={[
          { key: 'name', label: 'Name', render: (r) => <span className="font-medium">{r.name}</span> },
          { key: 'phone', label: 'Phone' }, { key: 'email', label: 'Email' },
          { key: 'total_orders', label: 'Orders', align: 'right' },
          { key: 'total_spent', label: 'Spent', align: 'right', render: (r) => inr(r.total_spent || 0) },
          { key: 'last_order_at', label: 'Last order', render: (r) => d(r.last_order_at) },
        ]}
        fields={[
          { name: 'name', label: 'Name', required: true }, { name: 'phone', label: 'Phone', required: true, type: 'tel' },
          { name: 'email', label: 'Email', type: 'email' }, { name: 'birthday', label: 'Birthday', type: 'date', hint: 'Used for birthday offers' },
          { name: 'address', label: 'Address', type: 'textarea' }, { name: 'notes', label: 'Notes', type: 'textarea' },
          { name: 'marketing_opt_in', label: 'Agreed to receive offers', type: 'toggle' },
        ]} />
      <CustomerOrders customer={viewing} onClose={() => setViewing(null)} />
    </>
  )
}

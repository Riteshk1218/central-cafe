import { Plus } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import CrudPage, { FormFields } from '../../components/CrudPage'
import { Button, Modal, useToast } from '../../components/ui'
import { post } from '../../lib/api'
import { d, inr } from '../../lib/format'
import { useApi } from '../../lib/hooks'

export default function Invoices() {
  const nav = useNavigate()
  const toast = useToast()
  const cafes = useApi('/admin/cafes/', { page_size: 500 }).data?.results || []
  const plans = useApi('/admin/plans/').data || []
  const [form, setForm] = useState(null)
  const gen = async () => {
    try { const inv = await post('/admin/invoices/generate/', form); toast.success('Invoice created'); nav(`/admin/invoices/${inv.id}`) } catch (e) { toast.error(e) }
  }
  return (
    <>
      <CrudPage title="Invoices" subtitle="Generated automatically when a payment is approved. Click to view or print." endpoint="/admin/invoices/"
        canCreate={false} canEdit={false} canDelete={false}
        headerActions={<Button variant="secondary" icon={Plus} onClick={() => setForm({})}>Manual invoice</Button>}
        rowActions={(r) => <Button size="sm" variant="ghost" onClick={() => nav(`/admin/invoices/${r.id}`)}>Open</Button>}
        columns={[
          { key: 'number', label: 'Invoice', render: (r) => <span className="font-medium">{r.number}</span> },
          { key: 'cafe_name', label: 'Cafe' }, { key: 'plan_name', label: 'Plan' },
          { key: 'period', label: 'Period', render: (r) => `${d(r.period_start)} - ${d(r.period_end)}` },
          { key: 'total', label: 'Total', align: 'right', render: (r) => inr(r.total) },
          { key: 'created_at', label: 'Issued', render: (r) => d(r.created_at) },
        ]} fields={[]} />
      <Modal open={!!form} onClose={() => setForm(null)} title="Manual invoice" footer={<><Button variant="secondary" onClick={() => setForm(null)}>Cancel</Button><Button onClick={gen}>Generate</Button></>}>
        {form && <FormFields values={form} setValues={setForm} fields={[
          { name: 'cafe', label: 'Cafe', type: 'select', options: cafes.map((c) => ({ value: c.id, label: c.name })), required: true },
          { name: 'plan', label: 'Plan', type: 'select', options: plans.map((p) => ({ value: p.id, label: p.name })), required: true },
          { name: 'period_start', label: 'Period start', type: 'date', required: true }, { name: 'period_end', label: 'Period end', type: 'date', required: true },
          { name: 'amount', label: 'Amount (Rs)', type: 'number', required: true }]} />}
        <p className="text-xs text-slate-500 mt-3">Manual invoices do not change subscriptions. Use them for offline Enterprise agreements.</p>
      </Modal>
    </>
  )
}

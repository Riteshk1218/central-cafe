import { ExternalLink, FileText } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { FormFields } from '../../components/CrudPage'
import { Button, Card, DataTable, ErrorBox, Modal, PageHeader, Spinner, StatusBadge, Tabs, useConfirm, useToast } from '../../components/ui'
import { patch, post } from '../../lib/api'
import { d, dt, inr, label } from '../../lib/format'
import { useApi } from '../../lib/hooks'

export default function CafeDetail() {
  const { id } = useParams()
  const { data, error, reload } = useApi(`/admin/cafes/${id}/profile/`)
  const plans = useApi('/admin/plans/').data || []
  const toast = useToast()
  const confirm = useConfirm()
  const [tab, setTab] = useState('overview')
  const [planForm, setPlanForm] = useState(null)
  const [edit, setEdit] = useState(null)
  if (error) return <ErrorBox error={error} />
  if (!data) return <Spinner />
  const c = data.cafe
  const act = async (fn, msg) => { try { await fn(); toast.success(msg); reload(true); return true } catch (e) { toast.error(e); return false } }
  const suspend = async () => {
    const reason = await confirm({ title: `Suspend ${c.name}?`, message: 'Staff will not be able to use the cafe panel. Data is kept.', input: 'Reason (shown to the owner)', required: true, confirmText: 'Suspend' })
    if (reason) act(() => post(`/admin/cafes/${id}/suspend/`, { reason }, { cafe: false }), 'Cafe suspended')
  }
  return (
    <div className="space-y-5">
      <PageHeader back="/admin/cafes" title={c.name} subtitle={`${c.slug} · joined ${d(c.created_at)}`} actions={<>
        <a href={c.storefront_url} target="_blank" rel="noreferrer"><Button variant="secondary" icon={ExternalLink}>Website</Button></a>
        <Button variant="secondary" onClick={() => setEdit({ ...c })}>Edit</Button>
        <Button variant="soft" onClick={() => setPlanForm({ plan: '', end_date: '', status: 'active' })}>Change plan</Button>
        {c.status === 'active' ? <Button variant="danger" onClick={suspend}>Suspend</Button>
          : <Button onClick={() => act(() => post(`/admin/cafes/${id}/reactivate/`, {}, { cafe: false }), 'Cafe reactivated')}>Reactivate</Button>}
      </>} />
      {c.status === 'suspended' && <div className="rounded-lg bg-red-50 border border-red-200 p-3 text-sm text-red-800">Suspended: {c.suspended_reason}</div>}
      <div className="grid sm:grid-cols-4 gap-3">
        <Card><p className="text-xs text-slate-500">Plan</p><p className="font-semibold">{c.plan_name || '-'}</p></Card>
        <Card><p className="text-xs text-slate-500">Subscription</p><StatusBadge status={c.subscription_status} /><p className="text-xs text-slate-500 mt-1">until {d(c.subscription_end)}</p></Card>
        <Card><p className="text-xs text-slate-500">Orders (30 days)</p><p className="font-semibold">{data.usage.orders_30d}</p></Card>
        <Card><p className="text-xs text-slate-500">Staff accounts</p><p className="font-semibold">{data.members.length}</p></Card>
      </div>
      <Tabs value={tab} onChange={setTab} tabs={[{ value: 'overview', label: 'Profile' }, { value: 'history', label: 'Subscription history' },
        { value: 'payments', label: 'Payments', count: data.payments.length }, { value: 'invoices', label: 'Invoices' }, { value: 'members', label: 'Users' }]} />
      {tab === 'overview' && (
        <Card><dl className="grid sm:grid-cols-2 gap-x-8 gap-y-3 text-sm">
          {[['Owner', `${c.owner_name} (${c.owner_email})`], ['Email', c.email], ['Phone', c.phone], ['Address', [c.address, c.city, c.state, c.pincode].filter(Boolean).join(', ')],
            ['GSTIN', c.gstin], ['Custom domain', c.custom_domain]].map(([k, v]) => <div key={k}><dt className="text-slate-500">{k}</dt><dd className="font-medium">{v || '-'}</dd></div>)}
        </dl></Card>
      )}
      {tab === 'history' && <Card padded={false}><div className="p-3"><DataTable rows={data.subscription_history} columns={[
        { key: 'event', label: 'Event', render: (r) => label(r.event) }, { key: 'plan_name', label: 'Plan' },
        { key: 'start_date', label: 'From', render: (r) => d(r.start_date) }, { key: 'end_date', label: 'To', render: (r) => d(r.end_date) },
        { key: 'amount', label: 'Amount', align: 'right', render: (r) => inr(r.amount) }, { key: 'note', label: 'Note' }, { key: 'created_at', label: 'When', render: (r) => dt(r.created_at) }]} /></div></Card>}
      {tab === 'payments' && <Card padded={false}><div className="p-3"><DataTable rows={data.payments} columns={[
        { key: 'created_at', label: 'Submitted', render: (r) => dt(r.created_at) }, { key: 'plan_name', label: 'Plan' },
        { key: 'amount', label: 'Amount', render: (r) => inr(r.amount) }, { key: 'method', label: 'Method', render: (r) => label(r.method) },
        { key: 'utr', label: 'UTR' }, { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> }]} /></div>
        <p className="px-4 pb-3 text-sm"><Link to="/admin/payments" className="text-brand-700 hover:underline">Review payments →</Link></p></Card>}
      {tab === 'invoices' && <Card padded={false}><div className="p-3"><DataTable rows={data.invoices} columns={[
        { key: 'number', label: 'Invoice', render: (r) => <Link className="text-brand-700 hover:underline inline-flex items-center gap-1" to={`/admin/invoices/${r.id}`}><FileText className="h-4 w-4" />{r.number}</Link> },
        { key: 'plan_name', label: 'Plan' }, { key: 'period', label: 'Period', render: (r) => `${d(r.period_start)} - ${d(r.period_end)}` },
        { key: 'total', label: 'Total', align: 'right', render: (r) => inr(r.total) }]} /></div></Card>}
      {tab === 'members' && <Card padded={false}><div className="p-3"><DataTable rows={data.members} columns={[
        { key: 'name', label: 'Name' }, { key: 'email', label: 'Email' }, { key: 'role', label: 'Role' },
        { key: 'is_active', label: 'Active', render: (r) => (r.is_active ? 'Yes' : 'No') }]} /></div></Card>}

      <Modal open={!!planForm} onClose={() => setPlanForm(null)} title="Change plan manually" footer={<>
        <Button variant="secondary" onClick={() => setPlanForm(null)}>Cancel</Button>
        <Button onClick={() => act(() => post(`/admin/cafes/${id}/change-plan/`, planForm, { cafe: false }), 'Plan updated').then((ok) => ok && setPlanForm(null))}>Save</Button></>}>
        {planForm && <FormFields values={planForm} setValues={setPlanForm} fields={[
          { name: 'plan', label: 'Plan', type: 'select', options: plans.map((p) => ({ value: p.id, label: `${p.name} (${inr(p.price_monthly, { whole: true })}/mo)` })), required: true },
          { name: 'end_date', label: 'Valid until', type: 'date', required: true },
          { name: 'status', label: 'Status', type: 'select', options: [{ value: 'active', label: 'Active' }, { value: 'trial', label: 'Trial' }], placeholder: undefined },
          { name: 'custom_price', label: 'Custom monthly price (Enterprise)', type: 'number', hint: 'Leave empty to use plan price' },
          { name: 'note', label: 'Note', type: 'textarea' }]} />}
        <p className="text-xs text-slate-500 mt-3">Use this for complimentary extensions or offline agreements. Normal activations happen by approving a payment request.</p>
      </Modal>
      <Modal open={!!edit} onClose={() => setEdit(null)} title="Edit cafe" size="lg" footer={<>
        <Button variant="secondary" onClick={() => setEdit(null)}>Cancel</Button>
        <Button onClick={() => act(() => patch(`/admin/cafes/${id}/`, edit, { cafe: false }), 'Saved').then((ok) => ok && setEdit(null))}>Save</Button></>}>
        {edit && <FormFields values={edit} setValues={setEdit} fields={[
          { name: 'name', label: 'Name' }, { name: 'email', label: 'Email' }, { name: 'phone', label: 'Phone' }, { name: 'address', label: 'Address' },
          { name: 'city', label: 'City' }, { name: 'state', label: 'State' }, { name: 'pincode', label: 'PIN code' }, { name: 'gstin', label: 'GSTIN' },
          { name: 'custom_domain', label: 'Custom domain', hint: 'Future: e.g. order.mycafe.in (needs DNS setup)' }]} />}
      </Modal>
    </div>
  )
}

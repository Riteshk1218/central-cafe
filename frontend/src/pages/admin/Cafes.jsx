import { Plus } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { FormFields } from '../../components/CrudPage'
import { Button, Card, DataTable, ErrorBox, Modal, PageHeader, Pagination, SearchBox, Select, Spinner, StatusBadge, useToast } from '../../components/ui'
import { post } from '../../lib/api'
import { d } from '../../lib/format'
import { useApi, useDebounced } from '../../lib/hooks'

export default function Cafes() {
  const nav = useNavigate()
  const toast = useToast()
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [page, setPage] = useState(1)
  const q = useDebounced(search)
  const { data, error, reload } = useApi('/admin/cafes/', { search: q, status, page })
  const plans = useApi('/admin/plans/').data || []
  const [form, setForm] = useState(null)
  const [errors, setErrors] = useState(null)
  const [busy, setBusy] = useState(false)
  const fields = [
    { name: 'name', label: 'Cafe name', required: true },
    { name: 'slug', label: 'Web address (slug)', required: true, hint: 'e.g. urban-brew' },
    { name: 'owner_full_name', label: 'Owner name', required: true },
    { name: 'owner_email', label: 'Owner email', type: 'email', required: true },
    { name: 'owner_phone', label: 'Owner phone' },
    { name: 'owner_password', label: 'Temporary password', type: 'password', required: true, hint: 'Share securely; owner should change it.' },
    { name: 'city', label: 'City' },
    { name: 'plan', label: 'Plan (optional)', type: 'select', options: plans.map((p) => ({ value: p.id, label: p.name })), placeholder: 'Free trial' },
    { name: 'end_date', label: 'Plan valid until', type: 'date', hidden: (v) => !v.plan },
  ]
  const create = async () => {
    setBusy(true); setErrors(null)
    try { const c = await post('/admin/cafes/', form, { cafe: false }); toast.success('Cafe created'); setForm(null); nav(`/admin/cafes/${c.id}`) }
    catch (e) { setErrors(e.errors); toast.error(e) } finally { setBusy(false) }
  }
  return (
    <div>
      <PageHeader title="Cafes" subtitle="Every cafe registered on Central Cafe." actions={<Button icon={Plus} onClick={() => setForm({})}>Add cafe</Button>} />
      <Card padded={false}>
        <div className="flex flex-wrap gap-3 p-4 border-b border-slate-100">
          <SearchBox value={search} onChange={(v) => { setSearch(v); setPage(1) }} placeholder="Search name, owner, city..." className="w-full sm:w-80" />
          <Select value={status} onChange={(e) => setStatus(e.target.value)} placeholder="All statuses" options={[{ value: 'active', label: 'Active' }, { value: 'suspended', label: 'Suspended' }]} className="w-full sm:w-44" />
        </div>
        <div className="p-2 sm:p-4">
          {error ? <ErrorBox error={error} /> : !data ? <Spinner /> : (
            <DataTable rows={data.results} onRowClick={(r) => nav(`/admin/cafes/${r.id}`)} columns={[
              { key: 'name', label: 'Cafe', render: (r) => <div><p className="font-medium">{r.name}</p><p className="text-xs text-slate-500">{r.slug}</p></div> },
              { key: 'owner_name', label: 'Owner', render: (r) => <div><p>{r.owner_name}</p><p className="text-xs text-slate-500">{r.owner_email}</p></div> },
              { key: 'city', label: 'City' },
              { key: 'plan_name', label: 'Plan' },
              { key: 'subscription_status', label: 'Subscription', render: (r) => <StatusBadge status={r.subscription_status} /> },
              { key: 'subscription_end', label: 'Expires', render: (r) => d(r.subscription_end) },
              { key: 'status', label: 'Cafe', render: (r) => <StatusBadge status={r.status} /> },
            ]} />)}
          {data && <Pagination page={page} count={data.count} onChange={setPage} />}
        </div>
      </Card>
      <Modal open={!!form} onClose={() => setForm(null)} title="Add cafe" size="lg"
        footer={<><Button variant="secondary" onClick={() => setForm(null)}>Cancel</Button><Button loading={busy} onClick={create}>Create cafe</Button></>}>
        {form && <FormFields fields={fields} values={form} setValues={setForm} errors={errors} />}
      </Modal>
    </div>
  )
}

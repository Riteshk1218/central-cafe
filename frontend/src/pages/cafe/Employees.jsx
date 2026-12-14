import { KeyRound, LogIn, LogOut, Plus, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import CrudPage from '../../components/CrudPage'
import { Badge, Button, Card, DataTable, ErrorBox, Field, Input, Modal, Spinner, Tabs, useConfirm, useToast } from '../../components/ui'
import { api, del, post } from '../../lib/api'
import { d, dt, inr, time, today } from '../../lib/format'
import { useApi } from '../../lib/hooks'

function RoleEditor({ role, catalog, onClose, onSaved }) {
  const toast = useToast()
  const [form, setForm] = useState(role)
  const [busy, setBusy] = useState(false)
  const readOnly = role?.key === 'owner'
  if (!role) return null
  const toggle = (code) => setForm((f) => ({ ...f, permissions: f.permissions.includes(code) ? f.permissions.filter((p) => p !== code) : [...f.permissions, code] }))
  const groups = {}
  catalog.forEach((p) => { const g = p.code.split('.')[0]; (groups[g] = groups[g] || []).push(p) })
  const save = async () => {
    setBusy(true)
    try {
      const body = { name: form.name, permissions: form.permissions, ...(form.id ? {} : { key: form.key }) }
      await api(form.id ? `/cafe/roles/${form.id}/` : '/cafe/roles/', { method: form.id ? 'PATCH' : 'POST', body })
      toast.success('Role saved'); onSaved(); onClose()
    } catch (e) { toast.error(e) } finally { setBusy(false) }
  }
  return (
    <Modal open onClose={onClose} title={form.id ? `Role: ${form.name}` : 'New role'} size="lg"
      footer={<><Button variant="secondary" onClick={onClose}>Close</Button>{!readOnly && <Button loading={busy} onClick={save}>Save role</Button>}</>}>
      <div className="grid sm:grid-cols-2 gap-4 mb-4">
        <Field label="Role name" required><Input value={form.name} disabled={readOnly} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
        {!form.id && <Field label="Short code" hint="Lowercase letters, e.g. senior_waiter"><Input value={form.key} onChange={(e) => setForm({ ...form, key: e.target.value.toLowerCase().replace(/[^a-z0-9_-]/g, '') })} /></Field>}
      </div>
      {readOnly && <p className="text-sm text-slate-500 mb-3">The owner always has every permission.</p>}
      <div className="grid sm:grid-cols-2 gap-4">
        {Object.entries(groups).map(([g, perms]) => (
          <fieldset key={g} className="rounded-lg border border-slate-200 p-3">
            <legend className="px-1 text-sm font-semibold capitalize">{g}</legend>
            {perms.map((p) => (
              <label key={p.code} className="flex items-start gap-2 py-1 text-sm cursor-pointer">
                <input type="checkbox" className="mt-0.5 h-4 w-4 accent-brand-700" disabled={readOnly}
                  checked={readOnly || form.permissions.includes(p.code)} onChange={() => toggle(p.code)} />
                <span>{p.label}</span>
              </label>
            ))}
          </fieldset>
        ))}
      </div>
    </Modal>
  )
}

function Roles() {
  const { data, error, reload } = useApi('/cafe/roles/')
  const catalog = useApi('/cafe/permissions/').data || []
  const [editing, setEditing] = useState(null)
  const toast = useToast()
  const confirm = useConfirm()
  const remove = async (r) => {
    if (!(await confirm({ title: `Delete role ${r.name}?`, message: 'Only roles with no employees can be deleted.', confirmText: 'Delete' }))) return
    try { await del(`/cafe/roles/${r.id}/`); reload(true) } catch (e) { toast.error(e) }
  }
  return (
    <Card title="Roles and permissions" subtitle="Decide what each type of staff can see and do. Changes apply on their next page load."
      actions={<Button size="sm" icon={Plus} onClick={() => setEditing({ key: '', name: '', permissions: [] })}>New role</Button>}>
      {error ? <ErrorBox error={error} /> : !data ? <Spinner /> : <DataTable rows={data} onRowClick={setEditing} columns={[
        { key: 'name', label: 'Role', render: (r) => <span className="font-medium flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-brand-700" />{r.name}{r.is_system && <Badge>Default</Badge>}</span> },
        { key: 'permissions', label: 'Permissions', render: (r) => (r.key === 'owner' ? 'All' : `${r.permissions.length} of ${catalog.length}`) },
        { key: 'member_count', label: 'Employees', align: 'right' },
        { key: '_x', label: '', sort: false, align: 'right', render: (r) => !r.is_system && <Button size="sm" variant="ghost" className="text-red-600" onClick={(e) => { e.stopPropagation(); remove(r) }}>Delete</Button> }]} />}
      {editing && <RoleEditor role={editing} catalog={catalog} onClose={() => setEditing(null)} onSaved={() => reload(true)} />}
    </Card>
  )
}

function Attendance({ staff }) {
  const [date, setDate] = useState(today())
  const { data, error, reload } = useApi('/cafe/attendance/', { date })
  const toast = useToast()
  const mark = async (path) => { try { await post(`/cafe/attendance/${path}/`); toast.success('Recorded'); reload(true) } catch (e) { toast.error(e) } }
  const [form, setForm] = useState(null)
  const save = async () => {
    try { await post('/cafe/attendance/', { ...form, date }); setForm(null); reload(true); toast.success('Saved') } catch (e) { toast.error(e) }
  }
  return (
    <Card title="Attendance" actions={<>
      <Button size="sm" variant="secondary" icon={LogIn} onClick={() => mark('check-in')}>My check-in</Button>
      <Button size="sm" variant="secondary" icon={LogOut} onClick={() => mark('check-out')}>My check-out</Button>
      <Button size="sm" icon={Plus} onClick={() => setForm({ membership: '', status: 'present', note: '' })}>Mark</Button></>}>
      <Field label="Date" className="max-w-xs mb-4"><Input type="date" value={date} onChange={(e) => setDate(e.target.value)} /></Field>
      {error ? <ErrorBox error={error} /> : !data ? <Spinner /> : <DataTable rows={data.results || data} empty="No attendance recorded for this day." columns={[
        { key: 'employee_name', label: 'Employee' }, { key: 'status', label: 'Status', render: (r) => <Badge tone={r.status === 'present' ? 'green' : r.status === 'absent' ? 'red' : 'yellow'}>{r.status}</Badge> },
        { key: 'check_in', label: 'In', render: (r) => time(r.check_in) }, { key: 'check_out', label: 'Out', render: (r) => time(r.check_out) }, { key: 'note', label: 'Note' }]} />}
      <Modal open={!!form} onClose={() => setForm(null)} title={`Mark attendance · ${d(date)}`} size="sm"
        footer={<><Button variant="secondary" onClick={() => setForm(null)}>Cancel</Button><Button onClick={save} disabled={!form?.membership}>Save</Button></>}>
        {form && <div className="space-y-3">
          <Field label="Employee"><select className="w-full h-10 rounded-lg border border-slate-300 px-3" value={form.membership} onChange={(e) => setForm({ ...form, membership: e.target.value })}>
            <option value="">Select...</option>{staff.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}</select></Field>
          <Field label="Status"><select className="w-full h-10 rounded-lg border border-slate-300 px-3" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
            {['present', 'absent', 'half_day', 'leave'].map((s) => <option key={s} value={s}>{s.replace('_', ' ')}</option>)}</select></Field>
          <Field label="Note"><Input value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} /></Field>
        </div>}
      </Modal>
    </Card>
  )
}

export default function Employees() {
  const [tab, setTab] = useState('staff')
  const roles = useApi('/cafe/roles/')
  const staffList = useApi('/cafe/employees/', { page_size: 200, is_active: true })
  const roleOptions = (roles.data || []).filter((r) => r.key !== 'owner').map((r) => ({ value: r.id, label: r.name }))
  const staff = (staffList.data?.results || []).map((s) => ({ value: s.id, label: s.full_name || s.username }))
  return (
    <div>
      <Tabs value={tab} onChange={setTab} className="mb-4" tabs={[{ value: 'staff', label: 'Employees' }, { value: 'roles', label: 'Roles & permissions' }, { value: 'attendance', label: 'Attendance' }]} />
      {tab === 'staff' && (
        <CrudPage title="Employees" subtitle="Create logins for your staff. Each person sees only what their role allows."
          endpoint="/cafe/employees/" createLabel="Add employee" defaults={{ is_active: true, joined_on: today() }}
          deleteMessage="The employee's login is deactivated. Their past orders and records are kept."
          filters={[{ name: 'role', label: 'All roles', options: roleOptions }]}
          toEdit={(r) => ({ ...r, password: '' })}
          columns={[
            { key: 'full_name', label: 'Name', render: (r) => <span className="font-medium">{r.full_name}{r.is_owner && <Badge tone="brand" className="ml-2">Owner</Badge>}</span> },
            { key: 'username', label: 'Login' }, { key: 'role_name', label: 'Role' }, { key: 'designation', label: 'Designation' }, { key: 'phone', label: 'Phone' },
            { key: 'monthly_salary', label: 'Salary', align: 'right', render: (r) => (r.monthly_salary ? inr(r.monthly_salary) : '-') },
            { key: 'last_login', label: 'Last login', render: (r) => dt(r.last_login) },
            { key: 'is_active', label: 'Status', render: (r) => (r.is_active ? <Badge tone="green">Active</Badge> : <Badge tone="red">Inactive</Badge>) },
          ]}
          fields={[
            { name: 'new_full_name', label: 'Full name', required: true, hidden: (v) => !!v.id },
            { name: 'new_username', label: 'Login username', required: true, hidden: (v) => !!v.id, hint: 'Staff sign in with this' },
            { name: 'new_email', label: 'Email', type: 'email', hidden: (v) => !!v.id },
            { name: 'password', label: 'Password', type: 'password', hint: 'At least 8 characters. Leave blank when editing to keep the current one.' },
            { name: 'role', label: 'Role', type: 'select', options: roleOptions, required: true, hidden: (v) => v.is_owner },
            { name: 'designation', label: 'Designation', placeholder: 'Head chef' },
            { name: 'phone', label: 'Phone', type: 'tel' }, { name: 'joined_on', label: 'Joined on', type: 'date' },
            { name: 'monthly_salary', label: 'Monthly salary (₹)', type: 'number', step: '0.01', min: '0' },
            { name: 'is_active', label: 'Can log in', type: 'toggle', hidden: (v) => v.is_owner },
          ]}
          onSaved={() => staffList.reload(true)}
          headerActions={<span className="hidden sm:inline-flex items-center gap-1 text-xs text-slate-500"><KeyRound className="h-3.5 w-3.5" />Passwords are never shown again after saving.</span>} />
      )}
      {tab === 'roles' && <Roles />}
      {tab === 'attendance' && <Attendance staff={staff} />}
    </div>
  )
}

import { KeyRound } from 'lucide-react'
import CrudPage from '../../components/CrudPage'
import { Badge, Button, useConfirm, useToast } from '../../components/ui'
import { post } from '../../lib/api'
import { dt } from '../../lib/format'

export default function Users() {
  const confirm = useConfirm()
  const toast = useToast()
  const reset = async (u) => {
    const pw = await confirm({ title: `Reset password for ${u.username}`, message: 'Enter a new temporary password (min 8 characters). Share it securely.', input: 'New password', required: true, tone: 'primary', confirmText: 'Reset' })
    if (pw) post(`/admin/users/${u.id}/reset-password/`, { password: pw }).then(() => toast.success('Password updated')).catch(toast.error)
  }
  return (
    <CrudPage title="Users" subtitle="All people with a login: cafe owners, staff and super admins." endpoint="/admin/users/" canCreate={false} canDelete={false}
      filters={[{ name: 'is_active', label: 'Any status', options: [{ value: 'true', label: 'Active' }, { value: 'false', label: 'Disabled' }] }]}
      columns={[
        { key: 'username', label: 'User', render: (r) => <div><p className="font-medium">{r.full_name || r.username}</p><p className="text-xs text-slate-500">{r.username} · {r.email}</p></div> },
        { key: 'cafes', label: 'Cafes', sort: false, render: (r) => <span className="text-xs">{r.cafes.join(', ') || '-'}</span> },
        { key: 'is_platform_admin', label: 'Role', render: (r) => (r.is_platform_admin ? <Badge tone="purple">Super admin</Badge> : <Badge>Cafe user</Badge>) },
        { key: 'is_active', label: 'Status', render: (r) => (r.is_active ? <Badge tone="green">Active</Badge> : <Badge tone="red">Disabled</Badge>) },
        { key: 'last_login', label: 'Last login', render: (r) => dt(r.last_login) },
      ]}
      rowActions={(r) => <Button size="icon" variant="ghost" icon={KeyRound} aria-label="Reset password" onClick={() => reset(r)} />}
      fields={[
        { name: 'full_name', label: 'Full name' }, { name: 'email', label: 'Email', type: 'email' }, { name: 'phone', label: 'Phone' },
        { name: 'is_active', label: 'Account active', type: 'toggle', hint: 'Disabled users cannot log in.' },
        { name: 'is_platform_admin', label: 'Super admin', type: 'toggle', hint: 'Full access to this admin panel.' },
      ]} />
  )
}

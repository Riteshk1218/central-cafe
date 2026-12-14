import { useState } from 'react'
import { Button, Card, DataTable, Drawer, ErrorBox, PageHeader, Select, Spinner, StatusBadge, Tabs, Textarea, useToast, cx } from '../../components/ui'
import { patch, post } from '../../lib/api'
import { dt } from '../../lib/format'
import { useApi } from '../../lib/hooks'

export function TicketThread({ ticket }) {
  return (
    <div className="space-y-3">
      {ticket.messages.map((m) => (
        <div key={m.id} className={cx('rounded-lg p-3 text-sm', m.is_staff_reply ? 'bg-brand-50 ml-6' : 'bg-slate-100 mr-6')}>
          <p className="text-xs text-slate-500 mb-1">{m.is_staff_reply ? 'Central Cafe support' : m.author_name} · {dt(m.created_at)}</p>
          <p className="whitespace-pre-wrap">{m.message}</p>
        </div>
      ))}
    </div>
  )
}

export default function AdminSupport() {
  const [status, setStatus] = useState('open')
  const { data, error, reload } = useApi('/admin/support/', { status })
  const [sel, setSel] = useState(null)
  const [reply, setReply] = useState('')
  const [newStatus, setNewStatus] = useState('in_progress')
  const toast = useToast()
  const send = async () => {
    try { const t = await post(`/admin/support/${sel.id}/reply/`, { message: reply, status: newStatus }); setSel(t); setReply(''); toast.success('Reply sent'); reload(true) } catch (e) { toast.error(e) }
  }
  return (
    <div>
      <PageHeader title="Support requests" subtitle="Questions and issues from cafe owners." />
      <Tabs value={status} onChange={setStatus} className="mb-4" tabs={[{ value: 'open', label: 'Open' }, { value: 'in_progress', label: 'In progress' }, { value: 'resolved', label: 'Resolved' }, { value: '', label: 'All' }]} />
      <Card padded={false}><div className="p-2 sm:p-4">
        {error ? <ErrorBox error={error} /> : !data ? <Spinner /> : <DataTable rows={data.results} onRowClick={setSel} empty="No tickets." columns={[
          { key: 'subject', label: 'Subject', render: (r) => <span className="font-medium">{r.subject}</span> }, { key: 'cafe_name', label: 'Cafe' },
          { key: 'priority', label: 'Priority' }, { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> },
          { key: 'updated_at', label: 'Updated', render: (r) => dt(r.updated_at) }]} />}
      </div></Card>
      <Drawer open={!!sel} onClose={() => setSel(null)} title={sel?.subject} width="max-w-xl" footer={sel && (
        <div className="space-y-2">
          <Textarea placeholder="Write a reply..." value={reply} onChange={(e) => setReply(e.target.value)} />
          <div className="flex gap-2 justify-end">
            <Select value={newStatus} onChange={(e) => setNewStatus(e.target.value)} className="w-40" options={[{ value: 'in_progress', label: 'In progress' }, { value: 'resolved', label: 'Resolved' }, { value: 'closed', label: 'Closed' }]} />
            <Button onClick={send} disabled={!reply.trim()}>Send reply</Button>
            <Button variant="secondary" onClick={() => patch(`/admin/support/${sel.id}/`, { status: 'resolved' }).then(() => { reload(true); setSel(null) })}>Mark resolved</Button>
          </div>
        </div>)}>
        {sel && <><p className="text-sm text-slate-500 mb-3">{sel.cafe_name} · <StatusBadge status={sel.status} /></p><TicketThread ticket={sel} /></>}
      </Drawer>
    </div>
  )
}

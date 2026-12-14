import { LifeBuoy, Plus } from 'lucide-react'
import { useState } from 'react'
import { Button, Card, DataTable, Drawer, ErrorBox, Field, Input, Modal, PageHeader, Select, Spinner, StatusBadge, Textarea, useToast } from '../../components/ui'
import { post } from '../../lib/api'
import { dt } from '../../lib/format'
import { useApi } from '../../lib/hooks'
import { TicketThread } from '../admin/Support'

export default function Support() {
  const toast = useToast()
  const { data, error, reload } = useApi('/cafe/support/')
  const [creating, setCreating] = useState(null)
  const [sel, setSel] = useState(null)
  const [reply, setReply] = useState('')
  const create = async () => {
    try { const t = await post('/cafe/support/', creating); setCreating(null); reload(true); setSel(t); toast.success('Request sent. Our team will reply here.') } catch (e) { toast.error(e) }
  }
  const send = async () => {
    try { const t = await post(`/cafe/support/${sel.id}/reply/`, { message: reply }); setSel(t); setReply(''); reload(true) } catch (e) { toast.error(e) }
  }
  const rows = data?.results || data
  return (
    <div>
      <PageHeader title="Help & support" subtitle="Ask the Central Cafe team about billing, setup or problems."
        actions={<Button icon={Plus} onClick={() => setCreating({ subject: '', priority: 'normal', message: '' })}>New request</Button>} />
      <Card padded={false}><div className="p-2 sm:p-4">
        {error ? <ErrorBox error={error} /> : !data ? <Spinner /> : <DataTable rows={rows} onRowClick={setSel} empty="No support requests yet." columns={[
          { key: 'subject', label: 'Subject', render: (r) => <span className="font-medium flex items-center gap-2"><LifeBuoy className="h-4 w-4 text-brand-700" />{r.subject}</span> },
          { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> },
          { key: 'messages', label: 'Messages', align: 'right', render: (r) => r.messages.length },
          { key: 'updated_at', label: 'Last update', render: (r) => dt(r.updated_at) }]} />}
      </div></Card>
      <Modal open={!!creating} onClose={() => setCreating(null)} title="New support request"
        footer={<><Button variant="secondary" onClick={() => setCreating(null)}>Cancel</Button><Button onClick={create} disabled={!creating?.subject || !creating?.message}>Send</Button></>}>
        {creating && <div className="space-y-3">
          <Field label="Subject" required><Input value={creating.subject} onChange={(e) => setCreating({ ...creating, subject: e.target.value })} /></Field>
          <Field label="Priority"><Select value={creating.priority} onChange={(e) => setCreating({ ...creating, priority: e.target.value })} options={[{ value: 'low', label: 'Low' }, { value: 'normal', label: 'Normal' }, { value: 'high', label: 'High' }]} /></Field>
          <Field label="Describe the issue" required><Textarea rows={5} value={creating.message} onChange={(e) => setCreating({ ...creating, message: e.target.value })} /></Field>
        </div>}
      </Modal>
      <Drawer open={!!sel} onClose={() => setSel(null)} title={sel?.subject} width="max-w-xl" footer={sel && sel.status !== 'closed' && (
        <div className="space-y-2"><Textarea placeholder="Write a reply..." value={reply} onChange={(e) => setReply(e.target.value)} />
          <div className="flex justify-end"><Button onClick={send} disabled={!reply.trim()}>Send</Button></div></div>)}>
        {sel && <TicketThread ticket={sel} />}
      </Drawer>
    </div>
  )
}

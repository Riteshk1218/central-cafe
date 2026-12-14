import { Send } from 'lucide-react'
import { useState } from 'react'
import CrudPage, { FormFields } from '../../components/CrudPage'
import { Badge, Button, Modal, useToast } from '../../components/ui'
import { post } from '../../lib/api'
import { dt } from '../../lib/format'
import { useApi } from '../../lib/hooks'

export default function Announcements() {
  const toast = useToast()
  const cafes = useApi('/admin/cafes/', { page_size: 500 }).data?.results || []
  const [form, setForm] = useState(null)
  const send = async () => {
    try { const r = await post('/admin/notify/', form); toast.success(`Sent to ${r.sent} owner(s)`); setForm(null) } catch (e) { toast.error(e) }
  }
  return (
    <>
      <CrudPage title="Announcements" subtitle="Shown on every cafe owner's dashboard while active." endpoint="/admin/announcements/" createLabel="New announcement"
        defaults={{ level: 'info', is_active: true }}
        headerActions={<Button variant="secondary" icon={Send} onClick={() => setForm({ cafe: '' })}>Send notification</Button>}
        columns={[
          { key: 'title', label: 'Title', render: (r) => <span className="font-medium">{r.title}</span> },
          { key: 'level', label: 'Type', render: (r) => <Badge tone={r.level === 'warning' ? 'yellow' : r.level === 'success' ? 'green' : 'blue'}>{r.level}</Badge> },
          { key: 'is_active', label: 'Active', render: (r) => (r.is_active ? 'Yes' : 'No') },
          { key: 'created_at', label: 'Created', render: (r) => dt(r.created_at) }]}
        fields={[
          { name: 'title', label: 'Title', required: true, full: true }, { name: 'body', label: 'Message', type: 'textarea', required: true },
          { name: 'level', label: 'Type', type: 'select', options: [{ value: 'info', label: 'Info' }, { value: 'warning', label: 'Warning' }, { value: 'success', label: 'Good news' }], placeholder: undefined },
          { name: 'is_active', label: 'Active', type: 'toggle' },
          { name: 'starts_at', label: 'Show from (optional)', type: 'datetime-local' }, { name: 'ends_at', label: 'Show until (optional)', type: 'datetime-local' }]} />
      <Modal open={!!form} onClose={() => setForm(null)} title="Send notification to cafe owners" footer={<><Button variant="secondary" onClick={() => setForm(null)}>Cancel</Button><Button onClick={send}>Send</Button></>}>
        {form && <FormFields values={form} setValues={setForm} fields={[
          { name: 'cafe', label: 'Send to', type: 'select', options: cafes.map((c) => ({ value: c.id, label: c.name })), placeholder: 'All active cafes', full: true },
          { name: 'title', label: 'Title', required: true, full: true }, { name: 'body', label: 'Message', type: 'textarea' }]} />}
        <p className="text-xs text-slate-500 mt-3">Delivered in-app and by email (if the owner has an email). SMS/WhatsApp can be added later.</p>
      </Modal>
    </>
  )
}

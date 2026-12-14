import { CheckCircle2, Eye, XCircle } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Alert, Button, Card, DataTable, Drawer, ErrorBox, PageHeader, Pagination, Spinner, StatusBadge, Tabs, Textarea, useConfirm, useToast } from '../../components/ui'
import { openProtectedFile, post } from '../../lib/api'
import { d, dt, inr, label } from '../../lib/format'
import { useApi } from '../../lib/hooks'

export default function Payments() {
  const [status, setStatus] = useState('pending')
  const [page, setPage] = useState(1)
  const { data, error, reload } = useApi('/admin/payments/', { status, page })
  const [sel, setSel] = useState(null)
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const toast = useToast()
  const confirm = useConfirm()
  const approve = async () => {
    if (!(await confirm({ title: 'Approve this payment?', message: `Only approve after you have checked that ${inr(sel.amount)} with UTR ${sel.utr || '-'} actually reached the bank/UPI account. This activates the ${sel.plan_name} plan and creates an invoice.`, tone: 'primary', confirmText: 'Yes, payment received' }))) return
    setBusy(true)
    try { await post(`/admin/payments/${sel.id}/approve/`, { note }); toast.success('Approved. Subscription activated and invoice generated.'); setSel(null); reload(true) } catch (e) { toast.error(e) } finally { setBusy(false) }
  }
  const reject = async () => {
    const reason = await confirm({ title: 'Reject payment', message: 'Tell the cafe owner why, so they can fix it.', input: 'Reason', required: true, confirmText: 'Reject' })
    if (!reason) return
    try { await post(`/admin/payments/${sel.id}/reject/`, { reason }); toast.success('Rejected and owner notified'); setSel(null); reload(true) } catch (e) { toast.error(e) }
  }
  return (
    <div>
      <PageHeader title="Payment requests" subtitle="Verify manual UPI / bank / cash payments. A screenshot alone never activates a plan." />
      <Tabs value={status} onChange={(v) => { setStatus(v); setPage(1) }} tabs={[{ value: 'pending', label: 'Pending' }, { value: 'approved', label: 'Approved' }, { value: 'rejected', label: 'Rejected' }, { value: '', label: 'All' }]} className="mb-4" />
      <Card padded={false}><div className="p-2 sm:p-4">
        {error ? <ErrorBox error={error} /> : !data ? <Spinner /> : (
          <DataTable rows={data.results} onRowClick={(r) => { setSel(r); setNote('') }} empty="No payment requests here." columns={[
            { key: 'created_at', label: 'Submitted', render: (r) => dt(r.created_at) },
            { key: 'cafe_name', label: 'Cafe', render: (r) => <span className="font-medium">{r.cafe_name}</span> },
            { key: 'plan_name', label: 'Plan', render: (r) => `${r.plan_name} · ${r.months} mo` },
            { key: 'amount', label: 'Amount', align: 'right', render: (r) => <span className={r.amount !== r.expected_amount ? 'text-amber-700 font-medium' : ''}>{inr(r.amount)}</span> },
            { key: 'method', label: 'Method', render: (r) => label(r.method) },
            { key: 'utr', label: 'UTR / Ref' },
            { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> },
          ]} />)}
        {data && <Pagination page={page} count={data.count} onChange={setPage} />}
      </div></Card>
      <Drawer open={!!sel} onClose={() => setSel(null)} title="Payment details" footer={sel?.status === 'pending' && (
        <div className="flex gap-2 justify-end"><Button variant="danger" icon={XCircle} onClick={reject}>Reject</Button><Button icon={CheckCircle2} loading={busy} onClick={approve}>Approve & activate</Button></div>)}>
        {sel && (
          <div className="space-y-4 text-sm">
            <dl className="grid grid-cols-2 gap-3">
              {[['Cafe', sel.cafe_name], ['Plan', `${sel.plan_name} (${sel.billing_cycle}, ${sel.months} month)`], ['Amount paid', inr(sel.amount)], ['Expected', inr(sel.expected_amount)],
                ['Method', label(sel.method)], ['UTR / Ref', sel.utr || '-'], ['Payment date', d(sel.payment_date)], ['Submitted', dt(sel.created_at)], ['Note', sel.note || '-'], ['Status', sel.status]].map(([k, v]) => (
                <div key={k}><dt className="text-slate-500 text-xs">{k}</dt><dd className="font-medium">{v}</dd></div>))}
            </dl>
            {sel.amount !== sel.expected_amount && <Alert tone="warning">Amount differs from the plan price ({inr(sel.expected_amount)}). Check before approving.</Alert>}
            <div>
              <p className="text-xs text-slate-500 mb-1">Proof</p>
              {sel.proofs.length === 0 ? <p>No file uploaded.</p> : sel.proofs.map((p) => (
                <Button key={p.id} variant="secondary" size="sm" icon={Eye} onClick={() => openProtectedFile(`/admin/payment-proofs/${p.id}/`).catch(toast.error)}>View {p.name}</Button>))}
            </div>
            {sel.status === 'pending' && <div><p className="text-xs text-slate-500 mb-1">Internal note (optional)</p><Textarea value={note} onChange={(e) => setNote(e.target.value)} /></div>}
            {sel.status === 'rejected' && <Alert tone="error">Rejected: {sel.rejection_reason}</Alert>}
            {sel.invoice_id && <Link className="text-brand-700 hover:underline" to={`/admin/invoices/${sel.invoice_id}`}>Open invoice {sel.invoice_number}</Link>}
          </div>
        )}
      </Drawer>
    </div>
  )
}

import { Check, FileText, Paperclip, Upload, X } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Alert, Badge, Button, Card, DataTable, ErrorBox, Field, Input, Modal, PageHeader, Select, Spinner, StatusBadge, Tabs, Textarea, cx, useToast } from '../../components/ui'
import { api, openProtectedFile } from '../../lib/api'
import { useCafe } from '../../lib/cafe'
import { d, inr, label, today } from '../../lib/format'
import { useApi } from '../../lib/hooks'

const METHODS = [{ value: 'upi', label: 'UPI' }, { value: 'bank_transfer', label: 'Bank transfer' }, { value: 'cash', label: 'Cash (paid to our representative)' }]

function featureValue(f, v) {
  if (f.type === 'bool') return v ? <Check className="h-4 w-4 text-green-600 mx-auto" aria-label="Included" /> : <X className="h-4 w-4 text-slate-300 mx-auto" aria-label="Not included" />
  if (v === null || v === undefined || v === -1) return 'Unlimited'
  return v
}

function PayDialog({ plan, info, onClose, onDone }) {
  const toast = useToast()
  const [form, setForm] = useState({ billing_cycle: 'monthly', months: 1, method: 'upi', utr: '', payment_date: today(), note: '', proof: null })
  const [errors, setErrors] = useState(null)
  const [busy, setBusy] = useState(false)
  if (!plan) return null
  const expected = form.billing_cycle === 'yearly' && plan.price_yearly ? Number(plan.price_yearly) : Number(plan.price_monthly) * Number(form.months || 1)
  const [amount, setAmount] = [form.amount ?? expected, (v) => setForm({ ...form, amount: v })]
  const submit = async () => {
    setBusy(true); setErrors(null)
    try {
      const fd = new FormData()
      fd.append('plan', plan.id); fd.append('billing_cycle', form.billing_cycle); fd.append('months', form.billing_cycle === 'yearly' ? 12 : form.months)
      fd.append('amount', amount); fd.append('method', form.method); fd.append('utr', form.utr); fd.append('payment_date', form.payment_date); fd.append('note', form.note)
      if (form.proof) fd.append('proof', form.proof)
      await api('/cafe/subscription/payments/', { method: 'POST', body: fd })
      toast.success('Payment submitted. We will verify it and activate your plan.'); onDone(); onClose()
    } catch (e) { setErrors(e.errors); toast.error(e) } finally { setBusy(false) }
  }
  return (
    <Modal open onClose={onClose} title={`Pay for ${plan.name}`} size="lg"
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={busy} onClick={submit}>Submit for verification</Button></>}>
      <div className="grid md:grid-cols-2 gap-5">
        <div className="space-y-3 text-sm">
          <h3 className="font-semibold">1. Pay using any of these</h3>
          {info.upi_id && <div className="rounded-lg bg-brand-50 p-3"><p className="text-xs text-slate-500">UPI ID</p><p className="font-mono font-semibold text-base">{info.upi_id}</p></div>}
          {info.bank_details && <div className="rounded-lg bg-slate-50 p-3"><p className="text-xs text-slate-500">Bank transfer</p><p className="whitespace-pre-wrap">{info.bank_details}</p></div>}
          {!info.upi_id && !info.bank_details && <Alert tone="warning">Payment details have not been set up yet. Contact {info.support_email || 'support'}.</Alert>}
          <p className="text-slate-500">Amount to pay: <b className="text-slate-900">{inr(expected)}</b>{plan.is_custom_pricing && ' (as agreed with our team)'}</p>
          <p className="text-slate-500">Your plan is activated after our team checks the payment, usually within one working day. You'll get a notification and an invoice.</p>
        </div>
        <div className="space-y-3">
          <h3 className="font-semibold text-sm">2. Tell us about the payment</h3>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Billing"><Select value={form.billing_cycle} onChange={(e) => setForm({ ...form, billing_cycle: e.target.value, amount: undefined })}
              options={[{ value: 'monthly', label: 'Monthly' }, ...(plan.price_yearly ? [{ value: 'yearly', label: 'Yearly' }] : [])]} /></Field>
            {form.billing_cycle === 'monthly' ? <Field label="Months"><Input type="number" min="1" max="36" value={form.months} onChange={(e) => setForm({ ...form, months: e.target.value, amount: undefined })} /></Field> : <div />}
          </div>
          <Field label="Amount paid (₹)" error={errors?.amount}><Input type="number" step="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
          <Field label="Paid by"><Select value={form.method} onChange={(e) => setForm({ ...form, method: e.target.value })} options={METHODS} /></Field>
          {form.method !== 'cash' && <Field label="Transaction / UTR number" required error={errors?.utr}><Input value={form.utr} onChange={(e) => setForm({ ...form, utr: e.target.value })} placeholder="12-digit UPI reference" /></Field>}
          <Field label="Payment date" error={errors?.payment_date}><Input type="date" max={today()} value={form.payment_date} onChange={(e) => setForm({ ...form, payment_date: e.target.value })} /></Field>
          <Field label={form.method === 'cash' ? 'Receipt (optional)' : 'Screenshot or receipt'} required={form.method !== 'cash'} error={errors?.proof} hint="Image or PDF, up to 5 MB">
            <label className="flex items-center gap-2 h-10 rounded-lg border border-dashed border-slate-300 px-3 cursor-pointer text-sm text-slate-600 hover:bg-slate-50">
              <Upload className="h-4 w-4" />{form.proof ? form.proof.name : 'Choose file'}
              <input type="file" accept="image/*,application/pdf" className="sr-only" onChange={(e) => setForm({ ...form, proof: e.target.files[0] })} />
            </label></Field>
          <Field label="Note (optional)"><Textarea rows={2} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} /></Field>
        </div>
      </div>
    </Modal>
  )
}

export default function Subscription() {
  const { reload: reloadCtx } = useCafe()
  const { data, error, reload } = useApi('/cafe/subscription/')
  const [tab, setTab] = useState('plans')
  const [paying, setPaying] = useState(null)
  const toast = useToast()
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (!data) return <Spinner />
  const { state, usage, entitlements, features, plans } = data
  const pending = data.payments.filter((p) => p.status === 'pending')
  return (
    <div>
      <PageHeader title="Subscription" subtitle="Your plan, usage, payments and invoices." />
      <div className="grid md:grid-cols-3 gap-4 mb-4">
        <Card className="md:col-span-1">
          <p className="text-sm text-slate-500">Current plan</p>
          <p className="text-2xl font-bold">{state.plan?.name || 'No plan'}</p>
          <div className="mt-1"><StatusBadge status={state.status} /></div>
          <p className="text-sm text-slate-600 mt-3">{state.status === 'trial' ? 'Free trial ends' : 'Valid until'} <b>{d(state.end_date)}</b>
            {state.days_left !== null && state.days_left >= 0 && <> · {state.days_left} days left</>}</p>
          {state.status === 'grace' && <Alert tone="warning">Your plan has ended. Renew before {d(state.grace_until)} to avoid restrictions.</Alert>}
          {state.status === 'expired' && <Alert tone="error">Your plan has expired. Your data is safe, but creating new records and premium features are paused until you renew.</Alert>}
          {state.plan && <Button className="w-full mt-4" onClick={() => setPaying(state.plan)}>Renew {state.plan.name}</Button>}
          {pending.length > 0 && <p className="text-xs text-amber-700 mt-2">{pending.length} payment(s) waiting for verification.</p>}
        </Card>
        <Card title="Usage" className="md:col-span-2">
          <div className="grid sm:grid-cols-2 gap-x-6 gap-y-3">
            {Object.entries(usage).map(([k, used]) => {
              const limit = entitlements[k]
              const unlimited = limit === null || limit === undefined || limit === -1
              const pct = unlimited ? 10 : Math.min(100, (used / Math.max(1, limit)) * 100)
              const f = features.find((x) => x.key === k)
              return (
                <div key={k}>
                  <div className="flex justify-between text-sm"><span>{f?.label || label(k)}</span><span className="text-slate-500">{used} / {unlimited ? '∞' : limit}</span></div>
                  <div className="h-2 rounded-full bg-slate-100 mt-1"><div className={cx('h-2 rounded-full', pct >= 100 ? 'bg-red-500' : pct >= 80 ? 'bg-amber-500' : 'bg-brand-600')} style={{ width: `${pct}%` }} /></div>
                </div>)
            })}
          </div>
        </Card>
      </div>
      <Tabs value={tab} onChange={setTab} className="mb-4" tabs={[{ value: 'plans', label: 'Plans' }, { value: 'payments', label: 'Payments', count: data.payments.length }, { value: 'invoices', label: 'Invoices', count: data.invoices.length }, { value: 'history', label: 'History' }]} />
      {tab === 'plans' && (
        <Card padded={false}><div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="border-b"><th className="text-left p-3 font-medium text-slate-500">Feature</th>
              {plans.map((p) => (
                <th key={p.id} className={cx('p-3 text-center min-w-36', state.plan?.id === p.id && 'bg-brand-50')}>
                  <p className="font-semibold text-base">{p.name}</p>
                  <p className="text-slate-600 font-normal">{p.is_custom_pricing ? 'Custom pricing' : `${inr(p.price_monthly, { whole: true })}/month`}</p>
                  {state.plan?.id === p.id ? <Badge tone="brand" className="mt-1">Current</Badge> :
                    <Button size="sm" variant="soft" className="mt-2" onClick={() => (p.is_custom_pricing ? toast.info(`Contact ${data.payment_instructions.support_email || 'support'} for Enterprise pricing`) : setPaying(p))}>{p.is_custom_pricing ? 'Contact us' : 'Choose'}</Button>}
                </th>))}
            </tr></thead>
            <tbody>
              {features.map((f) => (
                <tr key={f.key} className="border-b border-slate-100">
                  <td className="p-3"><span title={f.description}>{f.label}</span></td>
                  {plans.map((p) => <td key={p.id} className={cx('p-3 text-center', state.plan?.id === p.id && 'bg-brand-50/50')}>{featureValue(f, p.features[f.key])}</td>)}
                </tr>))}
            </tbody>
          </table>
        </div></Card>
      )}
      {tab === 'payments' && <Card padded={false}><div className="p-2 sm:p-4"><DataTable rows={data.payments} empty="No payments yet." columns={[
        { key: 'created_at', label: 'Submitted', render: (r) => d(r.created_at) }, { key: 'plan_name', label: 'Plan' },
        { key: 'amount', label: 'Amount', align: 'right', render: (r) => inr(r.amount) }, { key: 'method', label: 'Method', render: (r) => label(r.method) },
        { key: 'utr', label: 'UTR' }, { key: 'status', label: 'Status', render: (r) => <span><StatusBadge status={r.status} />{r.rejection_reason && <span className="block text-xs text-red-700 mt-1">{r.rejection_reason}</span>}</span> },
        { key: 'proofs', label: 'Proof', sort: false, render: (r) => r.proofs.map((p) => <button key={p.id} className="text-brand-700 inline-flex items-center gap-1 text-sm" onClick={() => openProtectedFile(`/cafe/subscription/proofs/${p.id}/`).catch(toast.error)}><Paperclip className="h-3.5 w-3.5" />View</button>) },
        { key: 'invoice_number', label: 'Invoice', render: (r) => (r.invoice_id ? <Link className="text-brand-700 underline" to={`/app/subscription/invoices/${r.invoice_id}`}>{r.invoice_number}</Link> : '-') }]} /></div></Card>}
      {tab === 'invoices' && <Card padded={false}><div className="p-2 sm:p-4"><DataTable rows={data.invoices} empty="No invoices yet." columns={[
        { key: 'number', label: 'Invoice', render: (r) => <Link className="text-brand-700 font-medium inline-flex items-center gap-1" to={`/app/subscription/invoices/${r.id}`}><FileText className="h-4 w-4" />{r.number}</Link> },
        { key: 'created_at', label: 'Date', render: (r) => d(r.created_at) }, { key: 'plan_name', label: 'Plan' },
        { key: 'period', label: 'Period', render: (r) => `${d(r.period_start)} – ${d(r.period_end)}` },
        { key: 'total', label: 'Total', align: 'right', render: (r) => inr(r.total) }, { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> }]} /></div></Card>}
      {tab === 'history' && <Card padded={false}><div className="p-2 sm:p-4"><DataTable rows={data.history} empty="No history yet." columns={[
        { key: 'created_at', label: 'Date', render: (r) => d(r.created_at) }, { key: 'event', label: 'Event', render: (r) => label(r.event) },
        { key: 'plan_name', label: 'Plan' }, { key: 'period', label: 'Period', render: (r) => `${d(r.start_date)} – ${d(r.end_date)}` },
        { key: 'amount', label: 'Amount', align: 'right', render: (r) => (r.amount ? inr(r.amount) : '-') }, { key: 'note', label: 'Note' }]} /></div></Card>}
      {paying && <PayDialog plan={paying} info={data.payment_instructions} onClose={() => setPaying(null)} onDone={() => { reload(true); reloadCtx(); setTab('payments') }} />}
    </div>
  )
}

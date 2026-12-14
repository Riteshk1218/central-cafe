import { Play } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Button, Card, ErrorBox, Field, Input, PageHeader, Spinner, Textarea, Toggle, useToast } from '../../components/ui'
import { patch, post } from '../../lib/api'
import { useApi } from '../../lib/hooks'

export default function AdminSettings() {
  const { data, error } = useApi('/admin/settings/')
  const [f, setF] = useState(null)
  const [busy, setBusy] = useState(false)
  const toast = useToast()
  useEffect(() => { if (data) setF({ ...data, reminder_days_text: data.reminder_days.join(', ') }) }, [data])
  if (error) return <ErrorBox error={error} />
  if (!f) return <Spinner />
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const save = async () => {
    setBusy(true)
    try {
      const body = { ...f, reminder_days: f.reminder_days_text.split(',').map((x) => x.trim()).filter(Boolean).map(Number) }
      delete body.reminder_days_text
      const r = await patch('/admin/settings/', body)
      setF({ ...r, reminder_days_text: r.reminder_days.join(', ') }); toast.success('Settings saved')
    } catch (e) { toast.error(e) } finally { setBusy(false) }
  }
  const run = async () => { try { const r = await post('/admin/run-reminders/'); toast.success(`Reminders sent: ${r.reminders_sent}, expired: ${r.expired}`) } catch (e) { toast.error(e) } }
  return (
    <div className="space-y-5 max-w-3xl">
      <PageHeader title="Platform settings" actions={<Button loading={busy} onClick={save}>Save settings</Button>} />
      <Card title="Renewal reminders" subtitle="Sent to cafe owners and super admins, once per reminder day (no duplicates).">
        <div className="grid sm:grid-cols-2 gap-4">
          <Field label="Reminder days" hint="Positive = before expiry, 0 = expiry day, negative = after expiry. e.g. 7, 3, 1, 0, -1, -3"><Input value={f.reminder_days_text} onChange={set('reminder_days_text')} /></Field>
          <Field label="Grace period (days)" hint="Paid features keep working this many days after expiry."><Input type="number" value={f.grace_days} onChange={set('grace_days')} /></Field>
        </div>
        <div className="mt-4 flex items-center gap-3"><Button variant="secondary" icon={Play} onClick={run}>Run reminders now</Button>
          <span className="text-xs text-slate-500">In production schedule <code>python manage.py send_subscription_reminders</code> daily (Windows Task Scheduler / cron).</span></div>
      </Card>
      <Card title="Trials">
        <div className="grid sm:grid-cols-2 gap-4">
          <Field label="Trial plan code"><Input value={f.trial_plan_code} onChange={set('trial_plan_code')} /></Field>
          <Field label="Trial days"><Input type="number" value={f.trial_days} onChange={set('trial_days')} /></Field>
        </div>
      </Card>
      <Card title="Payments & invoices">
        <div className="grid sm:grid-cols-2 gap-4">
          <Field label="Platform name"><Input value={f.platform_name} onChange={set('platform_name')} /></Field>
          <Field label="Support email"><Input value={f.support_email} onChange={set('support_email')} /></Field>
          <Field label="UPI ID shown to cafes"><Input value={f.upi_id} onChange={set('upi_id')} /></Field>
          <Field label="Invoice prefix"><Input value={f.invoice_prefix} onChange={set('invoice_prefix')} /></Field>
          <Field label="GST on subscriptions (%)"><Input type="number" value={f.subscription_tax_rate} onChange={set('subscription_tax_rate')} /></Field>
          <div className="pt-6"><Toggle checked={f.prices_include_tax} onChange={(v) => setF({ ...f, prices_include_tax: v })} label="Plan prices include GST" /></div>
          <Field label="Bank transfer details" className="sm:col-span-2"><Textarea rows={4} value={f.bank_details} onChange={set('bank_details')} /></Field>
        </div>
      </Card>
    </div>
  )
}

import { useEffect, useState } from 'react'
import { FormFields } from '../../components/CrudPage'
import { Badge, Button, Card, ErrorBox, Field, Input, PageHeader, Spinner, Tabs, Toggle, useToast } from '../../components/ui'
import { api, post } from '../../lib/api'
import { useCafe } from '../../lib/cafe'
import { dt, label } from '../../lib/format'
import { useApi } from '../../lib/hooks'

const PROFILE = [
  { name: 'name', label: 'Cafe name', required: true }, { name: 'phone', label: 'Phone', type: 'tel' },
  { name: 'email', label: 'Email', type: 'email' }, { name: 'gstin', label: 'GSTIN', hint: 'Printed on bills' },
  { name: 'fssai', label: 'FSSAI licence no.' }, { name: 'address', label: 'Address', full: true },
  { name: 'city', label: 'City' }, { name: 'state', label: 'State' }, { name: 'pincode', label: 'PIN code' },
]
const BILLING = [
  { name: 'tax_rate', label: 'GST rate (%)', type: 'number', step: '0.01', min: '0', hint: 'Split equally into CGST and SGST on bills' },
  { name: 'prices_include_tax', label: 'Menu prices already include GST', type: 'toggle' },
  { name: 'service_charge_percent', label: 'Service charge (%)', type: 'number', step: '0.01', min: '0', hint: 'Dine-in only. 0 to turn off.' },
  { name: 'round_off', label: 'Round bill to nearest rupee', type: 'toggle' },
  { name: 'max_manual_discount_percent', label: 'Max manual discount staff can give (%)', type: 'number', step: '0.01', min: '0' },
  { name: 'max_total_discount_percent', label: 'Max total discount on a bill (%)', type: 'number', step: '0.01', min: '0', hint: 'Cap for offers + coupons + manual discount combined' },
  { name: 'allow_offer_stacking', label: 'Allow combining multiple offers on one bill', type: 'toggle' },
  { name: 'bill_footer', label: 'Bill footer message', full: true },
  { name: 'auto_deduct_stock', label: 'Deduct ingredient stock automatically when orders complete', type: 'toggle' },
  { name: 'table_after_payment', label: 'After a table pays, mark it as', type: 'select', options: [{ value: 'cleaning', label: 'Cleaning' }, { value: 'available', label: 'Available' }] },
]

function FormCard({ title, endpoint, fields, onSaved }) {
  const toast = useToast()
  const { data, error, reload } = useApi(endpoint)
  const [form, setForm] = useState(null)
  const [errors, setErrors] = useState(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => { if (data) setForm(data) }, [data])
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (!form) return <Spinner />
  const save = async () => {
    setBusy(true); setErrors(null)
    try {
      const body = {}
      fields.forEach((f) => { body[f.name] = f.type === 'toggle' ? !!form[f.name] : form[f.name] })
      setForm(await api(endpoint, { method: 'PATCH', body })); toast.success('Saved'); onSaved?.()
    } catch (e) { setErrors(e.errors); toast.error(e) } finally { setBusy(false) }
  }
  return (
    <Card title={title} actions={<Button loading={busy} onClick={save}>Save</Button>}>
      <form onSubmit={(e) => { e.preventDefault(); save() }}><FormFields fields={fields} values={form} setValues={setForm} errors={errors} /><button hidden type="submit" /></form>
    </Card>
  )
}

const ALERT_FIELDS = ['order_alert_email_enabled', 'order_alert_emails', 'order_alert_whatsapp_enabled', 'order_alert_whatsapp_numbers', 'order_alert_include_website']
const WA_STATUS = {
  console: { tone: 'yellow', text: 'Test mode: WhatsApp messages are printed in the server terminal, not really sent. Ask your platform admin to connect the WhatsApp Business API.' },
  meta: { tone: 'green', text: 'WhatsApp Business API is connected.' },
  meta_missing_credentials: { tone: 'red', text: 'WhatsApp is selected on the server but its access token or phone number ID is missing.' },
}

function OrderAlerts() {
  const toast = useToast()
  const { data, error, reload } = useApi('/cafe/settings/')
  const log = useApi('/cafe/order-alerts/')
  const [form, setForm] = useState(null)
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)
  const [testing, setTesting] = useState(false)
  useEffect(() => { if (data) setForm(data) }, [data])
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (!form) return <Spinner />
  const set = (k, v) => setForm({ ...form, [k]: v })
  const save = async () => {
    setBusy(true); setErrors({})
    try {
      const body = {}
      ALERT_FIELDS.forEach((k) => { body[k] = form[k] })
      setForm(await api('/cafe/settings/', { method: 'PATCH', body })); toast.success('Order alerts saved')
    } catch (e) { setErrors(e.errors || {}); toast.error(e) } finally { setBusy(false) }
  }
  const test = async () => {
    setTesting(true)
    try {
      const r = await post('/cafe/order-alerts/test/')
      const failed = r.results.filter((x) => x.status === 'failed')
      if (failed.length) toast.error(`${failed.length} test alert(s) failed: ${failed[0].error}`)
      else toast.success(`Test alert sent to ${r.results.length} recipient(s)`)
      log.reload()
    } catch (e) { toast.error(e) } finally { setTesting(false) }
  }
  const err = (k) => (Array.isArray(errors[k]) ? errors[k][0] : errors[k])
  const wa = WA_STATUS[form.whatsapp_provider] || WA_STATUS.console
  return (
    <div className="space-y-4">
      <Card title="New order alerts" subtitle="When a customer scans a table QR code and orders, who should hear about it?"
        actions={<div className="flex gap-2"><Button variant="secondary" loading={testing} onClick={test}>Send test alert</Button><Button loading={busy} onClick={save}>Save</Button></div>}>
        <div className="space-y-5">
          <div className="flex items-start gap-3 rounded-lg bg-slate-50 p-3">
            <Toggle checked disabled onChange={() => {}} label="Portal (always on)" hint="Every QR order appears in Orders and the Floor map, and the owner and cashiers get a bell notification. This cannot be turned off." />
          </div>
          <div className="space-y-2">
            <Toggle checked={!!form.order_alert_email_enabled} onChange={(v) => set('order_alert_email_enabled', v)} label="Email alert" hint="Send an email for every new QR order." />
            {form.order_alert_email_enabled && (
              <Field label="Send emails to" hint="Up to 5 addresses, separated by commas. Email must be set up on the server (SMTP)." error={err('order_alert_emails')}>
                <Input type="text" value={form.order_alert_emails || ''} placeholder="owner@mycafe.in, manager@mycafe.in" onChange={(e) => set('order_alert_emails', e.target.value)} />
              </Field>)}
            {!form.order_alert_email_enabled && err('order_alert_emails') && <p className="text-xs text-red-600">{err('order_alert_emails')}</p>}
          </div>
          <div className="space-y-2">
            <Toggle checked={!!form.order_alert_whatsapp_enabled} onChange={(v) => set('order_alert_whatsapp_enabled', v)} label="WhatsApp alert" hint="Send a WhatsApp message for every new QR order." />
            {form.order_alert_whatsapp_enabled && (<>
              <Field label="Send WhatsApp to" hint="Up to 5 numbers with country code, separated by commas. 10-digit Indian numbers get +91 automatically." error={err('order_alert_whatsapp_numbers')}>
                <Input type="text" value={form.order_alert_whatsapp_numbers || ''} placeholder="919876543210, 919812345678" onChange={(e) => set('order_alert_whatsapp_numbers', e.target.value)} />
              </Field>
              <p className="text-xs"><Badge tone={wa.tone}>{form.whatsapp_provider === 'meta' ? 'Connected' : form.whatsapp_provider === 'console' ? 'Test mode' : 'Not set up'}</Badge> <span className="text-slate-500">{wa.text}</span></p>
            </>)}
          </div>
          <Toggle checked={!!form.order_alert_include_website} onChange={(v) => set('order_alert_include_website', v)} label="Also alert for website orders" hint="Send email/WhatsApp for takeaway and delivery orders placed on your website too, not only QR table orders." />
        </div>
      </Card>
      <Card title="Recent email and WhatsApp alerts" subtitle="The last 30 alerts and whether they were delivered." actions={<Button variant="secondary" size="sm" onClick={() => log.reload()}>Refresh</Button>}>
        {log.error ? <ErrorBox error={log.error} /> : !log.data ? <Spinner /> : log.data.length === 0 ? <p className="text-sm text-slate-500">No alerts sent yet.</p> : (
          <table className="w-full text-sm"><thead><tr className="text-left text-slate-500"><th className="py-2">When</th><th className="py-2">Channel</th><th className="py-2">To</th><th className="py-2">Alert</th><th className="py-2">Status</th></tr></thead>
            <tbody>{log.data.map((r) => (
              <tr key={r.id} className="border-t border-slate-100 align-top"><td className="py-2 whitespace-nowrap">{dt(r.created_at)}</td>
                <td className="py-2">{r.channel === 'whatsapp' ? 'WhatsApp' : 'Email'}</td><td className="py-2 break-all">{r.recipient}</td>
                <td className="py-2">{r.title}{r.is_test && <Badge className="ml-1">test</Badge>}</td>
                <td className="py-2">{r.status === 'sent' ? <Badge tone="green">Sent</Badge> : <span title={r.error}><Badge tone="red">Failed</Badge><span className="block text-xs text-red-700">{r.error}</span></span>}</td></tr>))}
            </tbody></table>)}
      </Card>
    </div>
  )
}

function Notifications() {
  const toast = useToast()
  const { data, error, setData } = useApi('/me/notifications/preferences/', null)
  if (error) return <ErrorBox error={error} />
  if (!data) return <Spinner />
  const save = async () => { try { setData(await post('/me/notifications/preferences/', { preferences: data }, { cafe: false })); toast.success('Saved') } catch (e) { toast.error(e) } }
  const set = (i, k, v) => setData(data.map((p, j) => (j === i ? { ...p, [k]: v } : p)))
  return (
    <Card title="My notifications" subtitle="Choose how you hear about each event. Email is sent only if an email server is configured." actions={<Button onClick={save}>Save</Button>}>
      <table className="w-full text-sm"><thead><tr className="text-left text-slate-500"><th className="py-2">Event</th><th className="py-2 text-center">In app</th><th className="py-2 text-center">Email</th></tr></thead>
        <tbody>{data.map((p, i) => (
          <tr key={p.kind} className="border-t border-slate-100"><td className="py-2">{label(p.kind)}</td>
            <td className="text-center"><input type="checkbox" className="h-4 w-4 accent-brand-700 disabled:opacity-50" aria-label={`${label(p.kind)} in app`} checked={p.in_app} disabled={p.locked} onChange={(e) => set(i, 'in_app', e.target.checked)} /></td>
            <td className="text-center">{p.locked ? <span className="text-xs text-slate-500">Set in Order alerts</span> : <input type="checkbox" className="h-4 w-4 accent-brand-700" aria-label={`${label(p.kind)} email`} checked={p.email} onChange={(e) => set(i, 'email', e.target.checked)} />}</td></tr>))}
        </tbody></table>
    </Card>
  )
}

export function ChangePassword() {
  const toast = useToast()
  const [form, setForm] = useState({ current_password: '', new_password: '', confirm: '' })
  const [busy, setBusy] = useState(false)
  const save = async (e) => {
    e.preventDefault()
    if (form.new_password !== form.confirm) return toast.error('New passwords do not match')
    setBusy(true)
    try { await post('/auth/change-password/', { current_password: form.current_password, new_password: form.new_password }, { cafe: false }); toast.success('Password changed'); setForm({ current_password: '', new_password: '', confirm: '' }) } catch (er) { toast.error(er) } finally { setBusy(false) }
  }
  return (
    <Card title="Change my password">
      <form onSubmit={save} className="space-y-3 max-w-sm">
        <Field label="Current password"><Input type="password" autoComplete="current-password" value={form.current_password} onChange={(e) => setForm({ ...form, current_password: e.target.value })} required /></Field>
        <Field label="New password" hint="At least 8 characters, not too common"><Input type="password" autoComplete="new-password" minLength={8} value={form.new_password} onChange={(e) => setForm({ ...form, new_password: e.target.value })} required /></Field>
        <Field label="Confirm new password"><Input type="password" autoComplete="new-password" value={form.confirm} onChange={(e) => setForm({ ...form, confirm: e.target.value })} required /></Field>
        <Button type="submit" loading={busy}>Change password</Button>
      </form>
    </Card>
  )
}

export default function Settings() {
  const { reload } = useCafe()
  const [tab, setTab] = useState('profile')
  return (
    <div>
      <PageHeader title="Settings" subtitle="Cafe details, billing rules and your account." />
      <Tabs value={tab} onChange={setTab} className="mb-4" tabs={[{ value: 'profile', label: 'Cafe profile' }, { value: 'billing', label: 'Billing & tax' }, { value: 'alerts', label: 'Order alerts' }, { value: 'notifications', label: 'My notifications' }, { value: 'account', label: 'My account' }]} />
      {tab === 'profile' && <FormCard title="Cafe profile" endpoint="/cafe/profile/" fields={PROFILE} onSaved={reload} />}
      {tab === 'billing' && <FormCard title="Billing, tax and discounts" endpoint="/cafe/settings/" fields={BILLING} onSaved={reload} />}
      {tab === 'alerts' && <OrderAlerts />}
      {tab === 'notifications' && <Notifications />}
      {tab === 'account' && <ChangePassword />}
    </div>
  )
}

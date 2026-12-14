import { Bike, Plus, RefreshCw, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Alert, Badge, Button, Card, DataTable, ErrorBox, Field, Input, Modal, PageHeader, Select, Spinner, StatusBadge, Tabs, Toggle, useToast } from '../../components/ui'
import { api, post } from '../../lib/api'
import { dt, label } from '../../lib/format'
import { useApi } from '../../lib/hooks'

const PLATFORMS = [{ value: 'swiggy', label: 'Swiggy' }, { value: 'zomato', label: 'Zomato' }, { value: 'other', label: 'Other delivery platform' }]

function ManualOrder({ open, onClose, onDone }) {
  const toast = useToast()
  const products = useApi('/cafe/products/', { all: 1 }, { enabled: open })
  const [form, setForm] = useState({ platform: 'swiggy', external_id: '', customer_name: '', customer_phone: '' })
  const [lines, setLines] = useState([{ product: '', variant: '', quantity: 1 }])
  const [busy, setBusy] = useState(false)
  const list = (products.data || []).filter((p) => p.is_available)
  const setLine = (i, patch) => setLines(lines.map((l, j) => (j === i ? { ...l, ...patch } : l)))
  const submit = async () => {
    setBusy(true)
    try {
      const items = lines.filter((l) => l.product).map((l) => ({ product: Number(l.product), variant: l.variant ? Number(l.variant) : null, quantity: Number(l.quantity) || 1 }))
      const r = await post('/cafe/external-orders/manual/', { ...form, items })
      toast.success(`Saved as order #${r.order_number}`)
      setForm({ platform: form.platform, external_id: '', customer_name: '', customer_phone: '' }); setLines([{ product: '', variant: '', quantity: 1 }])
      onDone(); onClose()
    } catch (e) { toast.error(e) } finally { setBusy(false) }
  }
  return (
    <Modal open={open} onClose={onClose} title="Enter a delivery-app order" size="lg"
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={busy} onClick={submit} disabled={!form.external_id || !lines.some((l) => l.product)}>Create order</Button></>}>
      <p className="text-sm text-slate-600 mb-4">Copy the order from the Swiggy/Zomato partner app. The platform's order ID stops the same order being entered twice. Prices use your delivery-channel prices.</p>
      <div className="grid sm:grid-cols-2 gap-4 mb-4">
        <Field label="Platform"><Select value={form.platform} onChange={(e) => setForm({ ...form, platform: e.target.value })} options={PLATFORMS} /></Field>
        <Field label="Platform order ID" required><Input value={form.external_id} onChange={(e) => setForm({ ...form, external_id: e.target.value })} placeholder="e.g. 123456789" /></Field>
        <Field label="Customer name"><Input value={form.customer_name} onChange={(e) => setForm({ ...form, customer_name: e.target.value })} /></Field>
        <Field label="Customer phone"><Input value={form.customer_phone} onChange={(e) => setForm({ ...form, customer_phone: e.target.value })} /></Field>
      </div>
      <h3 className="font-medium text-sm mb-2">Items</h3>
      {products.loading ? <Spinner /> : lines.map((l, i) => {
        const p = list.find((x) => String(x.id) === String(l.product))
        return (
          <div key={i} className="grid grid-cols-12 gap-2 mb-2 items-center">
            <Select className="col-span-6" aria-label="Item" value={l.product} onChange={(e) => setLine(i, { product: e.target.value, variant: '' })} placeholder="Choose item..." options={list.map((x) => ({ value: x.id, label: x.name }))} />
            {p?.variants?.length ? <Select className="col-span-3" aria-label="Size" value={l.variant} onChange={(e) => setLine(i, { variant: e.target.value })} placeholder="Size" options={p.variants.map((v) => ({ value: v.id, label: v.name }))} /> : <span className="col-span-3" />}
            <Input className="col-span-2" type="number" min="1" max="99" aria-label="Quantity" value={l.quantity} onChange={(e) => setLine(i, { quantity: e.target.value })} />
            <Button size="icon" variant="ghost" icon={Trash2} aria-label="Remove item" className="col-span-1 text-red-600" onClick={() => setLines(lines.filter((_, j) => j !== i))} disabled={lines.length === 1} />
          </div>)
      })}
      <Button size="sm" variant="ghost" icon={Plus} onClick={() => setLines([...lines, { product: '', variant: '', quantity: 1 }])}>Add item</Button>
    </Modal>
  )
}

function Connections() {
  const toast = useToast()
  const { data, error, reload } = useApi('/cafe/integrations/')
  const [editing, setEditing] = useState(null)
  const save = async () => {
    try {
      const body = { store_id: editing.store_id, auto_accept: editing.auto_accept }
      if (editing.api_key) body.credentials = { api_key: editing.api_key }
      await api(`/cafe/integrations/${editing.id}/`, { method: 'PATCH', body }); setEditing(null); reload(true); toast.success('Saved')
    } catch (e) { toast.error(e) }
  }
  const sync = async (i) => {
    try { const r = await post(`/cafe/integrations/${i.id}/sync/`); toast.success(`Imported ${r.imported} orders`) } catch (e) { toast.error(e) } finally { reload(true) }
  }
  if (error) return <ErrorBox error={error} />
  if (!data) return <Spinner />
  return (
    <div className="grid md:grid-cols-3 gap-4">
      {data.map((i) => (
        <Card key={i.id}>
          <div className="flex items-center justify-between mb-2">
            <h3 className="font-semibold flex items-center gap-2"><Bike className="h-5 w-5 text-brand-700" />{label(i.platform)}</h3>
            <Badge tone={i.officially_supported ? 'green' : 'yellow'}>{i.status_label}</Badge>
          </div>
          <p className="text-sm text-slate-600">Store ID: {i.store_id || 'not set'}<br />Credentials: {i.has_credentials ? 'saved' : 'not saved'}<br />Last sync: {dt(i.last_sync_at)}</p>
          <div className="flex gap-2 mt-3">
            <Button size="sm" variant="secondary" onClick={() => setEditing({ ...i, api_key: '' })}>Configure</Button>
            <Button size="sm" variant="ghost" icon={RefreshCw} onClick={() => sync(i)}>Sync</Button>
          </div>
        </Card>
      ))}
      <Modal open={!!editing} onClose={() => setEditing(null)} title={`Configure ${label(editing?.platform)}`} size="sm"
        footer={<><Button variant="secondary" onClick={() => setEditing(null)}>Cancel</Button><Button onClick={save}>Save</Button></>}>
        {editing && <div className="space-y-3">
          <Field label="Store / outlet ID"><Input value={editing.store_id || ''} onChange={(e) => setEditing({ ...editing, store_id: e.target.value })} /></Field>
          <Field label="API key" hint="Stored on the server, never shown again."><Input type="password" value={editing.api_key} onChange={(e) => setEditing({ ...editing, api_key: e.target.value })} /></Field>
          <Toggle checked={editing.auto_accept} onChange={(v) => setEditing({ ...editing, auto_accept: v })} label="Auto-accept orders" />
        </div>}
      </Modal>
    </div>
  )
}

export default function Integrations() {
  const [tab, setTab] = useState('connections')
  const [manual, setManual] = useState(false)
  const toast = useToast()
  const orders = useApi(tab === 'orders' ? '/cafe/external-orders/' : null, null, { enabled: tab === 'orders' })
  const logs = useApi(tab === 'logs' ? '/cafe/integration-logs/' : null, null, { enabled: tab === 'logs' })
  const retry = async (l) => { try { const r = await post(`/cafe/integration-logs/${l.id}/retry/`); toast.info(r.detail); logs.reload(true) } catch (e) { toast.error(e) } }
  return (
    <div>
      <PageHeader title="Delivery integrations" subtitle="Bring Swiggy, Zomato and other delivery orders into the same kitchen and reports."
        actions={<Button icon={Plus} onClick={() => setManual(true)}>Enter order manually</Button>} />
      <Alert tone="warning">Automatic Swiggy and Zomato syncing needs official partner API approval from those companies, which is not available yet. Until then each platform shows <b>Integration Pending Approval</b>. You can enter their orders manually and they work like any other order.</Alert>
      <Tabs value={tab} onChange={setTab} className="my-4" tabs={[{ value: 'connections', label: 'Platforms' }, { value: 'orders', label: 'Imported orders' }, { value: 'logs', label: 'Sync logs' }]} />
      {tab === 'connections' && <Connections />}
      {tab === 'orders' && <Card padded={false}><div className="p-2 sm:p-4">{orders.error ? <ErrorBox error={orders.error} /> : !orders.data ? <Spinner /> :
        <DataTable rows={orders.data.results} empty="No delivery-app orders yet." columns={[
          { key: 'created_at', label: 'When', render: (r) => dt(r.created_at) }, { key: 'platform', label: 'Platform', render: (r) => label(r.platform) },
          { key: 'external_id', label: 'Platform order ID' }, { key: 'order_number', label: 'Our order #' },
          { key: 'entered_manually', label: 'Entry', render: (r) => (r.entered_manually ? 'Manual' : 'Automatic') },
          { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> }]} />}</div></Card>}
      {tab === 'logs' && <Card padded={false}><div className="p-2 sm:p-4">{logs.error ? <ErrorBox error={logs.error} /> : !logs.data ? <Spinner /> :
        <DataTable rows={logs.data.results} empty="No log entries." columns={[
          { key: 'created_at', label: 'When', render: (r) => dt(r.created_at) }, { key: 'platform', label: 'Platform', render: (r) => label(r.platform) },
          { key: 'operation', label: 'Operation', render: (r) => label(r.operation) },
          { key: 'level', label: 'Level', render: (r) => <Badge tone={r.level === 'error' ? 'red' : 'blue'}>{r.level}</Badge> },
          { key: 'message', label: 'Message' }, { key: 'retry_count', label: 'Retries', align: 'right' },
          { key: '_r', label: '', sort: false, render: (r) => r.level === 'error' && !r.resolved && <Button size="sm" variant="ghost" icon={RefreshCw} onClick={() => retry(r)}>Retry</Button> }]} />}</div></Card>}
      <ManualOrder open={manual} onClose={() => setManual(false)} onDone={() => { orders.reload(true); logs.reload(true) }} />
    </div>
  )
}

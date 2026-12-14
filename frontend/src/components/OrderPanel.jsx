// Order detail + billing actions, shared by Orders page, Floor map and POS.
// All totals come from the server; the UI only sends ids, amounts paid and codes.
import { Ban, CreditCard, Plus, Printer, ReceiptText, RotateCcw, Ticket, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, idemKey, post } from '../lib/api'
import { useCafe } from '../lib/cafe'
import { dt, inr, label } from '../lib/format'
import { Alert, Badge, Button, Drawer, ErrorBox, Field, FoodTypeDot, Input, Modal, Select, Spinner, StatusBadge, useConfirm, useToast } from './ui'

const NEXT = { new: ['accepted', 'preparing', 'ready'], accepted: ['preparing', 'ready'], preparing: ['ready'], ready: ['served'], served: [] }

export function PaymentDialog({ order, open, onClose, onPaid }) {
  const toast = useToast()
  const due = Math.max(0, Number(order?.grand_total || 0) - Number(order?.paid_amount || 0))
  const [method, setMethod] = useState('cash')
  const [amount, setAmount] = useState('')
  const [tendered, setTendered] = useState('')
  const [reference, setReference] = useState('')
  const [split, setSplit] = useState(1)
  const [busy, setBusy] = useState(false)
  const [key, setKey] = useState(idemKey())
  useEffect(() => { if (open) { setAmount(due.toFixed(2)); setTendered(''); setReference(''); setSplit(1); setKey(idemKey()) } }, [open, due])
  if (!order) return null
  const change = method === 'cash' && tendered ? Number(tendered) - Number(amount || 0) : 0
  const pay = async () => {
    setBusy(true)
    try {
      const o = await api(`/cafe/orders/${order.id}/pay/`, { method: 'POST', body: { method, amount, reference }, headers: { 'X-Idempotency-Key': key } })
      toast.success(o.payment_status === 'paid' ? 'Payment complete' : `Part payment recorded. Balance ${inr(Number(o.grand_total) - Number(o.paid_amount))}`)
      onPaid?.(o)
      if (o.payment_status !== 'paid') { setKey(idemKey()); setAmount((Number(o.grand_total) - Number(o.paid_amount)).toFixed(2)) } else onClose()
    } catch (e) { toast.error(e) } finally { setBusy(false) }
  }
  return (
    <Modal open={open} onClose={onClose} title={`Take payment · Order #${order.number}`} size="sm"
      footer={<><Button variant="secondary" onClick={onClose}>Close</Button><Button icon={CreditCard} loading={busy} onClick={pay} disabled={!Number(amount)}>Record {inr(amount || 0)}</Button></>}>
      <div className="space-y-4">
        <div className="rounded-lg bg-slate-50 p-3 flex justify-between"><span className="text-slate-600">Balance due</span><span className="text-xl font-bold">{inr(due)}</span></div>
        <div className="grid grid-cols-3 gap-2" role="radiogroup" aria-label="Payment method">
          {['cash', 'upi', 'card'].map((m) => (
            <button key={m} role="radio" aria-checked={method === m} onClick={() => setMethod(m)}
              className={`h-11 rounded-lg border text-sm font-medium ${method === m ? 'border-brand-600 bg-brand-50 text-brand-800' : 'border-slate-300'}`}>{label(m)}</button>
          ))}
        </div>
        <Field label="Amount to record" hint="Enter less than the balance for partial or split payments.">
          <Input type="number" step="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} />
        </Field>
        <div className="flex items-center gap-2 text-sm">
          <span className="text-slate-600">Split equally:</span>
          {[1, 2, 3, 4].map((n) => <button key={n} onClick={() => { setSplit(n); setAmount((due / n).toFixed(2)) }} className={`h-8 w-8 rounded border ${split === n ? 'bg-brand-700 text-white' : 'border-slate-300'}`}>{n}</button>)}
        </div>
        {method === 'cash' && <Field label="Cash received (optional)" hint={change > 0 ? `Give change: ${inr(change)}` : undefined}><Input type="number" value={tendered} onChange={(e) => setTendered(e.target.value)} /></Field>}
        {method !== 'cash' && <Field label="Reference / UTR (optional)"><Input value={reference} onChange={(e) => setReference(e.target.value)} /></Field>}
      </div>
    </Modal>
  )
}

export default function OrderPanel({ orderId, open, onClose, onChanged }) {
  const { can, ctx } = useCafe()
  const toast = useToast()
  const confirm = useConfirm()
  const nav = useNavigate()
  const [o, setO] = useState(null)
  const [err, setErr] = useState(null)
  const [pay, setPay] = useState(false)
  const [coupon, setCoupon] = useState('')
  const [disc, setDisc] = useState('')
  const [refund, setRefund] = useState(null)
  const load = () => api(`/cafe/orders/${orderId}/`).then((d) => { setO(d); setErr(null) }).catch(setErr)
  useEffect(() => { if (open && orderId) { setO(null); load() } }, [open, orderId]) // eslint-disable-line react-hooks/exhaustive-deps
  const update = (d) => { setO(d); onChanged?.(d) }
  const act = async (path, body, msg) => {
    try { const d = await post(`/cafe/orders/${o.id}/${path}/`, body); update(d); if (msg) toast.success(msg); if (d.coupon_message) toast.error(d.coupon_message); return d } catch (e) { toast.error(e) }
  }
  const setStatus = async (s) => {
    if (s === 'cancelled') {
      const note = await confirm({ title: `Cancel order #${o.number}?`, message: 'The table will be freed and any coupon usage released.', input: 'Reason for cancelling', required: true, confirmText: 'Cancel order' })
      if (note) act('status', { status: s, note }, 'Order cancelled')
    } else act('status', { status: s }, `Marked ${label(s)}`)
  }
  const removeItem = async (item) => {
    if (await confirm({ title: `Remove ${item.product_name}?`, message: 'The bill will be recalculated.', confirmText: 'Remove' })) act('cancel-item', { item: item.id }, 'Item removed')
  }
  const balance = o ? Number(o.grand_total) - Number(o.paid_amount) : 0
  return (
    <Drawer open={open} onClose={onClose} width="max-w-lg" title={o ? `Order #${o.number}` : 'Order'}
      footer={o && o.is_open && (
        <div className="flex flex-wrap gap-2 justify-end">
          {can('orders.create') && <Button variant="secondary" icon={Plus} onClick={() => nav(`/app/pos?order=${o.id}`)}>Add items</Button>}
          {can('orders.create') && !o.bill_requested_at && <Button variant="secondary" icon={ReceiptText} onClick={() => act('request-bill', {}, 'Bill requested')}>Request bill</Button>}
          {can('billing.payment') && balance > 0 && <Button icon={CreditCard} onClick={() => setPay(true)}>Take payment {inr(balance, { whole: true })}</Button>}
          {can('billing.payment') && o.payment_status === 'paid' && <Button onClick={() => setStatus('completed')}>Complete order</Button>}
        </div>
      )}>
      {err ? <ErrorBox error={err} /> : !o ? <Spinner /> : (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={o.status} /><StatusBadge status={o.payment_status} />
            <Badge>{label(o.order_type)}</Badge><Badge tone="purple">{label(o.source)}</Badge>
            {o.table_number && <Badge tone="brand">Table {o.table_number}</Badge>}
          </div>
          <dl className="grid grid-cols-2 gap-2 text-sm">
            <div><dt className="text-xs text-slate-500">Created</dt><dd>{dt(o.created_at)}</dd></div>
            <div><dt className="text-xs text-slate-500">Waiter</dt><dd>{o.waiter_name || '-'}</dd></div>
            {o.customer_name && <div><dt className="text-xs text-slate-500">Customer</dt><dd>{o.customer_name} {o.customer_phone}</dd></div>}
            {o.delivery_address && <div className="col-span-2"><dt className="text-xs text-slate-500">Delivery address</dt><dd>{o.delivery_address}</dd></div>}
            {o.notes && <div className="col-span-2"><dt className="text-xs text-slate-500">Notes</dt><dd>{o.notes}</dd></div>}
          </dl>
          {o.is_open && can('orders.update_status') && (NEXT[o.status] || []).length > 0 && (
            <div className="flex flex-wrap gap-2">{NEXT[o.status].map((s) => <Button key={s} size="sm" variant="soft" onClick={() => setStatus(s)}>Mark {label(s)}</Button>)}</div>
          )}
          <div>
            <h4 className="text-sm font-semibold mb-2">Items</h4>
            <ul className="divide-y divide-slate-100 border border-slate-200 rounded-lg">
              {o.items.map((i) => (
                <li key={i.id} className={`p-3 text-sm flex gap-2 ${i.is_cancelled ? 'opacity-40 line-through' : ''}`}>
                  <FoodTypeDot type={i.food_type} />
                  <div className="flex-1 min-w-0">
                    <p className="font-medium">{i.quantity} × {i.product_name}{i.variant_name && <span className="text-slate-500"> ({i.variant_name})</span>}</p>
                    {i.addons.length > 0 && <p className="text-xs text-slate-500">+ {i.addons.map((a) => a.name).join(', ')}</p>}
                    {i.notes && <p className="text-xs text-amber-700">Note: {i.notes}</p>}
                  </div>
                  <span>{inr(i.line_subtotal)}</span>
                  {o.is_open && !i.is_cancelled && can('orders.create') && <button onClick={() => removeItem(i)} aria-label={`Remove ${i.product_name}`} className="text-slate-400 hover:text-red-600"><Trash2 className="h-4 w-4" /></button>}
                </li>
              ))}
            </ul>
          </div>
          <div className="text-sm space-y-1 rounded-lg bg-slate-50 p-3">
            <Line k="Subtotal" v={o.subtotal} />
            {o.discounts.map((d, i) => <Line key={i} k={d.label} v={-d.amount} green />)}
            <Line k={`GST (CGST ${inr(o.cgst)} + SGST ${inr(o.sgst)})`} v={o.tax_total} />
            {Number(o.service_charge) > 0 && <Line k="Service charge" v={o.service_charge} />}
            {Number(o.delivery_fee) > 0 && <Line k="Delivery fee" v={o.delivery_fee} />}
            {Number(o.round_off) !== 0 && <Line k="Round off" v={o.round_off} />}
            <div className="flex justify-between font-bold text-base border-t border-slate-200 pt-1.5 mt-1.5"><span>Total</span><span>{inr(o.grand_total)}</span></div>
            {Number(o.paid_amount) > 0 && <Line k="Paid" v={o.paid_amount} />}
            {Number(o.refunded_amount) > 0 && <Line k="Refunded" v={-o.refunded_amount} />}
            {balance > 0 && <div className="flex justify-between font-semibold text-red-700"><span>Balance due</span><span>{inr(balance)}</span></div>}
          </div>
          {o.is_open && o.payment_status !== 'paid' && (
            <div className="grid sm:grid-cols-2 gap-3">
              <Field label="Coupon code"><div className="flex gap-2"><Input value={coupon} onChange={(e) => setCoupon(e.target.value.toUpperCase())} placeholder={o.coupon_code || 'e.g. WELCOME10'} />
                <Button variant="secondary" icon={Ticket} onClick={() => act('bill', { coupon_code: coupon }, coupon ? 'Coupon checked' : 'Coupon removed')}>{coupon ? 'Apply' : 'Clear'}</Button></div></Field>
              {can('billing.discount') && <Field label={`Manual discount % (max ${ctx.settings.max_manual_discount_percent})`}><div className="flex gap-2">
                <Input type="number" min="0" value={disc} onChange={(e) => setDisc(e.target.value)} placeholder={o.manual_discount_percent} />
                <Button variant="secondary" onClick={() => act('bill', { manual_discount_percent: disc || 0 }, 'Discount updated')}>Set</Button></div></Field>}
            </div>
          )}
          {o.payments.length > 0 && <div><h4 className="text-sm font-semibold mb-1">Payments</h4>
            {o.payments.map((p) => <p key={p.id} className="text-sm flex justify-between"><span>{label(p.method)} {p.reference && `· ${p.reference}`} · {dt(p.created_at)}</span><span>{inr(p.amount)}</span></p>)}</div>}
          {o.refunds.length > 0 && <div><h4 className="text-sm font-semibold mb-1">Refunds</h4>
            {o.refunds.map((r) => <p key={r.id} className="text-sm flex justify-between"><span>{r.reason}</span><span>-{inr(r.amount)}</span></p>)}</div>}
          {o.cancel_reason && <Alert tone="error">Cancelled: {o.cancel_reason}</Alert>}
          <div className="flex flex-wrap gap-2 pt-2 border-t border-slate-100">
            <Link to={`/app/orders/${o.id}/receipt`}><Button size="sm" variant="secondary" icon={Printer}>Print bill</Button></Link>
            {can('billing.refund') && Number(o.paid_amount) > Number(o.refunded_amount) && <Button size="sm" variant="secondary" icon={RotateCcw} onClick={() => setRefund({ amount: '', reason: '', method: 'cash' })}>Refund</Button>}
            {o.is_open && can('orders.cancel') && <Button size="sm" variant="ghost" className="text-red-600" icon={Ban} onClick={() => setStatus('cancelled')}>Cancel order</Button>}
          </div>
          <details className="text-sm"><summary className="cursor-pointer text-slate-500">Status history</summary>
            <ul className="mt-2 space-y-1">{o.history.map((h, i) => <li key={i} className="text-xs text-slate-600">{dt(h.at)} · {h.from && `${label(h.from)} → `}{label(h.to)} {h.by && `by ${h.by}`} {h.note && `· ${h.note}`}</li>)}</ul></details>
        </div>
      )}
      <PaymentDialog order={o} open={pay} onClose={() => setPay(false)} onPaid={update} />
      <Modal open={!!refund} onClose={() => setRefund(null)} title="Record refund" size="sm" footer={<><Button variant="secondary" onClick={() => setRefund(null)}>Cancel</Button>
        <Button variant="danger" onClick={async () => { const d = await act('refund', refund, 'Refund recorded'); if (d) setRefund(null) }}>Record refund</Button></>}>
        {refund && <div className="space-y-3">
          <Field label="Amount"><Input type="number" value={refund.amount} onChange={(e) => setRefund({ ...refund, amount: e.target.value })} /></Field>
          <Field label="Method"><Select value={refund.method} onChange={(e) => setRefund({ ...refund, method: e.target.value })} options={[{ value: 'cash', label: 'Cash' }, { value: 'upi', label: 'UPI' }, { value: 'card', label: 'Card' }]} /></Field>
          <Field label="Reason" required><Input value={refund.reason} onChange={(e) => setRefund({ ...refund, reason: e.target.value })} /></Field>
        </div>}
      </Modal>
    </Drawer>
  )
}

function Line({ k, v, green }) {
  return <div className={`flex justify-between gap-3 ${green ? 'text-green-700' : ''}`}><span>{k}</span><span>{Number(v) < 0 ? '-' : ''}{inr(Math.abs(Number(v)))}</span></div>
}

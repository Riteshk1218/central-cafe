import { Printer } from 'lucide-react'
import { useParams } from 'react-router-dom'
import { Button, ErrorBox, PageHeader, Spinner } from '../../components/ui'
import { dt, inr, label } from '../../lib/format'
import { useApi } from '../../lib/hooks'

// 80mm thermal-friendly receipt. Opens the browser print dialog.
export default function Receipt() {
  const { id } = useParams()
  const { data: o, error } = useApi(`/cafe/orders/${id}/receipt/`)
  if (error) return <ErrorBox error={error} />
  if (!o) return <Spinner />
  const c = o.cafe
  return (
    <div>
      <div className="no-print"><PageHeader back="/app/orders" title={`Bill #${o.number}`} actions={<Button icon={Printer} onClick={() => window.print()}>Print receipt</Button>} /></div>
      <div className="print-area bg-white mx-auto w-[80mm] max-w-full p-4 font-mono text-[12px] leading-snug border border-slate-200 rounded shadow-sm">
        <div className="text-center">
          <p className="font-bold text-sm">{c.name}</p>
          <p>{[c.address, c.city].filter(Boolean).join(', ')}</p>
          {c.phone && <p>Ph: {c.phone}</p>}
          {c.gstin && <p>GSTIN: {c.gstin}</p>}
          {c.fssai && <p>FSSAI: {c.fssai}</p>}
        </div>
        <div className="border-t border-dashed border-slate-400 my-2" />
        <p>Bill #{o.number} · {label(o.order_type)}{o.table_number ? ` · Table ${o.table_number}` : ''}</p>
        <p>{dt(o.created_at)}{o.waiter_name ? ` · ${o.waiter_name}` : ''}</p>
        {o.customer_name && <p>Customer: {o.customer_name}</p>}
        <div className="border-t border-dashed border-slate-400 my-2" />
        {o.items.filter((i) => !i.is_cancelled).map((i) => (
          <div key={i.id}>
            <div className="flex justify-between gap-2"><span>{i.quantity} x {i.product_name}{i.variant_name ? ` (${i.variant_name})` : ''}</span><span>{Number(i.line_subtotal).toFixed(2)}</span></div>
            {i.addons.map((a) => <p key={a.name} className="pl-4 text-[11px]">+ {a.name}</p>)}
          </div>
        ))}
        <div className="border-t border-dashed border-slate-400 my-2" />
        <Row k="Subtotal" v={o.subtotal} />
        {o.discounts.map((d, i) => <Row key={i} k={d.label} v={-d.amount} />)}
        {Number(o.tax_total) > 0 && <><Row k={`CGST`} v={o.cgst} /><Row k={`SGST`} v={o.sgst} /></>}
        {o.prices_include_tax && <p className="text-[10px]">(Prices include GST)</p>}
        {Number(o.service_charge) > 0 && <Row k="Service charge" v={o.service_charge} />}
        {Number(o.delivery_fee) > 0 && <Row k="Delivery fee" v={o.delivery_fee} />}
        {Number(o.round_off) !== 0 && <Row k="Round off" v={o.round_off} />}
        <div className="flex justify-between font-bold text-sm border-t border-slate-800 mt-1 pt-1"><span>TOTAL</span><span>{inr(o.grand_total)}</span></div>
        {o.payments.map((p) => <Row key={p.id} k={`Paid (${label(p.method)})`} v={p.amount} />)}
        {Number(o.balance_due) > 0 && <Row k="Balance due" v={o.balance_due} bold />}
        <div className="border-t border-dashed border-slate-400 my-2" />
        <p className="text-center">{o.bill_footer}</p>
      </div>
    </div>
  )
}

function Row({ k, v, bold }) {
  return <div className={`flex justify-between gap-2 ${bold ? 'font-bold' : ''}`}><span>{k}</span><span>{Number(v).toFixed(2)}</span></div>
}

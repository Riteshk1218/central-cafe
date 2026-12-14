import { Printer } from 'lucide-react'
import { useParams } from 'react-router-dom'
import { Button, ErrorBox, PageHeader, Spinner } from '../../components/ui'
import { d, inr, label } from '../../lib/format'
import { useApi } from '../../lib/hooks'

// Subscription invoice (used by both cafe owners and super admins). Print -> Save as PDF.
export default function InvoicePrint({ admin }) {
  const { id } = useParams()
  const { data: inv, error } = useApi(admin ? `/admin/invoices/${id}/` : `/cafe/subscription/invoices/${id}/`)
  if (error) return <ErrorBox error={error} />
  if (!inv) return <Spinner />
  return (
    <div>
      <div className="no-print"><PageHeader back={admin ? '/admin/invoices' : '/app/subscription'} title={`Invoice ${inv.number}`} actions={<Button icon={Printer} onClick={() => window.print()}>Print / Save PDF</Button>} /></div>
      <div className="print-area bg-white max-w-3xl mx-auto rounded-xl border border-slate-200 shadow-sm p-8 text-sm">
        <div className="flex justify-between">
          <div><img src="/favicon.svg" alt="" className="h-10 w-10" /><p className="font-bold text-lg mt-2">{inv.seller?.name || 'Central Cafe'}</p><p className="text-slate-500">{inv.seller?.email}</p></div>
          <div className="text-right"><p className="text-2xl font-bold">TAX INVOICE</p><p className="mt-1"># {inv.number}</p><p className="text-slate-500">Date: {d(inv.created_at)}</p>
            <p className="mt-2 inline-block rounded bg-green-100 text-green-800 px-2 py-0.5 text-xs font-semibold uppercase">{inv.status}</p></div>
        </div>
        <div className="mt-8"><p className="text-xs uppercase text-slate-500">Billed to</p><p className="font-semibold">{inv.billed_to?.name}</p>
          <p>{[inv.billed_to?.address, inv.billed_to?.city].filter(Boolean).join(', ')}</p>{inv.billed_to?.gstin && <p>GSTIN: {inv.billed_to.gstin}</p>}</div>
        <table className="w-full mt-8">
          <thead><tr className="border-b-2 border-slate-800 text-left"><th className="py-2">Description</th><th className="py-2">Period</th><th className="py-2 text-right">Amount</th></tr></thead>
          <tbody><tr className="border-b"><td className="py-3">Central Cafe {inv.plan_name} plan subscription</td><td>{d(inv.period_start)} - {d(inv.period_end)}</td><td className="text-right">{inr(inv.subtotal)}</td></tr></tbody>
        </table>
        <div className="mt-4 ml-auto w-64 space-y-1">
          <div className="flex justify-between"><span>Subtotal</span><span>{inr(inv.subtotal)}</span></div>
          <div className="flex justify-between"><span>GST ({Number(inv.tax_rate)}%)</span><span>{inr(inv.tax_amount)}</span></div>
          <div className="flex justify-between font-bold text-base border-t pt-2"><span>Total</span><span>{inr(inv.total)}</span></div>
        </div>
        {inv.payment_method && <p className="mt-8 text-slate-500">Paid via {label(inv.payment_method)}{inv.payment_utr ? ` · Ref ${inv.payment_utr}` : ''}</p>}
        <p className="mt-2 text-xs text-slate-400">This is a computer generated invoice.</p>
      </div>
    </div>
  )
}

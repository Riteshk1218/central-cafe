import { Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'
import CrudPage from '../../components/CrudPage'
import { Alert, Badge, Button, Card, DataTable, ErrorBox, Field, Input, Modal, PageHeader, Select, Spinner, Tabs, Textarea, Toggle, UpgradeNotice, cx, useConfirm, useToast } from '../../components/ui'
import { api, del } from '../../lib/api'
import { useCafe } from '../../lib/cafe'
import { d, inr, label } from '../../lib/format'
import { useApi } from '../../lib/hooks'

const TYPES = [['percentage', 'Percentage off'], ['fixed', 'Flat amount off'], ['tiered', 'Bill tiers (e.g. Father\'s Day)'], ['buy_x_get_y', 'Buy X Get Y free']]
const TAGS = ['general', 'happy_hour', 'weekend', 'festival', 'birthday', 'first_order', 'coupon']
const CHANNELS = ['dine_in', 'takeaway', 'delivery', 'website', 'qr', 'external']
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const blank = { title: '', description: '', tag: 'general', offer_type: 'percentage', scope: 'bill', value: 10, buy_qty: 1, get_qty: 1, min_bill: 0, max_discount: '',
  products: [], categories: [], dining_areas: [], channels: [], start_date: '', end_date: '', start_time: '', end_time: '', days_of_week: [], first_order_only: false,
  birthday_only: false, requires_coupon: false, coupon_code: '', usage_limit_total: '', usage_limit_per_customer: '', priority: 0, stackable: false, is_active: true,
  show_on_website: true, tiers: [] }

function CheckList({ items, value, onChange, cols = 3 }) {
  return (
    <div className={cx('grid gap-1.5 max-h-40 overflow-y-auto scroll-thin rounded-lg border border-slate-200 p-2', cols === 3 ? 'sm:grid-cols-3' : 'sm:grid-cols-2')}>
      {items.map((it) => (
        <label key={it.value} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={value.includes(it.value)} onChange={(e) => onChange(e.target.checked ? [...value, it.value] : value.filter((v) => v !== it.value))} />{it.label}</label>
      ))}
      {items.length === 0 && <span className="text-xs text-slate-400">Nothing to choose yet.</span>}
    </div>
  )
}

function OfferEditor({ offer, onClose, onSaved }) {
  const { feature } = useCafe()
  const toast = useToast()
  const products = useApi('/cafe/products/', { all: 1 }).data || []
  const cats = useApi('/cafe/categories/').data || []
  const areas = useApi('/cafe/areas/').data || []
  const [o, setO] = useState(() => ({ ...blank, ...offer, coupon_code: offer?.coupon_codes?.[0] || '', max_discount: offer?.max_discount ?? '', usage_limit_total: offer?.usage_limit_total ?? '',
    usage_limit_per_customer: offer?.usage_limit_per_customer ?? '', start_date: offer?.start_date || '', end_date: offer?.end_date || '', start_time: offer?.start_time || '', end_time: offer?.end_time || '' }))
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)
  const [preview, setPreview] = useState(null)
  const set = (k, v) => setO((x) => ({ ...x, [k]: v }))
  // Sections start open if they already have values, then stay as the user leaves them (they no longer collapse while typing).
  const [openWhen, setOpenWhen] = useState(() => !!(offer?.start_date || offer?.start_time || offer?.days_of_week?.length || offer?.channels?.length || offer?.dining_areas?.length))
  const [openLimits, setOpenLimits] = useState(() => !!(offer?.coupon_codes?.length || offer?.usage_limit_total))
  const adv = feature('advanced_discounts')
  const body = () => {
    const b = { ...o }
    ;['max_discount', 'usage_limit_total', 'usage_limit_per_customer', 'start_date', 'end_date', 'start_time', 'end_time'].forEach((k) => { if (b[k] === '') b[k] = null })
    if (!b.coupon_code) delete b.coupon_code
    delete b.coupon_codes; delete b.times_used; delete b.is_live; delete b.is_advanced
    return b
  }
  const save = async () => {
    setBusy(true); setErr(null)
    try { await api(o.id ? `/cafe/offers/${o.id}/` : '/cafe/offers/', { method: o.id ? 'PATCH' : 'POST', body: body() }); toast.success('Offer saved'); onSaved(); onClose() }
    catch (e) { setErr(e) } finally { setBusy(false) }
  }
  const runPreview = async (bill) => { try { setPreview(await api('/cafe/offers/preview/', { method: 'POST', body: { ...body(), sample_bill: bill } })) } catch (e) { setErr(e) } }
  return (
    <Modal open onClose={onClose} title={o.id ? 'Edit offer' : 'New offer'} size="lg" footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={busy} onClick={save}>Save offer</Button></>}>
      <div className="space-y-5">
        {err && (err.isUpgrade ? <UpgradeNotice compact message={err.message} /> : <ErrorBox error={err} />)}
        {!adv && <Alert tone="info">Your plan includes simple bill discounts. BOGO, tiers, happy hours and product/category offers need a plan with advanced discounts.</Alert>}
        <div className="grid sm:grid-cols-2 gap-4">
          <Field label="Offer title" required><Input value={o.title} onChange={(e) => set('title', e.target.value)} placeholder="Weekend 15% off" /></Field>
          <Field label="Label"><Select value={o.tag} onChange={(e) => set('tag', e.target.value)} options={TAGS.map((t) => ({ value: t, label: label(t) }))} /></Field>
          <Field label="Description (shown to customers)" className="sm:col-span-2"><Textarea rows={2} value={o.description} onChange={(e) => set('description', e.target.value)} /></Field>
        </div>
        <div>
          <p className="text-sm font-medium mb-2">Discount type</p>
          <div className="grid sm:grid-cols-4 gap-2">{TYPES.map(([v, l]) => <button key={v} onClick={() => set('offer_type', v)} className={cx('rounded-lg border p-2.5 text-sm text-left', o.offer_type === v ? 'border-brand-600 bg-brand-50 font-medium' : 'border-slate-300')}>{l}</button>)}</div>
        </div>
        <div className="grid sm:grid-cols-3 gap-4">
          {o.offer_type === 'percentage' && <Field label="Percent off"><Input type="number" min="0" max="100" value={o.value} onChange={(e) => set('value', e.target.value)} /></Field>}
          {o.offer_type === 'fixed' && <Field label="Amount off (Rs)"><Input type="number" min="0" value={o.value} onChange={(e) => set('value', e.target.value)} /></Field>}
          {o.offer_type === 'buy_x_get_y' && <><Field label="Buy quantity"><Input type="number" min="1" value={o.buy_qty} onChange={(e) => set('buy_qty', e.target.value)} /></Field>
            <Field label="Get free quantity"><Input type="number" min="1" value={o.get_qty} onChange={(e) => set('get_qty', e.target.value)} /></Field></>}
          <Field label="Minimum bill (Rs)"><Input type="number" min="0" value={o.min_bill} onChange={(e) => set('min_bill', e.target.value)} /></Field>
          <Field label="Maximum discount (Rs)" hint="Optional cap"><Input type="number" min="0" value={o.max_discount} onChange={(e) => set('max_discount', e.target.value)} /></Field>
        </div>
        {o.offer_type === 'tiered' && (
          <div><p className="text-sm font-medium mb-2">Bill tiers</p>
            {o.tiers.map((t, i) => (
              <div key={i} className="flex items-center gap-2 mb-2 text-sm">Bill ≥ Rs<Input type="number" className="w-28" value={t.min_bill} onChange={(e) => set('tiers', o.tiers.map((x, j) => (j === i ? { ...x, min_bill: e.target.value } : x)))} />
                → <Input type="number" className="w-20" value={t.percent} onChange={(e) => set('tiers', o.tiers.map((x, j) => (j === i ? { ...x, percent: e.target.value } : x)))} />% off
                <Button size="icon" variant="ghost" icon={Trash2} aria-label="Remove tier" onClick={() => set('tiers', o.tiers.filter((_, j) => j !== i))} /></div>))}
            <Button size="sm" variant="soft" icon={Plus} onClick={() => set('tiers', [...o.tiers, { min_bill: o.tiers.length ? Number(o.tiers.at(-1).min_bill) + 500 : 500, percent: o.tiers.length ? Number(o.tiers.at(-1).percent) + 5 : 10 }])}>Add tier</Button>
          </div>)}
        <div>
          <p className="text-sm font-medium mb-2">Applies to</p>
          <div className="flex gap-2 mb-2">{[['bill', 'Whole bill'], ['products', 'Selected products'], ['categories', 'Selected categories']].map(([v, l]) =>
            <button key={v} onClick={() => set('scope', v)} className={cx('h-9 px-3 rounded-lg border text-sm', o.scope === v ? 'border-brand-600 bg-brand-50 font-medium' : 'border-slate-300')}>{l}</button>)}</div>
          {o.scope === 'products' && <CheckList items={products.map((p) => ({ value: p.id, label: p.name }))} value={o.products} onChange={(v) => set('products', v)} />}
          {o.scope === 'categories' && <CheckList items={cats.map((c) => ({ value: c.id, label: c.name }))} value={o.categories} onChange={(v) => set('categories', v)} />}
        </div>
        <details className="rounded-lg border border-slate-200 p-3" open={openWhen} onToggle={(e) => setOpenWhen(e.currentTarget.open)}>
          <summary className="cursor-pointer text-sm font-medium">When & where (dates, happy hours, days, channels, areas)</summary>
          <div className="grid sm:grid-cols-2 gap-4 mt-3">
            <Field label="Start date"><Input type="date" value={o.start_date} onChange={(e) => set('start_date', e.target.value)} /></Field>
            <Field label="End date"><Input type="date" value={o.end_date} onChange={(e) => set('end_date', e.target.value)} /></Field>
            <Field label="Daily start time" hint="For happy hours"><Input type="time" value={o.start_time} onChange={(e) => set('start_time', e.target.value)} /></Field>
            <Field label="Daily end time"><Input type="time" value={o.end_time} onChange={(e) => set('end_time', e.target.value)} /></Field>
          </div>
          <p className="text-sm mt-3 mb-1">Days (none = every day)</p>
          <div className="flex flex-wrap gap-1">{DAYS.map((dd, i) => <button key={dd} onClick={() => set('days_of_week', o.days_of_week.includes(i) ? o.days_of_week.filter((x) => x !== i) : [...o.days_of_week, i])}
            className={cx('h-9 w-12 rounded-lg border text-sm', o.days_of_week.includes(i) ? 'bg-brand-700 text-white border-brand-700' : 'border-slate-300')}>{dd}</button>)}</div>
          <p className="text-sm mt-3 mb-1">Order channels (none = all)</p>
          <CheckList items={CHANNELS.map((c) => ({ value: c, label: label(c) }))} value={o.channels} onChange={(v) => set('channels', v)} />
          <p className="text-sm mt-3 mb-1">Dining areas (none = all)</p>
          <CheckList items={areas.map((a) => ({ value: a.id, label: a.name }))} value={o.dining_areas} onChange={(v) => set('dining_areas', v)} />
        </details>
        <details className="rounded-lg border border-slate-200 p-3" open={openLimits} onToggle={(e) => setOpenLimits(e.currentTarget.open)}>
          <summary className="cursor-pointer text-sm font-medium">Coupon code, usage limits & stacking</summary>
          <div className="grid sm:grid-cols-2 gap-4 mt-3">
            <Field label="Coupon code (optional)" hint="If set, customers must enter this code"><Input value={o.coupon_code} onChange={(e) => set('coupon_code', e.target.value.toUpperCase())} placeholder="WEEKEND15" /></Field>
            <div className="pt-6"><Toggle checked={o.requires_coupon || !!o.coupon_code} onChange={(v) => set('requires_coupon', v)} label="Only with a coupon code" /></div>
            <Field label="Total uses allowed" hint="Empty = unlimited"><Input type="number" min="1" value={o.usage_limit_total} onChange={(e) => set('usage_limit_total', e.target.value)} /></Field>
            <Field label="Uses per customer" hint="Needs customer phone at billing"><Input type="number" min="1" value={o.usage_limit_per_customer} onChange={(e) => set('usage_limit_per_customer', e.target.value)} /></Field>
            <Field label="Priority" hint="Higher applies first"><Input type="number" value={o.priority} onChange={(e) => set('priority', e.target.value)} /></Field>
            <div className="pt-6"><Toggle checked={o.stackable} onChange={(v) => set('stackable', v)} label="Can combine with other offers" hint="Only if stacking is enabled in Settings" /></div>
            <Toggle checked={o.first_order_only} onChange={(v) => set('first_order_only', v)} label="First order only" />
            <Toggle checked={o.birthday_only} onChange={(v) => set('birthday_only', v)} label="Customer's birthday only" />
          </div>
        </details>
        <div className="grid sm:grid-cols-2 gap-3">
          <Toggle checked={o.is_active} onChange={(v) => set('is_active', v)} label="Active" />
          <Toggle checked={o.show_on_website} onChange={(v) => set('show_on_website', v)} label="Show on customer website" />
        </div>
        {o.scope === 'bill' && o.offer_type !== 'buy_x_get_y' && (
          <div className="rounded-lg bg-slate-50 p-3 text-sm flex flex-wrap items-center gap-2">Try it: on a bill of
            {[500, 1000, 1500].map((b) => <Button key={b} size="sm" variant="secondary" onClick={() => runPreview(b)}>{inr(b, { whole: true })}</Button>)}
            {preview && <span className="font-medium">→ discount {inr(preview.discount)}, customer pays {inr(preview.payable)}</span>}
          </div>)}
      </div>
    </Modal>
  )
}

export default function Offers() {
  const [tab, setTab] = useState('offers')
  const { data, error, reload } = useApi('/cafe/offers/', { page_size: 200 })
  const [edit, setEdit] = useState(null)
  const toast = useToast()
  const confirm = useConfirm()
  const remove = async (o) => {
    if (!(await confirm({ title: `Delete "${o.title}"?`, message: 'Past bills keep the discount they received.', confirmText: 'Delete' }))) return
    try { await del(`/cafe/offers/${o.id}/`); reload(true) } catch (e) { toast.error(e) }
  }
  return (
    <div>
      <PageHeader title="Offers & Coupons" subtitle="Discounts are always validated on the server. Staff cannot change discount amounts by hand."
        actions={tab === 'offers' && <Button icon={Plus} onClick={() => setEdit({})}>New offer</Button>} />
      <Tabs value={tab} onChange={setTab} className="mb-4" tabs={[{ value: 'offers', label: 'Offers' }, { value: 'coupons', label: 'Coupon codes' }]} />
      {tab === 'offers' ? (
        <Card padded={false}><div className="p-2 sm:p-4">
          {error ? <ErrorBox error={error} /> : !data ? <Spinner /> : (
            <DataTable rows={data.results} onRowClick={(r) => setEdit(r)} empty="No offers yet. Create your first offer to attract customers." columns={[
              { key: 'title', label: 'Offer', render: (r) => <div><p className="font-medium">{r.title}</p><p className="text-xs text-slate-500">{label(r.offer_type)} · {label(r.scope)}{r.tag !== 'general' && ` · ${label(r.tag)}`}</p></div> },
              { key: 'value', label: 'Discount', render: (r) => r.offer_type === 'percentage' ? `${Number(r.value)}%` : r.offer_type === 'fixed' ? inr(r.value, { whole: true }) : r.offer_type === 'tiered' ? `${r.tiers.length} tiers` : `Buy ${r.buy_qty} get ${r.get_qty}` },
              { key: 'min_bill', label: 'Min bill', render: (r) => (Number(r.min_bill) ? inr(r.min_bill, { whole: true }) : '-') },
              { key: 'coupon_codes', label: 'Coupon', sort: false, render: (r) => r.coupon_codes.map((c) => <Badge key={c} tone="purple">{c}</Badge>) },
              { key: 'validity', label: 'Valid', sort: false, render: (r) => <span className="text-xs">{r.start_date || r.end_date ? `${d(r.start_date)} - ${d(r.end_date)}` : 'Always'}{r.start_time && ` · ${r.start_time.slice(0, 5)}-${r.end_time?.slice(0, 5)}`}</span> },
              { key: 'times_used', label: 'Used', align: 'right' },
              { key: 'is_live', label: 'Status', render: (r) => !r.is_active ? <Badge>Inactive</Badge> : r.is_live ? <Badge tone="green">Live now</Badge> : <Badge tone="yellow">Scheduled / expired</Badge> },
              { key: 'x', label: '', sort: false, render: (r) => <span onClick={(e) => e.stopPropagation()}><Button size="icon" variant="ghost" icon={Trash2} aria-label="Delete" className="text-red-600" onClick={() => remove(r)} /></span> },
            ]} />)}
        </div></Card>
      ) : (
        <CrudPage title="Coupon codes" endpoint="/cafe/coupons/" createLabel="Add coupon code" defaults={{ is_active: true }}
          columns={[{ key: 'code', label: 'Code', render: (r) => <Badge tone="purple">{r.code}</Badge> }, { key: 'offer_title', label: 'Offer' },
            { key: 'times_used', label: 'Used', align: 'right' }, { key: 'usage_limit', label: 'Limit', align: 'right', render: (r) => r.usage_limit ?? '∞' },
            { key: 'is_active', label: 'Active', render: (r) => (r.is_active ? 'Yes' : 'No') }]}
          fields={[{ name: 'code', label: 'Code', required: true, placeholder: 'FATHER20' },
            { name: 'offer', label: 'Offer', type: 'select', required: true, options: (data?.results || []).map((o) => ({ value: o.id, label: o.title })) },
            { name: 'usage_limit', label: 'Total uses (empty = unlimited)', type: 'number' }, { name: 'per_customer_limit', label: 'Uses per customer', type: 'number' },
            { name: 'is_active', label: 'Active', type: 'toggle' }]} />
      )}
      {edit && <OfferEditor offer={edit.id ? edit : null} onClose={() => setEdit(null)} onSaved={() => reload(true)} />}
    </div>
  )
}

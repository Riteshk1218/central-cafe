// Fast POS. Prices shown on tiles are a preview; the bill on the right is always calculated by the server.
import { Minus, Plus, Search, Send, ShoppingCart, Trash2, X } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { PaymentDialog } from '../../components/OrderPanel'
import { Alert, Badge, Button, Card, EmptyState, ErrorBox, Field, FoodTypeDot, Input, Modal, Select, Spinner, cx, useToast } from '../../components/ui'
import { api, idemKey, post } from '../../lib/api'
import { useCafe } from '../../lib/cafe'
import { inr, label } from '../../lib/format'
import { useApi, useDebounced } from '../../lib/hooks'

function displayPrice(p, orderType, areaId) {
  if (orderType === 'dine_in' && areaId) {
    const ap = p.area_prices.find((x) => x.area === areaId)
    if (ap) return Number(ap.price)
  }
  if (orderType !== 'dine_in') {
    const cp = p.channel_prices.find((x) => x.channel === orderType)
    if (cp) return Number(cp.price)
  }
  return Number(p.base_price)
}

export default function POS() {
  const [params] = useSearchParams()
  const nav = useNavigate()
  const toast = useToast()
  const { can, ctx } = useCafe()
  const existingId = params.get('order')
  const { data: products, error } = useApi('/cafe/products/', { all: 1 })
  const { data: cats } = useApi('/cafe/categories/')
  const { data: floor } = useApi('/cafe/floor/live/')
  const { data: existing } = useApi(existingId ? `/cafe/orders/${existingId}/` : null)
  const [orderType, setOrderType] = useState('dine_in')
  const [tableId, setTableId] = useState(params.get('table') ? Number(params.get('table')) : '')
  const [cat, setCat] = useState('all')
  const [search, setSearch] = useState('')
  const [cart, setCart] = useState([])
  const [cust, setCust] = useState({ customer_name: '', customer_phone: '', delivery_address: '', notes: '', guests: '' })
  const [coupon, setCoupon] = useState('')
  const [disc, setDisc] = useState('')
  const [quote, setQuote] = useState(null)
  const [quoteErr, setQuoteErr] = useState(null)
  const [picker, setPicker] = useState(null)
  const [busy, setBusy] = useState(false)
  const [payOrder, setPayOrder] = useState(null)
  const [submitKey, setSubmitKey] = useState(idemKey())
  const [showCart, setShowCart] = useState(false)

  const table = floor?.tables.find((t) => t.id === Number(tableId))
  const areaId = existing ? existing.area : table?.area
  const effType = existing ? existing.order_type : orderType
  const q = useDebounced(search, 150)
  const visible = useMemo(() => (products || []).filter((p) => p.is_available && (cat === 'all' || p.category === Number(cat)) &&
    (!q || p.name.toLowerCase().includes(q.toLowerCase()))), [products, cat, q])

  const items = cart.map((c) => ({ product: c.product.id, variant: c.variant?.id || null, addons: c.addons.map((a) => a.id), quantity: c.qty, notes: c.notes }))
  const quoteBody = { order_type: effType, table: effType === 'dine_in' ? (existing?.table || tableId || null) : null, items, coupon_code: existing ? '' : coupon,
    manual_discount_percent: existing ? undefined : disc || undefined, customer_phone: cust.customer_phone || undefined }
  const quoteKey = JSON.stringify(quoteBody)
  const debouncedKey = useDebounced(quoteKey, 250)
  useEffect(() => {
    if (!cart.length) { setQuote(null); setQuoteErr(null); return }
    api('/cafe/orders/quote/', { method: 'POST', body: JSON.parse(debouncedKey) }).then((d) => { setQuote(d); setQuoteErr(null) }).catch(setQuoteErr)
  }, [debouncedKey]) // eslint-disable-line react-hooks/exhaustive-deps

  const add = (product, variant = null, addons = [], qty = 1, notes = '') => {
    if (!product.in_stock) return toast.error(`${product.name} is out of stock`)
    const key = `${product.id}|${variant?.id || ''}|${addons.map((a) => a.id).sort().join(',')}|${notes}`
    setCart((c) => {
      const i = c.findIndex((x) => x.key === key)
      if (i >= 0) { const n = [...c]; n[i] = { ...n[i], qty: n[i].qty + qty }; return n }
      return [...c, { key, product, variant, addons, qty, notes }]
    })
  }
  const tap = (p) => {
    const variants = p.variants.filter((v) => v.is_available)
    const addons = p.addons.filter((a) => a.is_available)
    if (variants.length > 1 || addons.length) setPicker({ p, variant: variants.find((v) => v.is_default) || variants[0] || null, addons: [], qty: 1, notes: '' })
    else add(p, variants[0] || null)
  }
  const setQty = (key, d) => setCart((c) => c.map((x) => (x.key === key ? { ...x, qty: x.qty + d } : x)).filter((x) => x.qty > 0))

  const submit = async (thenPay) => {
    if (!cart.length) return
    if (!existing && effType === 'dine_in' && !tableId) return toast.error('Choose a table for dine-in')
    setBusy(true)
    try {
      let order
      if (existing) {
        order = await post(`/cafe/orders/${existing.id}/add-items/`, { items })
        toast.success(`Added to order #${order.number}. Sent to kitchen.`)
      } else {
        order = await api('/cafe/orders/', { method: 'POST', headers: { 'X-Idempotency-Key': submitKey },
          body: { ...quoteBody, ...cust, guests: cust.guests || null, table: effType === 'dine_in' ? Number(tableId) : null } })
        toast.success(`Order #${order.number} created and sent to kitchen`)
      }
      setCart([]); setCoupon(''); setDisc(''); setSubmitKey(idemKey()); setShowCart(false)
      if (thenPay && can('billing.payment')) setPayOrder(order)
      else if (existing || effType === 'dine_in') nav('/app/floor')
    } catch (e) { toast.error(e) } finally { setBusy(false) }
  }

  if (error) return <ErrorBox error={error} />
  if (!products || !floor) return <Spinner />
  if (!products.length) return <Card><EmptyState icon={ShoppingCart} title="Your menu is empty" text="Add categories and products before taking orders." action={<Button onClick={() => nav('/app/menu')}>Go to menu</Button>} /></Card>
  const count = cart.reduce((s, c) => s + c.qty, 0)

  const cartPanel = (
    <div className="flex flex-col h-full">
      <div className="p-4 border-b border-slate-100 space-y-3">
        {existing ? <Alert>Adding items to <strong>order #{existing.number}</strong>{existing.table_number && ` · Table ${existing.table_number}`}</Alert> : <>
          <div className="grid grid-cols-3 gap-1" role="radiogroup" aria-label="Order type">
            {['dine_in', 'takeaway', 'delivery'].map((t) => <button key={t} role="radio" aria-checked={orderType === t} onClick={() => setOrderType(t)}
              className={cx('h-9 rounded-lg text-sm font-medium border', orderType === t ? 'bg-brand-700 text-white border-brand-700' : 'border-slate-300')}>{label(t)}</button>)}
          </div>
          {orderType === 'dine_in' && (
            <Select aria-label="Table" value={tableId} onChange={(e) => setTableId(e.target.value ? Number(e.target.value) : '')} placeholder="Select table..."
              options={floor.areas.flatMap((a) => floor.tables.filter((t) => t.area === a.id).map((t) => ({ value: t.id, label: `${a.name} · ${t.number}${t.order ? ` (busy #${t.order.number})` : ` (${t.capacity} seats)`}` })))} />
          )}
          {table?.order && <Alert tone="warning">Table {table.number} already has order #{table.order.number}. <button className="underline" onClick={() => nav(`/app/pos?order=${table.order.id}`)}>Add to it instead</button></Alert>}
        </>}
      </div>
      <div className="flex-1 overflow-y-auto scroll-thin p-4 space-y-2">
        {cart.length === 0 && <p className="text-sm text-slate-400 text-center py-10">Tap items to add them.</p>}
        {cart.map((c, idx) => (
          <div key={c.key} className="flex items-start gap-2 text-sm">
            <FoodTypeDot type={c.product.food_type} />
            <div className="flex-1 min-w-0">
              <p className="font-medium leading-tight">{c.product.name}{c.variant && <span className="text-slate-500"> · {c.variant.name}</span>}</p>
              {c.addons.length > 0 && <p className="text-xs text-slate-500">+ {c.addons.map((a) => a.name).join(', ')}</p>}
              <input className="text-xs text-amber-700 placeholder:text-slate-300 w-full outline-none" placeholder="Add note (e.g. less spicy)" value={c.notes}
                onChange={(e) => setCart((cc) => cc.map((x, i) => (i === idx ? { ...x, notes: e.target.value } : x)))} aria-label={`Note for ${c.product.name}`} />
            </div>
            <div className="flex items-center gap-1">
              <button aria-label="Decrease" onClick={() => setQty(c.key, -1)} className="h-7 w-7 rounded border border-slate-300 flex items-center justify-center"><Minus className="h-3 w-3" /></button>
              <span className="w-6 text-center font-medium">{c.qty}</span>
              <button aria-label="Increase" onClick={() => setQty(c.key, 1)} className="h-7 w-7 rounded border border-slate-300 flex items-center justify-center"><Plus className="h-3 w-3" /></button>
            </div>
            <span className="w-16 text-right">{quote?.lines?.[idx] ? inr(quote.lines[idx].subtotal, { whole: true }) : ''}</span>
          </div>
        ))}
      </div>
      <div className="border-t border-slate-100 p-4 space-y-3 bg-slate-50">
        {!existing && <details className="text-sm"><summary className="cursor-pointer font-medium text-slate-700">Customer, coupon & notes</summary>
          <div className="grid grid-cols-2 gap-2 mt-2">
            <Input placeholder="Customer phone" value={cust.customer_phone} onChange={(e) => setCust({ ...cust, customer_phone: e.target.value })} />
            <Input placeholder="Customer name" value={cust.customer_name} onChange={(e) => setCust({ ...cust, customer_name: e.target.value })} />
            {orderType === 'dine_in' && <Input type="number" min="1" placeholder="Guests" value={cust.guests} onChange={(e) => setCust({ ...cust, guests: e.target.value })} />}
            <Input placeholder="Coupon code" value={coupon} onChange={(e) => setCoupon(e.target.value.toUpperCase())} />
            {can('billing.discount') && <Input type="number" min="0" placeholder={`Discount % (max ${ctx.settings.max_manual_discount_percent})`} value={disc} onChange={(e) => setDisc(e.target.value)} />}
            {orderType === 'delivery' && <Input className="col-span-2" placeholder="Delivery address" value={cust.delivery_address} onChange={(e) => setCust({ ...cust, delivery_address: e.target.value })} />}
            <Input className="col-span-2" placeholder="Order note for kitchen" value={cust.notes} onChange={(e) => setCust({ ...cust, notes: e.target.value })} />
          </div></details>}
        {quoteErr && <p className="text-xs text-red-600">{quoteErr.message}</p>}
        {quote && (
          <div className="text-sm space-y-0.5">
            <Row k="Subtotal" v={inr(quote.subtotal)} />
            {quote.discounts.map((d, i) => <Row key={i} k={d.label} v={`-${inr(d.amount)}`} cls="text-green-700" />)}
            {quote.coupon_message && <p className="text-xs text-amber-700">{quote.coupon_message}</p>}
            <Row k="GST" v={inr(quote.tax_total)} />
            {Number(quote.service_charge) > 0 && <Row k="Service charge" v={inr(quote.service_charge)} />}
            {Number(quote.round_off) !== 0 && <Row k="Round off" v={inr(quote.round_off)} />}
            <Row k={existing ? 'These items' : 'Total'} v={inr(quote.grand_total)} cls="text-lg font-bold pt-1" />
          </div>
        )}
        <div className="grid grid-cols-2 gap-2">
          <Button variant="secondary" size="lg" icon={Send} loading={busy} disabled={!cart.length} onClick={() => submit(false)}>{existing ? 'Add to order' : 'Send to kitchen'}</Button>
          {can('billing.payment') && <Button size="lg" loading={busy} disabled={!cart.length} onClick={() => submit(true)}>{existing ? 'Add & pay' : 'Save & pay'}</Button>}
        </div>
        {cart.length > 0 && <button className="text-xs text-slate-500 hover:text-red-600 inline-flex items-center gap-1" onClick={() => setCart([])}><Trash2 className="h-3 w-3" />Clear cart</button>}
      </div>
    </div>
  )

  return (
    <div className="flex gap-4 h-[calc(100vh-7rem)]">
      <div className="flex-1 min-w-0 flex flex-col">
        <div className="flex flex-wrap gap-2 mb-3">
          <div className="relative flex-1 min-w-[200px]"><Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
            <Input autoFocus placeholder="Search menu (press / to focus)" value={search} onChange={(e) => setSearch(e.target.value)} className="pl-9 h-11" aria-label="Search menu" /></div>
          {existingId && <Button variant="ghost" icon={X} onClick={() => nav('/app/pos')}>New order instead</Button>}
        </div>
        <div className="flex gap-2 overflow-x-auto scroll-thin pb-2 mb-2">
          {[{ id: 'all', name: 'All' }, ...(cats || []).filter((c) => c.is_active)].map((c) => (
            <button key={c.id} onClick={() => setCat(String(c.id))} className={cx('px-4 h-10 rounded-full text-sm font-medium whitespace-nowrap border', String(cat) === String(c.id) ? 'bg-slate-900 text-white border-slate-900' : 'bg-white border-slate-200')}>{c.name}</button>
          ))}
        </div>
        <div className="flex-1 overflow-y-auto scroll-thin grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 2xl:grid-cols-5 gap-3 content-start pb-24 lg:pb-2">
          {visible.map((p) => (
            <button key={p.id} onClick={() => tap(p)} disabled={!p.in_stock}
              className="text-left bg-white rounded-xl border border-slate-200 p-3 hover:border-brand-500 hover:shadow-md transition disabled:opacity-40 min-h-[96px] flex flex-col">
              {p.images[0] && <img src={p.images[0].image} alt="" className="h-20 w-full object-cover rounded-lg mb-2" />}
              <div className="flex items-start gap-1.5"><FoodTypeDot type={p.food_type} /><span className="font-medium text-sm leading-tight">{p.name}</span></div>
              <div className="mt-auto pt-2 flex items-center justify-between">
                <span className="font-semibold text-brand-800">{inr(displayPrice(p, effType, areaId), { whole: true })}</span>
                {(p.variants.length > 1 || p.addons.length > 0) && <Badge>options</Badge>}
                {!p.in_stock && <Badge tone="red">Out</Badge>}
              </div>
            </button>
          ))}
          {visible.length === 0 && <p className="col-span-full text-center text-slate-400 py-10">No items match.</p>}
        </div>
      </div>
      <aside className="hidden lg:flex w-[380px] shrink-0 bg-white rounded-xl border border-slate-200 shadow-sm flex-col">{cartPanel}</aside>
      {/* mobile/tablet cart */}
      <button onClick={() => setShowCart(true)} className="lg:hidden fixed bottom-4 left-4 right-4 h-14 rounded-xl bg-brand-700 text-white font-semibold shadow-lg flex items-center justify-between px-5 z-20">
        <span className="flex items-center gap-2"><ShoppingCart className="h-5 w-5" />{count} item{count !== 1 && 's'}</span><span>{quote ? inr(quote.grand_total) : 'View cart'}</span>
      </button>
      {showCart && <div className="lg:hidden fixed inset-0 z-40 bg-slate-900/40" onClick={() => setShowCart(false)}>
        <div className="absolute inset-x-0 bottom-0 top-12 bg-white rounded-t-2xl" onClick={(e) => e.stopPropagation()}>{cartPanel}</div></div>}

      <Modal open={!!picker} onClose={() => setPicker(null)} title={picker?.p.name} size="sm" footer={picker && <Button onClick={() => { add(picker.p, picker.variant, picker.addons, picker.qty, picker.notes); setPicker(null) }}>Add {picker.qty} to order</Button>}>
        {picker && <div className="space-y-4">
          {picker.p.variants.filter((v) => v.is_available).length > 0 && <Field label="Choose size / option"><div className="grid grid-cols-2 gap-2">
            {picker.p.variants.filter((v) => v.is_available).map((v) => <button key={v.id} onClick={() => setPicker({ ...picker, variant: v })}
              className={cx('h-11 rounded-lg border text-sm', picker.variant?.id === v.id ? 'border-brand-600 bg-brand-50 font-semibold' : 'border-slate-300')}>
              {v.name} {Number(v.price_delta) !== 0 && <span className="text-xs">({Number(v.price_delta) > 0 ? '+' : ''}{inr(v.price_delta, { whole: true })})</span>}</button>)}</div></Field>}
          {picker.p.addons.filter((a) => a.is_available).length > 0 && <Field label="Add-ons"><div className="space-y-1">
            {picker.p.addons.filter((a) => a.is_available).map((a) => <label key={a.id} className="flex items-center justify-between text-sm py-1">
              <span className="flex items-center gap-2"><input type="checkbox" checked={picker.addons.some((x) => x.id === a.id)}
                onChange={(e) => setPicker({ ...picker, addons: e.target.checked ? [...picker.addons, a] : picker.addons.filter((x) => x.id !== a.id) })} />{a.name}</span><span>+{inr(a.price, { whole: true })}</span></label>)}</div></Field>}
          <Field label="Quantity"><div className="flex items-center gap-3">
            <Button variant="secondary" size="icon" icon={Minus} aria-label="Less" onClick={() => setPicker({ ...picker, qty: Math.max(1, picker.qty - 1) })} />
            <span className="text-lg font-semibold w-8 text-center">{picker.qty}</span>
            <Button variant="secondary" size="icon" icon={Plus} aria-label="More" onClick={() => setPicker({ ...picker, qty: picker.qty + 1 })} /></div></Field>
          <Field label="Note for kitchen"><Input value={picker.notes} onChange={(e) => setPicker({ ...picker, notes: e.target.value })} placeholder="e.g. no onion" /></Field>
        </div>}
      </Modal>
      <PaymentDialog order={payOrder} open={!!payOrder} onClose={() => { setPayOrder(null); nav(effType === 'dine_in' ? '/app/floor' : '/app/orders') }} onPaid={(o) => setPayOrder(o)} />
    </div>
  )
}

function Row({ k, v, cls }) {
  return <div className={cx('flex justify-between', cls)}><span>{k}</span><span>{v}</span></div>
}

// Customer-facing cafe website: menu, offers, cart, checkout (takeaway / delivery / QR dine-in) and order tracking.
// All prices and totals shown at checkout come from the server's quote; the browser only sends item ids and quantities.
import { BellRing, Clock, MapPin, Minus, Phone, Plus, Receipt, Search, ShoppingBag, Tag, Trash2, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useParams, useSearchParams } from 'react-router-dom'
import { Alert, Button, Drawer, Field, FoodTypeDot, Input, Modal, Spinner, Textarea, cx, useToast } from '../../components/ui'
import { api, idemKey } from '../../lib/api'
import { inr, time } from '../../lib/format'
import { useDebounced } from '../../lib/hooks'

const pub = (slug, path = '', opts = {}) => api(`/public/${slug}/${path}`, { auth: false, cafe: false, ...opts })
const DAY_NAMES = { mon: 'Mon', tue: 'Tue', wed: 'Wed', thu: 'Thu', fri: 'Fri', sat: 'Sat', sun: 'Sun' }
const STEPS = ['new', 'accepted', 'preparing', 'ready', 'served', 'completed']

function useStored(key, initial) {
  const [v, setV] = useState(() => { try { return JSON.parse(localStorage.getItem(key)) ?? initial } catch { return initial } })
  useEffect(() => { localStorage.setItem(key, JSON.stringify(v)) }, [key, v])
  return [v, setV]
}

function ItemPicker({ product, onClose, onAdd, color }) {
  const [variant, setVariant] = useState(product?.variants.find((v) => v.is_default) || product?.variants[0] || null)
  const [addons, setAddons] = useState([])
  const [qty, setQty] = useState(1)
  const [notes, setNotes] = useState('')
  if (!product) return null
  const unit = Number(variant ? variant.price : product.price) + addons.reduce((s, a) => s + Number(a.price), 0)
  return (
    <Modal open onClose={onClose} title={product.name} size="md"
      footer={<Button className="w-full" style={{ background: color }} onClick={() => onAdd({ product, variant, addons, qty, notes })}>Add {qty} · {inr(unit * qty)}</Button>}>
      {product.images[0] && <img src={product.images[0]} alt="" className="w-full h-44 object-cover rounded-lg mb-3" />}
      <p className="text-sm text-slate-600 mb-4">{product.description}</p>
      {product.variants.length > 0 && <fieldset className="mb-4"><legend className="font-medium text-sm mb-2">Choose size</legend>
        {product.variants.map((v) => (
          <label key={v.id} className="flex items-center justify-between py-2 border-b border-slate-100 cursor-pointer text-sm">
            <span className="flex items-center gap-2"><input type="radio" name="variant" checked={variant?.id === v.id} onChange={() => setVariant(v)} className="accent-brand-700" />{v.name}</span>{inr(v.price)}
          </label>))}
      </fieldset>}
      {product.addons.length > 0 && <fieldset className="mb-4"><legend className="font-medium text-sm mb-2">Add-ons</legend>
        {product.addons.map((a) => (
          <label key={a.id} className="flex items-center justify-between py-2 border-b border-slate-100 cursor-pointer text-sm">
            <span className="flex items-center gap-2"><input type="checkbox" className="accent-brand-700" checked={addons.some((x) => x.id === a.id)}
              onChange={(e) => setAddons(e.target.checked ? [...addons, a] : addons.filter((x) => x.id !== a.id))} />{a.name}</span>+ {inr(a.price)}
          </label>))}
      </fieldset>}
      <Field label="Cooking instructions (optional)"><Input value={notes} maxLength={200} onChange={(e) => setNotes(e.target.value)} placeholder="Less spicy, no onion..." /></Field>
      <div className="flex items-center justify-center gap-4 mt-4">
        <Button size="icon" variant="secondary" icon={Minus} aria-label="Less" onClick={() => setQty(Math.max(1, qty - 1))} />
        <span className="text-lg font-semibold w-8 text-center">{qty}</span>
        <Button size="icon" variant="secondary" icon={Plus} aria-label="More" onClick={() => setQty(Math.min(99, qty + 1))} />
      </div>
    </Modal>
  )
}

function OrderTracker({ slug, token, color, onClose }) {
  const [order, setOrder] = useState(null)
  const [error, setError] = useState(null)
  useEffect(() => {
    let alive = true
    const load = () => pub(slug, `orders/${token}/`).then((o) => alive && setOrder(o)).catch((e) => alive && setError(e))
    load()
    const t = setInterval(load, 10000)
    return () => { alive = false; clearInterval(t) }
  }, [slug, token])
  const idx = order ? STEPS.indexOf(order.status) : -1
  return (
    <Modal open onClose={onClose} title={order ? `Order #${order.number}` : 'Your order'} size="md">
      {error ? <Alert tone="error">{error.message}</Alert> : !order ? <Spinner /> : <div className="space-y-4">
        {order.status === 'cancelled' ? <Alert tone="error">This order was cancelled. Please contact the cafe.</Alert> :
          <ol className="flex items-center justify-between text-xs" aria-label="Order progress">
            {STEPS.filter((s) => order.order_type === 'dine_in' || s !== 'served').map((s) => {
              const done = STEPS.indexOf(s) <= idx
              return <li key={s} className="flex flex-col items-center flex-1"><span className="h-3 w-3 rounded-full mb-1" style={{ background: done ? color : '#e2e8f0' }} /><span className={done ? 'font-medium' : 'text-slate-400'}>{s[0].toUpperCase() + s.slice(1)}</span></li>
            })}
          </ol>}
        <p className="text-center text-lg font-semibold">{order.status_label}</p>
        <ul className="text-sm divide-y">{order.items.map((i, k) => <li key={k} className="flex justify-between py-1.5"><span>{i.quantity} × {i.name}{i.variant && ` (${i.variant})`}</span><span>{inr(i.total)}</span></li>)}</ul>
        <div className="text-sm space-y-1 border-t pt-2">
          {Number(order.discount_total) > 0 && <p className="flex justify-between text-green-700"><span>Discount</span><span>- {inr(order.discount_total)}</span></p>}
          <p className="flex justify-between"><span>GST</span><span>{inr(order.tax_total)}</span></p>
          {Number(order.delivery_fee) > 0 && <p className="flex justify-between"><span>Delivery</span><span>{inr(order.delivery_fee)}</span></p>}
          <p className="flex justify-between font-semibold text-base"><span>Total</span><span>{inr(order.grand_total)}</span></p>
        </div>
        <p className="text-xs text-slate-500">{order.payment_status === 'paid' ? 'Paid. Thank you!' : order.pay_note} Placed at {time(order.created_at)}. This page updates automatically.</p>
      </div>}
    </Modal>
  )
}

export default function Store({ slug: propSlug }) {
  const params = useParams()
  const slug = (propSlug || params.slug || '').toLowerCase()
  const [search] = useSearchParams()
  const tableToken = search.get('table') || ''
  const toast = useToast()
  const [cafe, setCafe] = useState(null)
  const [error, setError] = useState(null)
  const [orderType, setOrderType] = useState(tableToken ? 'dine_in' : 'takeaway')
  const [menu, setMenu] = useState(null)
  const [offers, setOffers] = useState([])
  const [cart, setCart] = useStored(`cc-cart:${slug}:${tableToken}`, [])
  const [myOrders, setMyOrders] = useStored(`cc-orders:${slug}`, [])
  const [picker, setPicker] = useState(null)
  const [showCart, setShowCart] = useState(false)
  const [q, setQ] = useState('')
  const [vegOnly, setVegOnly] = useState(false)
  const [cust, setCust] = useStored(`cc-customer:${slug}`, { customer_name: '', customer_phone: '', delivery_address: '' })
  const [notes, setNotes] = useState('')
  const [coupon, setCoupon] = useState('')
  const [quote, setQuote] = useState(null)
  const [quoteErr, setQuoteErr] = useState(null)
  const [placing, setPlacing] = useState(false)
  const [requestId, setRequestId] = useState(idemKey())
  const [tracking, setTracking] = useState(null)
  const qd = useDebounced(q, 200)

  useEffect(() => {
    pub(slug).then((c) => { setCafe(c); document.title = c.name; if (!tableToken && !c.accepts_takeaway && c.accepts_delivery) setOrderType('delivery') }).catch(setError)
    pub(slug, 'offers/').then(setOffers).catch(() => {})
  }, [slug, tableToken])
  useEffect(() => {
    if (!cafe) return
    pub(slug, 'menu/', { params: tableToken ? { table: tableToken } : { order_type: orderType } }).then(setMenu).catch(setError)
  }, [slug, cafe, orderType, tableToken])

  const items = cart.map((c) => ({ product: c.product, variant: c.variant, addons: c.addons, quantity: c.qty, notes: c.notes }))
  const body = { order_type: orderType, table_token: tableToken || undefined, items, coupon_code: coupon.trim(), ...cust, notes }
  const quoteKey = useDebounced(JSON.stringify({ items, orderType, coupon: coupon.trim(), phone: cust.customer_phone }), 400)
  useEffect(() => {
    if (!showCart || !cart.length) { setQuote(null); return }
    const b = { ...body, customer_name: cust.customer_name || 'Guest', customer_phone: /^[0-9+\- ]{7,20}$/.test(cust.customer_phone) ? cust.customer_phone : '0000000', delivery_address: cust.delivery_address || '-' }
    pub(slug, 'quote/', { method: 'POST', body: b }).then((r) => { setQuote(r); setQuoteErr(null) }).catch((e) => { setQuote(null); setQuoteErr(e.message) })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [quoteKey, showCart])

  if (error) return <div className="min-h-screen grid place-items-center p-6 text-center"><div><h1 className="text-2xl font-semibold mb-2">Not available</h1><p className="text-slate-600">{error.message}</p></div></div>
  if (!cafe || !menu) return <div className="min-h-screen grid place-items-center"><Spinner /></div>

  const color = cafe.primary_color || '#0f766e'
  const accent = cafe.secondary_color || '#f59e0b'
  const count = cart.reduce((s, c) => s + c.qty, 0)
  const estimate = cart.reduce((s, c) => s + c.unit * c.qty, 0)
  const cats = menu.categories.map((c) => ({ ...c, products: c.products.filter((p) => (!vegOnly || p.food_type === 'veg') && (!qd || p.name.toLowerCase().includes(qd.toLowerCase()))) })).filter((c) => c.products.length)

  const addLine = ({ product, variant, addons, qty, notes: n }) => {
    const key = `${product.id}:${variant?.id || ''}:${addons.map((a) => a.id).sort().join(',')}:${n || ''}`
    const unit = Number(variant ? variant.price : product.price) + addons.reduce((s, a) => s + Number(a.price), 0)
    setCart((c) => {
      const ex = c.find((x) => x.key === key)
      if (ex) return c.map((x) => (x.key === key ? { ...x, qty: Math.min(99, x.qty + qty) } : x))
      return [...c, { key, product: product.id, name: product.name, variant: variant?.id || null, variantName: variant?.name || '', addons: addons.map((a) => a.id), addonNames: addons.map((a) => a.name), qty, notes: n, unit }]
    })
    setPicker(null)
    toast.success(`${product.name} added`)
  }
  const quickAdd = (p) => (p.variants.length || p.addons.length ? setPicker(p) : addLine({ product: p, variant: null, addons: [], qty: 1, notes: '' }))
  const setQty = (key, qty) => setCart((c) => (qty <= 0 ? c.filter((x) => x.key !== key) : c.map((x) => (x.key === key ? { ...x, qty } : x))))
  const qtyOf = (pid) => cart.filter((c) => c.product === pid).reduce((s, c) => s + c.qty, 0)

  const place = async () => {
    setPlacing(true)
    try {
      const o = await pub(slug, 'orders/', { method: 'POST', body: { ...body, client_request_id: requestId } })
      setMyOrders([{ token: o.token, number: o.number, at: o.created_at }, ...myOrders.filter((x) => x.token !== o.token)].slice(0, 10))
      setCart([]); setCoupon(''); setNotes(''); setShowCart(false); setRequestId(idemKey()); setTracking(o.token)
    } catch (e) { toast.error(e) } finally { setPlacing(false) }
  }
  const tableRequest = async (kind) => {
    try { const r = await pub(slug, `table/${tableToken}/request/`, { method: 'POST', body: { kind } }); toast.success(r.detail) } catch (e) { toast.error(e) }
  }
  const needContact = orderType !== 'dine_in'
  const canPlace = cart.length && quote && !quote.warning && (!needContact || (cust.customer_name && cust.customer_phone)) && (orderType !== 'delivery' || cust.delivery_address)

  return (
    <div className="min-h-screen bg-slate-50 pb-24" style={{ '--store': color }}>
      <header className="relative">
        <div className="h-40 sm:h-56" style={{ background: cafe.banner ? `url(${cafe.banner}) center/cover` : `linear-gradient(135deg, ${color}, ${accent})` }} />
        <div className="max-w-5xl mx-auto px-4 -mt-12 relative">
          <div className="bg-white rounded-2xl shadow-sm border border-slate-200 p-4 sm:p-5 flex gap-4 items-center">
            {cafe.logo ? <img src={cafe.logo} alt={`${cafe.name} logo`} className="h-16 w-16 rounded-xl object-cover" /> :
              <div className="h-16 w-16 rounded-xl grid place-items-center text-white text-2xl font-bold" style={{ background: color }}>{cafe.name[0]}</div>}
            <div className="min-w-0 flex-1">
              <h1 className="text-xl sm:text-2xl font-bold truncate">{cafe.name}</h1>
              {cafe.tagline && <p className="text-slate-600 text-sm">{cafe.tagline}</p>}
              <p className="text-xs text-slate-500 mt-1 flex flex-wrap gap-x-3">{cafe.address && <span className="inline-flex items-center gap-1"><MapPin className="h-3 w-3" />{cafe.address}</span>}{cafe.phone && <a href={`tel:${cafe.phone}`} className="inline-flex items-center gap-1"><Phone className="h-3 w-3" />{cafe.phone}</a>}</p>
            </div>
          </div>
        </div>
      </header>

      <main className="max-w-5xl mx-auto px-4 mt-4 space-y-4">
        {menu.table ? (
          <div className="rounded-xl p-4 text-white flex flex-wrap items-center justify-between gap-3" style={{ background: color }}>
            <div><p className="text-sm opacity-90">You're ordering for</p><p className="text-lg font-semibold">Table {menu.table.number} · {menu.table.area}</p></div>
            <div className="flex gap-2">
              <Button variant="secondary" size="sm" icon={BellRing} onClick={() => tableRequest('assistance')}>Call waiter</Button>
              <Button variant="secondary" size="sm" icon={Receipt} onClick={() => tableRequest('bill')}>Request bill</Button>
            </div>
          </div>
        ) : (cafe.accepts_takeaway || cafe.accepts_delivery) ? (
          <div className="flex gap-2" role="radiogroup" aria-label="Order type">
            {cafe.accepts_takeaway && <button role="radio" aria-checked={orderType === 'takeaway'} onClick={() => setOrderType('takeaway')} className={cx('flex-1 rounded-xl border p-3 text-sm font-medium', orderType === 'takeaway' ? 'text-white border-transparent' : 'bg-white')} style={orderType === 'takeaway' ? { background: color } : undefined}>Takeaway / pickup</button>}
            {cafe.accepts_delivery && <button role="radio" aria-checked={orderType === 'delivery'} onClick={() => setOrderType('delivery')} className={cx('flex-1 rounded-xl border p-3 text-sm font-medium', orderType === 'delivery' ? 'text-white border-transparent' : 'bg-white')} style={orderType === 'delivery' ? { background: color } : undefined}>Delivery{Number(cafe.delivery_fee) > 0 && ` (+${inr(cafe.delivery_fee)})`}</button>}
          </div>
        ) : <Alert tone="info">Online ordering is not available right now. Browse the menu and visit us!</Alert>}

        {myOrders.length > 0 && <div className="flex gap-2 overflow-x-auto scroll-thin">{myOrders.slice(0, 3).map((o) => (
          <button key={o.token} onClick={() => setTracking(o.token)} className="shrink-0 rounded-full bg-white border px-3 py-1.5 text-sm">Track order #{o.number}</button>))}</div>}

        {offers.length > 0 && <section aria-label="Offers"><div className="flex gap-3 overflow-x-auto scroll-thin pb-1">
          {offers.map((o) => (
            <div key={o.id} className="shrink-0 w-64 rounded-xl p-4 text-white" style={{ background: `linear-gradient(135deg, ${accent}, ${color})` }}>
              <p className="text-xs uppercase tracking-wide opacity-90 flex items-center gap-1"><Tag className="h-3 w-3" />{o.tag || 'Offer'}</p>
              <p className="font-semibold mt-1">{o.title}</p>
              {o.description && <p className="text-xs opacity-90 mt-1 line-clamp-2">{o.description}</p>}
              {o.coupon_codes.length > 0 && <button className="mt-2 rounded bg-white/20 px-2 py-0.5 text-xs font-mono" onClick={() => { setCoupon(o.coupon_codes[0]); toast.success(`Code ${o.coupon_codes[0]} will be applied at checkout`) }}>Use {o.coupon_codes[0]}</button>}
            </div>))}
        </div></section>}

        <div className="sticky top-0 z-10 bg-slate-50/95 backdrop-blur py-2 space-y-2">
          <div className="flex gap-2">
            <div className="relative flex-1"><Search className="h-4 w-4 absolute left-3 top-3 text-slate-400" aria-hidden />
              <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search the menu" className="pl-9" aria-label="Search the menu" /></div>
            <label className="flex items-center gap-2 text-sm bg-white border rounded-lg px-3 cursor-pointer"><input type="checkbox" checked={vegOnly} onChange={(e) => setVegOnly(e.target.checked)} className="accent-green-600" />Veg only</label>
          </div>
          <nav className="flex gap-2 overflow-x-auto scroll-thin" aria-label="Menu categories">
            {cats.map((c) => <a key={c.id} href={`#cat-${c.id}`} className="shrink-0 rounded-full bg-white border px-3 py-1 text-sm hover:border-slate-400">{c.name}</a>)}
          </nav>
        </div>

        {cats.length === 0 && <p className="text-center text-slate-500 py-10">No items match your search.</p>}
        {cats.map((c) => (
          <section key={c.id} id={`cat-${c.id}`} className="scroll-mt-28">
            <h2 className="text-lg font-semibold mb-2">{c.name}</h2>
            <div className="grid sm:grid-cols-2 gap-3">
              {c.products.map((p) => {
                const n = qtyOf(p.id)
                return (
                  <article key={p.id} className="bg-white rounded-xl border border-slate-200 p-3 flex gap-3">
                    <div className="flex-1 min-w-0">
                      <p className="flex items-center gap-2 font-medium"><FoodTypeDot type={p.food_type} />{p.name}</p>
                      {(p.is_popular || p.is_featured) && <span className="text-[11px] font-semibold" style={{ color: accent }}>{p.is_popular ? 'Bestseller' : 'Chef special'}</span>}
                      <p className="text-sm font-semibold mt-1">{inr(p.price)}{p.variants.length > 0 && <span className="text-xs text-slate-500 font-normal"> onwards</span>}</p>
                      {p.description && <p className="text-xs text-slate-500 mt-1 line-clamp-2">{p.description}</p>}
                    </div>
                    <div className="w-24 shrink-0 flex flex-col items-center">
                      {p.images[0] ? <img src={p.images[0]} alt={p.name} loading="lazy" className="h-20 w-24 rounded-lg object-cover" /> : <div className="h-20 w-24" />}
                      {!p.in_stock ? <span className="text-xs text-red-600 -mt-3 bg-white px-2 rounded border">Sold out</span> :
                        (orderType !== 'dine_in' && !cafe.accepts_takeaway && !cafe.accepts_delivery) ? null :
                          <button onClick={() => quickAdd(p)} className="-mt-3 rounded-lg border bg-white px-4 py-1 text-sm font-semibold shadow-sm" style={{ color, borderColor: color }} aria-label={`Add ${p.name}`}>
                            {n ? `${n} added +` : 'ADD'}</button>}
                    </div>
                  </article>)
              })}
            </div>
          </section>
        ))}

        <section className="grid sm:grid-cols-2 gap-4 pt-4" aria-label="About">
          {cafe.about && <div className="bg-white rounded-xl border p-4"><h2 className="font-semibold mb-2">About us</h2><p className="text-sm text-slate-600 whitespace-pre-wrap">{cafe.about}</p></div>}
          {Object.values(cafe.opening_hours || {}).some(Boolean) && <div className="bg-white rounded-xl border p-4"><h2 className="font-semibold mb-2 flex items-center gap-2"><Clock className="h-4 w-4" />Opening hours</h2>
            <dl className="text-sm grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">{Object.entries(DAY_NAMES).filter(([k]) => cafe.opening_hours[k]).flatMap(([k, l]) => [<dt key={k} className="text-slate-500">{l}</dt>, <dd key={`${k}v`}>{cafe.opening_hours[k]}</dd>])}</dl>
            {cafe.map_url && <a href={cafe.map_url} target="_blank" rel="noreferrer" className="text-sm underline mt-2 inline-block" style={{ color }}>Get directions</a>}</div>}
        </section>
        <footer className="text-center text-xs text-slate-400 py-6">
          {Object.entries(cafe.social_links || {}).filter(([, v]) => v).map(([k, v]) => <a key={k} href={k === 'whatsapp' ? `https://wa.me/${v.replace(/\D/g, '')}` : v} target="_blank" rel="noreferrer" className="mx-2 underline capitalize">{k}</a>)}
          <p className="mt-2">Powered by Central Cafe</p>
        </footer>
      </main>

      {count > 0 && !showCart && (
        <div className="fixed bottom-0 inset-x-0 p-3 z-20"><button onClick={() => setShowCart(true)} className="max-w-5xl mx-auto w-full flex items-center justify-between rounded-xl px-5 py-3.5 text-white shadow-lg" style={{ background: color }}>
          <span className="flex items-center gap-2 font-medium"><ShoppingBag className="h-5 w-5" />{count} item{count > 1 ? 's' : ''} · {inr(estimate)}</span><span className="font-semibold">View cart →</span>
        </button></div>)}

      <Drawer open={showCart} onClose={() => setShowCart(false)} title={orderType === 'dine_in' ? `Your order · Table ${menu.table?.number}` : 'Your cart'} width="max-w-md"
        footer={<Button className="w-full" size="lg" loading={placing} disabled={!canPlace} onClick={place} style={{ background: color }}>
          {quote ? `Place order · ${inr(quote.grand_total)}` : 'Place order'}</Button>}>
        {!cart.length ? <p className="text-center text-slate-500 py-10">Your cart is empty.</p> : <div className="space-y-4">
          <ul className="divide-y">{cart.map((c) => (
            <li key={c.key} className="py-2 flex items-start gap-2">
              <div className="flex-1 min-w-0"><p className="font-medium text-sm">{c.name}{c.variantName && ` (${c.variantName})`}</p>
                {c.addonNames.length > 0 && <p className="text-xs text-slate-500">+ {c.addonNames.join(', ')}</p>}
                {c.notes && <p className="text-xs text-slate-500 italic">"{c.notes}"</p>}</div>
              <div className="flex items-center gap-1">
                <Button size="icon" variant="ghost" icon={c.qty === 1 ? Trash2 : Minus} aria-label="Less" onClick={() => setQty(c.key, c.qty - 1)} />
                <span className="w-6 text-center text-sm">{c.qty}</span>
                <Button size="icon" variant="ghost" icon={Plus} aria-label="More" onClick={() => setQty(c.key, Math.min(99, c.qty + 1))} />
              </div>
              <span className="w-20 text-right text-sm">{inr(c.unit * c.qty)}</span>
            </li>))}</ul>
          {needContact && <div className="space-y-3">
            <Field label="Your name" required><Input autoComplete="name" value={cust.customer_name} onChange={(e) => setCust({ ...cust, customer_name: e.target.value })} /></Field>
            <Field label="Mobile number" required><Input type="tel" autoComplete="tel" value={cust.customer_phone} onChange={(e) => setCust({ ...cust, customer_phone: e.target.value })} /></Field>
            {orderType === 'delivery' && <Field label="Delivery address" required><Textarea rows={2} autoComplete="street-address" value={cust.delivery_address} onChange={(e) => setCust({ ...cust, delivery_address: e.target.value })} /></Field>}
          </div>}
          {orderType === 'dine_in' && <Field label="Your name (optional)"><Input value={cust.customer_name} onChange={(e) => setCust({ ...cust, customer_name: e.target.value })} /></Field>}
          <Field label="Note for the kitchen (optional)"><Input value={notes} maxLength={255} onChange={(e) => setNotes(e.target.value)} /></Field>
          {cafe.coupons && <Field label="Coupon code"><div className="flex gap-2"><Input value={coupon} onChange={(e) => setCoupon(e.target.value.toUpperCase())} placeholder="Enter code" />{coupon && <Button size="icon" variant="ghost" icon={X} aria-label="Remove coupon" onClick={() => setCoupon('')} />}</div></Field>}
          {quoteErr && <Alert tone="error">{quoteErr}</Alert>}
          {quote && <div className="rounded-lg bg-slate-50 p-3 text-sm space-y-1">
            {quote.coupon_message && <p className={cx('text-xs mb-1', quote.discounts.some((x) => x.coupon_id) ? 'text-green-700' : 'text-amber-700')}>{quote.coupon_message}</p>}
            <p className="flex justify-between"><span>Item total</span><span>{inr(quote.subtotal)}</span></p>
            {quote.discounts.map((x, i) => <p key={i} className="flex justify-between text-green-700"><span>{x.label}</span><span>- {inr(x.amount)}</span></p>)}
            {Number(quote.service_charge) > 0 && <p className="flex justify-between"><span>Service charge</span><span>{inr(quote.service_charge)}</span></p>}
            <p className="flex justify-between"><span>GST</span><span>{inr(quote.tax_total)}</span></p>
            {Number(quote.delivery_fee) > 0 && <p className="flex justify-between"><span>Delivery fee</span><span>{inr(quote.delivery_fee)}</span></p>}
            {Number(quote.round_off) !== 0 && <p className="flex justify-between text-slate-500"><span>Round off</span><span>{inr(quote.round_off)}</span></p>}
            <p className="flex justify-between font-semibold text-base border-t pt-1"><span>To pay</span><span>{inr(quote.grand_total)}</span></p>
            {quote.warning && <p className="text-amber-700 text-xs">{quote.warning}</p>}
          </div>}
          {!quote && !quoteErr && <Spinner label="Calculating total..." />}
          <p className="text-xs text-slate-500">Pay at the counter{orderType === 'delivery' ? ' or to the delivery person' : ''} by cash or UPI. Online payment is not enabled yet.</p>
        </div>}
      </Drawer>

      {picker && <ItemPicker product={picker} color={color} onClose={() => setPicker(null)} onAdd={addLine} />}
      {tracking && <OrderTracker slug={slug} token={tracking} color={color} onClose={() => setTracking(null)} />}
    </div>
  )
}

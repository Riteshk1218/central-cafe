import { ImagePlus, Plus, Star, Trash2 } from 'lucide-react'
import { useState } from 'react'
import CrudPage from '../../components/CrudPage'
import { Badge, Button, Card, DataTable, ErrorBox, Field, FoodTypeDot, Input, Modal, PageHeader, Pagination, SearchBox, Select, Spinner, Tabs,
  Textarea, Toggle, cx, useConfirm, useToast } from '../../components/ui'
import { api, del, post } from '../../lib/api'
import { inr } from '../../lib/format'
import { useApi, useDebounced } from '../../lib/hooks'

const blank = { name: '', description: '', category: '', food_type: 'veg', base_price: '', tax_rate: '', prep_time_minutes: 10, is_available: true,
  in_stock: true, is_featured: false, is_popular: false, sku: '', variants: [], addons: [], area_prices: [], channel_prices: [], images: [] }

function ProductEditor({ product, cats, areas, onClose, onSaved }) {
  const toast = useToast()
  const confirm = useConfirm()
  const [p, setP] = useState(() => ({ ...blank, ...product, tax_rate: product?.tax_rate ?? '' }))
  const [tab, setTab] = useState('basics')
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState(null)
  const set = (k, v) => setP((x) => ({ ...x, [k]: v }))
  const areaPrice = (id) => p.area_prices.find((a) => a.area === id)?.price ?? ''
  const setAreaPrice = (id, v) => set('area_prices', [...p.area_prices.filter((a) => a.area !== id), ...(v === '' ? [] : [{ area: id, price: v }])])
  const chPrice = (c) => p.channel_prices.find((a) => a.channel === c)?.price ?? ''
  const setChPrice = (c, v) => set('channel_prices', [...p.channel_prices.filter((a) => a.channel !== c), ...(v === '' ? [] : [{ channel: c, price: v }])])
  const save = async () => {
    setBusy(true); setErrors(null)
    const body = { ...p, tax_rate: p.tax_rate === '' ? null : p.tax_rate, area_prices_input: p.area_prices.map(({ area, price }) => ({ area, price })),
      channel_prices_input: p.channel_prices, variants: p.variants.map(({ id, name, price_delta, is_default, is_available, sort_order }) => ({ ...(id ? { id } : {}), name, price_delta: price_delta || 0, is_default, is_available, sort_order: sort_order || 0 })),
      addons: p.addons.map(({ id, name, price, is_available }) => ({ ...(id ? { id } : {}), name, price: price || 0, is_available })) }
    delete body.images; delete body.area_prices; delete body.channel_prices
    try {
      const saved = await api(p.id ? `/cafe/products/${p.id}/` : '/cafe/products/', { method: p.id ? 'PATCH' : 'POST', body })
      toast.success('Product saved')
      setP({ ...saved, tax_rate: saved.tax_rate ?? '' })
      onSaved()
      if (!p.id) setTab('images')
    } catch (e) { setErrors(e.errors); toast.error(e) } finally { setBusy(false) }
  }
  const upload = async (files) => {
    for (const f of files) {
      const fd = new FormData(); fd.append('product', p.id); fd.append('image', f)
      try { await post('/cafe/product-images/', fd) } catch (e) { toast.error(e) }
    }
    const fresh = await api(`/cafe/products/${p.id}/`); setP((x) => ({ ...x, images: fresh.images })); onSaved()
  }
  const removeImg = async (img) => {
    if (!(await confirm({ title: 'Delete image?', confirmText: 'Delete' }))) return
    await del(`/cafe/product-images/${img.id}/`); setP((x) => ({ ...x, images: x.images.filter((i) => i.id !== img.id) })); onSaved()
  }
  const primary = async (img) => { await post(`/cafe/product-images/${img.id}/make-primary/`); const fresh = await api(`/cafe/products/${p.id}/`); setP((x) => ({ ...x, images: fresh.images })) }
  const listEditor = (key, cols, add) => (
    <div className="space-y-2">
      {p[key].map((row, i) => (
        <div key={i} className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 p-2">
          {cols.map((c) => c.type === 'toggle'
            ? <Toggle key={c.k} checked={!!row[c.k]} onChange={(v) => set(key, p[key].map((r, j) => (j === i ? { ...r, [c.k]: v } : c.k === 'is_default' && v ? { ...r, is_default: false } : r)))} label={c.label} />
            : <Input key={c.k} type={c.type || 'text'} className={c.cls || 'flex-1 min-w-[120px]'} placeholder={c.label} aria-label={c.label} value={row[c.k] ?? ''} onChange={(e) => set(key, p[key].map((r, j) => (j === i ? { ...r, [c.k]: e.target.value } : r)))} />)}
          <Button size="icon" variant="ghost" icon={Trash2} aria-label="Remove" className="text-red-600" onClick={() => set(key, p[key].filter((_, j) => j !== i))} />
        </div>))}
      <Button size="sm" variant="soft" icon={Plus} onClick={() => set(key, [...p[key], add])}>Add</Button>
    </div>
  )
  return (
    <Modal open onClose={onClose} title={p.id ? `Edit ${p.name}` : 'New product'} size="lg"
      footer={<><Button variant="secondary" onClick={onClose}>Close</Button><Button loading={busy} onClick={save}>Save product</Button></>}>
      <Tabs value={tab} onChange={setTab} className="mb-4" tabs={[{ value: 'basics', label: 'Basics' }, { value: 'prices', label: 'Prices' }, { value: 'options', label: 'Variants & add-ons' }, { value: 'images', label: 'Images' }]} />
      {tab === 'basics' && (
        <div className="grid sm:grid-cols-2 gap-4">
          <Field label="Product name" required error={errors?.name}><Input value={p.name} onChange={(e) => set('name', e.target.value)} /></Field>
          <Field label="Category" required error={errors?.category}><Select value={p.category} onChange={(e) => set('category', e.target.value)} placeholder="Choose..." options={cats.map((c) => ({ value: c.id, label: c.name }))} /></Field>
          <Field label="Description" className="sm:col-span-2"><Textarea value={p.description} onChange={(e) => set('description', e.target.value)} /></Field>
          <Field label="Food type"><div className="grid grid-cols-3 gap-1">{[['veg', 'Veg'], ['non_veg', 'Non-Veg'], ['egg', 'Egg']].map(([v, l]) => (
            <button key={v} onClick={() => set('food_type', v)} className={cx('h-10 rounded-lg border text-sm flex items-center justify-center gap-1.5', p.food_type === v ? 'border-brand-600 bg-brand-50 font-medium' : 'border-slate-300')}><FoodTypeDot type={v} />{l}</button>))}</div></Field>
          <Field label="Preparation time (minutes)"><Input type="number" min="0" value={p.prep_time_minutes} onChange={(e) => set('prep_time_minutes', e.target.value)} /></Field>
          <Field label="SKU / code (optional)"><Input value={p.sku} onChange={(e) => set('sku', e.target.value)} /></Field>
          <div className="sm:col-span-2 grid sm:grid-cols-2 gap-3 pt-2">
            <Toggle checked={p.is_available} onChange={(v) => set('is_available', v)} label="Available" hint="Show on POS and website" />
            <Toggle checked={p.in_stock} onChange={(v) => set('in_stock', v)} label="In stock" hint="Turn off when sold out today" />
            <Toggle checked={p.is_featured} onChange={(v) => set('is_featured', v)} label="Featured" hint="Highlighted on your website" />
            <Toggle checked={p.is_popular} onChange={(v) => set('is_popular', v)} label="Popular" hint="Shows a 'Popular' tag" />
          </div>
        </div>
      )}
      {tab === 'prices' && (
        <div className="space-y-5">
          <div className="grid sm:grid-cols-2 gap-4">
            <Field label="Base price (Rs)" required error={errors?.base_price} hint="Used when no area/channel price is set"><Input type="number" min="0" step="0.01" value={p.base_price} onChange={(e) => set('base_price', e.target.value)} /></Field>
            <Field label="GST rate (%)" hint="Leave empty to use cafe default"><Input type="number" min="0" value={p.tax_rate} onChange={(e) => set('tax_rate', e.target.value)} /></Field>
          </div>
          <div><h4 className="font-medium text-sm mb-2">Dine-in price by dining area</h4>
            {areas.length === 0 ? <p className="text-sm text-slate-500">Create dining areas first.</p> : (
              <div className="grid sm:grid-cols-3 gap-3">{areas.map((a) => <Field key={a.id} label={a.name}><Input type="number" min="0" placeholder={`Base ${p.base_price || ''}`} value={areaPrice(a.id)} onChange={(e) => setAreaPrice(a.id, e.target.value)} /></Field>)}</div>)}
          </div>
          <div><h4 className="font-medium text-sm mb-2">Price by order channel</h4>
            <div className="grid sm:grid-cols-3 gap-3">{[['takeaway', 'Takeaway'], ['delivery', 'Own delivery'], ['external', 'Swiggy / Zomato']].map(([c, l]) => <Field key={c} label={l}><Input type="number" min="0" placeholder={`Base ${p.base_price || ''}`} value={chPrice(c)} onChange={(e) => setChPrice(c, e.target.value)} /></Field>)}</div>
            <p className="text-xs text-slate-500 mt-2">Online/delivery orders never use AC/Non-AC prices; they use these channel prices (or the base price).</p>
          </div>
        </div>
      )}
      {tab === 'options' && (
        <div className="space-y-6">
          <div><h4 className="font-medium text-sm mb-1">Variants (sizes)</h4><p className="text-xs text-slate-500 mb-2">Price change is added to the product price, e.g. Large +120.</p>
            {listEditor('variants', [{ k: 'name', label: 'Name e.g. Large' }, { k: 'price_delta', label: '+/- price', type: 'number', cls: 'w-28' }, { k: 'is_default', label: 'Default', type: 'toggle' }, { k: 'is_available', label: 'Available', type: 'toggle' }], { name: '', price_delta: 0, is_default: p.variants.length === 0, is_available: true })}</div>
          <div><h4 className="font-medium text-sm mb-2">Add-ons</h4>
            {listEditor('addons', [{ k: 'name', label: 'Name e.g. Extra cheese' }, { k: 'price', label: 'Price', type: 'number', cls: 'w-28' }, { k: 'is_available', label: 'Available', type: 'toggle' }], { name: '', price: 0, is_available: true })}</div>
        </div>
      )}
      {tab === 'images' && (!p.id ? <p className="text-sm text-slate-500">Save the product first, then add images.</p> : (
        <div>
          <label className="flex flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed border-slate-300 p-6 cursor-pointer hover:border-brand-500">
            <ImagePlus className="h-8 w-8 text-slate-400" /><span className="text-sm">Click to upload JPG/PNG/WEBP (max 5 MB each, up to 8)</span>
            <input type="file" accept="image/jpeg,image/png,image/webp" multiple hidden onChange={(e) => upload([...e.target.files])} />
          </label>
          <div className="grid grid-cols-3 sm:grid-cols-4 gap-3 mt-4">
            {p.images.map((img) => (
              <div key={img.id} className="relative group">
                <img src={img.image} alt="" className={cx('h-28 w-full object-cover rounded-lg', img.is_primary && 'ring-2 ring-brand-600')} />
                {img.is_primary && <Badge tone="brand" className="absolute top-1 left-1">Main</Badge>}
                <div className="absolute bottom-1 right-1 flex gap-1">
                  {!img.is_primary && <button className="rounded bg-white/90 p-1" onClick={() => primary(img)} aria-label="Make main image"><Star className="h-4 w-4" /></button>}
                  <button className="rounded bg-white/90 p-1 text-red-600" onClick={() => removeImg(img)} aria-label="Delete image"><Trash2 className="h-4 w-4" /></button>
                </div>
              </div>))}
          </div>
        </div>
      ))}
    </Modal>
  )
}

export default function Menu() {
  const [tab, setTab] = useState('products')
  const [cat, setCat] = useState('')
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const q = useDebounced(search)
  const { data, error, reload } = useApi('/cafe/products/', { category: cat, search: q, page })
  const cats = useApi('/cafe/categories/', { _: tab })
  const areas = useApi('/cafe/areas/').data || []
  const [editing, setEditing] = useState(null)
  const toast = useToast()
  const confirmDlg = useConfirm()
  const toggle = async (p, field) => { try { await post(`/cafe/products/${p.id}/toggle/`, { field }); reload(true) } catch (e) { toast.error(e) } }
  const remove = async (p) => { try { await del(`/cafe/products/${p.id}/`); toast.success('Deleted'); reload(true) } catch (e) { toast.error(e) } }
  return (
    <div>
      <PageHeader title="Menu Management" subtitle="Categories, products, prices per dining area and channel, variants, add-ons and photos."
        actions={tab === 'products' && <Button icon={Plus} onClick={() => setEditing({})} disabled={!cats.data?.length}>Add product</Button>} />
      <Tabs value={tab} onChange={setTab} className="mb-4" tabs={[{ value: 'products', label: 'Products' }, { value: 'categories', label: 'Categories' }]} />
      {tab === 'categories' ? (
        <CrudPage title="Categories" endpoint="/cafe/categories/" createLabel="Add category" searchable={false} defaults={{ is_active: true, sort_order: 0 }}
          deleteMessage="Categories with products cannot be deleted. Hide them instead." onSaved={() => cats.reload(true)}
          columns={[{ key: 'name', label: 'Category', render: (r) => <span className="font-medium">{r.name}</span> }, { key: 'product_count', label: 'Products', align: 'right' },
            { key: 'sort_order', label: 'Order', align: 'right' }, { key: 'is_active', label: 'Visible', render: (r) => (r.is_active ? 'Yes' : 'Hidden') }]}
          fields={[{ name: 'name', label: 'Name', required: true, placeholder: 'Pizza' }, { name: 'sort_order', label: 'Display order', type: 'number' },
            { name: 'description', label: 'Description', type: 'textarea' }, { name: 'is_active', label: 'Visible', type: 'toggle' }]} />
      ) : (
        <Card padded={false}>
          {cats.data?.length === 0 && <div className="p-4"><p className="text-sm">Start by creating categories (e.g. Pizza, Beverages). <button className="text-brand-700 underline" onClick={() => setTab('categories')}>Create categories</button></p></div>}
          <div className="flex flex-wrap gap-3 p-4 border-b border-slate-100">
            <SearchBox value={search} onChange={(v) => { setSearch(v); setPage(1) }} placeholder="Search products" className="w-full sm:w-72" />
            <Select value={cat} onChange={(e) => { setCat(e.target.value); setPage(1) }} placeholder="All categories" options={(cats.data || []).map((c) => ({ value: c.id, label: c.name }))} className="w-full sm:w-52" />
          </div>
          <div className="p-2 sm:p-4">
            {error ? <ErrorBox error={error} /> : !data ? <Spinner /> : (
              <DataTable rows={data.results} onRowClick={(r) => setEditing(r)} empty="No products yet." columns={[
                { key: 'name', label: 'Product', render: (r) => <div className="flex items-center gap-3">
                  {r.images[0] ? <img src={r.images[0].image} alt="" className="h-10 w-10 rounded object-cover" /> : <div className="h-10 w-10 rounded bg-slate-100" />}
                  <div><p className="font-medium flex items-center gap-1.5"><FoodTypeDot type={r.food_type} />{r.name}</p>
                    <p className="text-xs text-slate-500">{r.variants.length ? `${r.variants.length} variants` : ''}{r.addons.length ? ` · ${r.addons.length} add-ons` : ''}{r.area_prices.length ? ` · ${r.area_prices.length} area prices` : ''}</p></div></div> },
                { key: 'category_name', label: 'Category' },
                { key: 'base_price', label: 'Price', align: 'right', render: (r) => inr(r.base_price) },
                { key: 'flags', label: '', sort: false, render: (r) => <div className="flex gap-1">{r.is_featured && <Badge tone="purple">Featured</Badge>}{r.is_popular && <Badge tone="orange">Popular</Badge>}</div> },
                { key: 'is_available', label: 'Available', render: (r) => <span onClick={(e) => e.stopPropagation()}><Toggle checked={r.is_available} onChange={() => toggle(r, 'is_available')} /></span> },
                { key: 'in_stock', label: 'In stock', render: (r) => <span onClick={(e) => e.stopPropagation()}><Toggle checked={r.in_stock} onChange={() => toggle(r, 'in_stock')} /></span> },
                { key: 'x', label: '', sort: false, render: (r) => <span onClick={(e) => e.stopPropagation()}><Button size="icon" variant="ghost" icon={Trash2} aria-label="Delete" className="text-red-600"
                  onClick={async () => { if (await confirmDlg({ title: `Delete ${r.name}?`, message: 'Old bills keep their own copy of this item.', confirmText: 'Delete' })) remove(r) }} /></span> },
              ]} />)}
            {data && <Pagination page={page} count={data.count} onChange={setPage} />}
          </div>
        </Card>
      )}
      {editing && <ProductEditor product={editing.id ? editing : { category: cat || cats.data?.[0]?.id || '' }} cats={cats.data || []} areas={areas} onClose={() => setEditing(null)} onSaved={() => reload(true)} />}
    </div>
  )
}

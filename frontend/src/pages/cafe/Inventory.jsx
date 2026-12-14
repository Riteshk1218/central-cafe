import { AlertTriangle, Plus, SlidersHorizontal, Trash2 } from 'lucide-react'
import { useState } from 'react'
import CrudPage from '../../components/CrudPage'
import { Badge, Button, Card, DataTable, ErrorBox, Field, Input, Modal, Select, Spinner, Tabs, useToast } from '../../components/ui'
import { del, post } from '../../lib/api'
import { dt, inr, label, num, today } from '../../lib/format'
import { useApi } from '../../lib/hooks'

const UNITS = [['kg', 'Kilogram'], ['g', 'Gram'], ['l', 'Litre'], ['ml', 'Millilitre'], ['pcs', 'Pieces'], ['pack', 'Pack'], ['dozen', 'Dozen']]
  .map(([value, l]) => ({ value, label: l }))

function AdjustDialog({ ingredient, onClose, onDone }) {
  const toast = useToast()
  const [form, setForm] = useState({ kind: 'wastage', quantity: '', reason: '' })
  const [busy, setBusy] = useState(false)
  const save = async () => {
    setBusy(true)
    try {
      await post(`/cafe/ingredients/${ingredient.id}/adjust/`, form)
      toast.success('Stock updated'); onDone(); onClose()
    } catch (e) { toast.error(e) } finally { setBusy(false) }
  }
  return (
    <Modal open={!!ingredient} onClose={onClose} title={`Adjust stock · ${ingredient?.name}`} size="sm"
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={busy} onClick={save}>Save</Button></>}>
      {ingredient && <div className="space-y-4">
        <p className="text-sm text-slate-600">Current stock: <b>{num(ingredient.stock_quantity)} {ingredient.unit}</b></p>
        <Field label="Type"><Select value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })}
          options={[{ value: 'wastage', label: 'Wastage (spoiled, spilled, expired)' }, { value: 'adjustment', label: 'Stock count correction' }]} /></Field>
        <Field label={`Quantity (${ingredient.unit})`} hint={form.kind === 'wastage' ? 'Amount wasted. It will be removed from stock.' : 'Positive adds stock, negative removes it.'}>
          <Input type="number" step="0.001" value={form.quantity} onChange={(e) => setForm({ ...form, quantity: e.target.value })} required /></Field>
        <Field label="Reason" required><Input value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} placeholder="e.g. Milk expired" /></Field>
      </div>}
    </Modal>
  )
}

function Ingredients({ suppliers }) {
  const [adjusting, setAdjusting] = useState(null)
  const [key, setKey] = useState(0)
  return (
    <>
      <CrudPage key={key} title="Ingredients" subtitle="Raw materials. Stock goes down automatically when orders using them are completed (if recipes are set)."
        endpoint="/cafe/ingredients/" createLabel="Add ingredient" defaults={{ unit: 'kg', is_active: true, low_stock_threshold: 1, cost_per_unit: 0 }}
        deleteMessage="Ingredients used in recipes or purchases are deactivated instead of deleted."
        filters={[{ name: 'low', label: 'All stock levels', options: [{ value: '1', label: 'Low stock only' }] }]}
        rowActions={(r) => <Button size="sm" variant="ghost" icon={SlidersHorizontal} onClick={() => setAdjusting(r)}>Adjust</Button>}
        columns={[
          { key: 'name', label: 'Ingredient', render: (r) => <span className="font-medium flex items-center gap-2">{r.name}{!r.is_active && <Badge>Inactive</Badge>}</span> },
          { key: 'stock_quantity', label: 'In stock', align: 'right', render: (r) => <span className={r.is_low ? 'text-red-700 font-semibold inline-flex items-center gap-1' : ''}>{r.is_low && <AlertTriangle className="h-4 w-4" aria-label="Low stock" />}{num(r.stock_quantity)} {r.unit}</span> },
          { key: 'low_stock_threshold', label: 'Alert below', align: 'right', render: (r) => `${num(r.low_stock_threshold)} ${r.unit}` },
          { key: 'cost_per_unit', label: 'Cost / unit', align: 'right', render: (r) => inr(r.cost_per_unit) },
          { key: 'stock_value', label: 'Value', align: 'right', render: (r) => inr(r.stock_value) },
          { key: 'supplier_name', label: 'Supplier' },
        ]}
        fields={[
          { name: 'name', label: 'Name', required: true }, { name: 'unit', label: 'Unit', type: 'select', options: UNITS, required: true },
          { name: 'low_stock_threshold', label: 'Low-stock alert level', type: 'number', step: '0.001', min: '0' },
          { name: 'cost_per_unit', label: 'Cost per unit (₹)', type: 'number', step: '0.01', min: '0' },
          { name: 'default_supplier', label: 'Usual supplier', type: 'select', options: suppliers },
          { name: 'is_active', label: 'Active', type: 'toggle' },
        ]} />
      <AdjustDialog ingredient={adjusting} onClose={() => setAdjusting(null)} onDone={() => setKey((k) => k + 1)} />
    </>
  )
}

function Recipes() {
  const toast = useToast()
  const products = useApi('/cafe/products/', { all: 1 })
  const ingredients = useApi('/cafe/ingredients/', { page_size: 500, is_active: true })
  const [product, setProduct] = useState('')
  const recipe = useApi(product ? '/cafe/recipes/' : null, { product }, { enabled: !!product })
  const [line, setLine] = useState({ ingredient: '', quantity: '', variant: '' })
  const prod = (products.data || []).find((p) => String(p.id) === String(product))
  const add = async () => {
    try {
      await post('/cafe/recipes/', { product: Number(product), ingredient: Number(line.ingredient), quantity: line.quantity, variant: line.variant ? Number(line.variant) : null })
      setLine({ ingredient: '', quantity: '', variant: '' }); recipe.reload(true); toast.success('Added to recipe')
    } catch (e) { toast.error(e) }
  }
  const remove = async (id) => { try { await del(`/cafe/recipes/${id}/`); recipe.reload(true) } catch (e) { toast.error(e) } }
  const ingOptions = (ingredients.data?.results || []).map((i) => ({ value: i.id, label: `${i.name} (${i.unit})` }))
  return (
    <Card title="Recipes" subtitle="How much of each ingredient one portion uses. Stock is deducted per portion sold.">
      <Field label="Menu item" className="max-w-md mb-4">
        <Select value={product} onChange={(e) => setProduct(e.target.value)} placeholder="Choose a menu item..."
          options={(products.data || []).map((p) => ({ value: p.id, label: p.name }))} />
      </Field>
      {product && (recipe.error ? <ErrorBox error={recipe.error} /> : !recipe.data ? <Spinner /> : <>
        <DataTable rows={recipe.data} empty="No ingredients yet. Add the first one below." columns={[
          { key: 'ingredient_name', label: 'Ingredient' }, { key: 'variant_name', label: 'Only for size', render: (r) => r.variant_name || 'All sizes' },
          { key: 'quantity', label: 'Per portion', align: 'right', render: (r) => `${num(r.quantity)} ${r.unit}` },
          { key: '_x', label: '', sort: false, align: 'right', render: (r) => <Button size="icon" variant="ghost" icon={Trash2} aria-label="Remove" className="text-red-600" onClick={() => remove(r.id)} /> }]} />
        <div className="mt-4 grid sm:grid-cols-4 gap-3 items-end">
          <Field label="Ingredient"><Select value={line.ingredient} onChange={(e) => setLine({ ...line, ingredient: e.target.value })} options={ingOptions} /></Field>
          <Field label="Quantity per portion"><Input type="number" step="0.001" min="0.001" value={line.quantity} onChange={(e) => setLine({ ...line, quantity: e.target.value })} /></Field>
          {prod?.variants?.length ? <Field label="Size (optional)"><Select value={line.variant} onChange={(e) => setLine({ ...line, variant: e.target.value })} placeholder="All sizes" options={prod.variants.map((v) => ({ value: v.id, label: v.name }))} /></Field> : <div />}
          <Button icon={Plus} onClick={add} disabled={!line.ingredient || !line.quantity}>Add</Button>
        </div>
      </>)}
    </Card>
  )
}

export default function Inventory() {
  const [tab, setTab] = useState('ingredients')
  const sup = useApi('/cafe/suppliers/', { page_size: 200 })
  const ings = useApi('/cafe/ingredients/', { page_size: 500 })
  const suppliers = (sup.data?.results || []).map((s) => ({ value: s.id, label: s.name }))
  const ingOptions = (ings.data?.results || []).map((i) => ({ value: i.id, label: `${i.name} (${i.unit})` }))
  return (
    <div>
      <Tabs value={tab} onChange={(t) => { setTab(t); ings.reload(true) }} className="mb-4" tabs={[
        { value: 'ingredients', label: 'Ingredients' }, { value: 'purchases', label: 'Purchases' },
        { value: 'movements', label: 'Stock history' }, { value: 'recipes', label: 'Recipes' }]} />
      {tab === 'ingredients' && <Ingredients suppliers={suppliers} />}
      {tab === 'purchases' && (
        <CrudPage title="Purchases" subtitle="Recording a purchase adds the quantity to stock and updates the ingredient's cost."
          endpoint="/cafe/purchases/" createLabel="Record purchase" canEdit={false} canDelete={false} searchable={false}
          defaults={{ purchase_date: today() }}
          filters={[{ name: 'ingredient', label: 'All ingredients', options: ingOptions }, { name: 'supplier', label: 'All suppliers', options: suppliers }]}
          columns={[
            { key: 'purchase_date', label: 'Date' }, { key: 'ingredient_name', label: 'Ingredient' }, { key: 'supplier_name', label: 'Supplier' },
            { key: 'quantity', label: 'Qty', align: 'right', render: (r) => num(r.quantity) },
            { key: 'unit_cost', label: 'Unit cost', align: 'right', render: (r) => inr(r.unit_cost) },
            { key: 'total_cost', label: 'Total', align: 'right', render: (r) => <b>{inr(r.total_cost)}</b> },
            { key: 'invoice_number', label: 'Bill no.' }]}
          fields={[
            { name: 'ingredient', label: 'Ingredient', type: 'select', options: ingOptions, required: true },
            { name: 'supplier', label: 'Supplier', type: 'select', options: suppliers },
            { name: 'quantity', label: 'Quantity', type: 'number', step: '0.001', min: '0.001', required: true },
            { name: 'unit_cost', label: 'Cost per unit (₹)', type: 'number', step: '0.01', min: '0', required: true },
            { name: 'purchase_date', label: 'Date', type: 'date', required: true },
            { name: 'invoice_number', label: 'Supplier bill number' },
            { name: 'notes', label: 'Notes', type: 'textarea' }]} />
      )}
      {tab === 'movements' && (
        <CrudPage title="Stock history" subtitle="Every change to stock: purchases, usage from orders, wastage and corrections."
          endpoint="/cafe/stock-movements/" canCreate={false} canEdit={false} canDelete={false} searchable={false}
          filters={[{ name: 'ingredient', label: 'All ingredients', options: ingOptions },
            { name: 'kind', label: 'All types', options: ['purchase', 'usage', 'wastage', 'adjustment'].map((k) => ({ value: k, label: label(k) })) }]}
          columns={[
            { key: 'created_at', label: 'When', render: (r) => dt(r.created_at) }, { key: 'ingredient_name', label: 'Ingredient' },
            { key: 'kind', label: 'Type', render: (r) => <Badge tone={r.kind === 'purchase' ? 'green' : r.kind === 'wastage' ? 'red' : r.kind === 'usage' ? 'blue' : 'yellow'}>{label(r.kind)}</Badge> },
            { key: 'quantity', label: 'Change', align: 'right', render: (r) => `${Number(r.quantity) > 0 ? '+' : ''}${num(r.quantity)} ${r.unit}` },
            { key: 'balance_after', label: 'Balance', align: 'right', render: (r) => `${num(r.balance_after)} ${r.unit}` },
            { key: 'reason', label: 'Reason' }]} />
      )}
      {tab === 'recipes' && <Recipes />}
    </div>
  )
}

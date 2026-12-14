import { Check, Pencil, Plus, X } from 'lucide-react'
import { useState } from 'react'
import { Badge, Button, Card, ErrorBox, Field, Input, Modal, PageHeader, Spinner, Textarea, Toggle, useToast } from '../../components/ui'
import { api } from '../../lib/api'
import { inr } from '../../lib/format'
import { useApi } from '../../lib/hooks'

const FEATURES = [
  ['max_dining_areas', 'Dining areas', 'limit'], ['max_tables', 'Tables', 'limit'], ['max_products', 'Menu products', 'limit'],
  ['max_employees', 'Employees', 'limit'], ['max_offers', 'Active offers', 'limit'], ['coupons', 'Coupon codes'],
  ['advanced_discounts', 'Advanced discounts'], ['inventory', 'Inventory management'], ['reports', 'Reports & analytics'],
  ['customer_website', 'Customer website'], ['qr_ordering', 'QR ordering'], ['kitchen_display', 'Kitchen display'],
  ['multi_branch', 'Multi-branch'], ['delivery_integrations', 'Delivery platforms'],
]

export default function Plans() {
  const { data, error, reload } = useApi('/admin/plans/')
  const toast = useToast()
  const [edit, setEdit] = useState(null)
  const [busy, setBusy] = useState(false)
  const open = (p) => setEdit(p ? { ...p, features_input: { ...p.features } } : {
    code: '', name: '', description: '', price_monthly: 0, price_yearly: '', is_active: true, is_public: true, is_custom_pricing: false, sort_order: 10, trial_days: 14,
    features_input: Object.fromEntries(FEATURES.map(([k, , t]) => [k, t === 'limit' ? 0 : false])) })
  const save = async () => {
    setBusy(true)
    try {
      const body = { ...edit, price_yearly: edit.price_yearly === '' ? null : edit.price_yearly }
      delete body.features
      await api(edit.id ? `/admin/plans/${edit.id}/` : '/admin/plans/', { method: edit.id ? 'PATCH' : 'POST', body })
      toast.success('Plan saved. Cafes on this plan get the new features immediately.')
      setEdit(null); reload(true)
    } catch (e) { toast.error(e) } finally { setBusy(false) }
  }
  const setF = (k, v) => setEdit((e) => ({ ...e, features_input: { ...e.features_input, [k]: v } }))
  if (error) return <ErrorBox error={error} />
  if (!data) return <Spinner />
  return (
    <div>
      <PageHeader title="Plans & features" subtitle="Prices and limits are read by the backend entitlement system. Changing a plan never deletes cafe data." actions={<Button icon={Plus} onClick={() => open(null)}>New plan</Button>} />
      <div className="grid md:grid-cols-2 xl:grid-cols-4 gap-4">
        {data.map((p) => (
          <Card key={p.id} className={!p.is_active ? 'opacity-60' : ''}>
            <div className="flex items-start justify-between">
              <div><h3 className="font-semibold text-lg">{p.name}</h3><p className="text-xs text-slate-500">{p.code} · {p.cafe_count} cafes</p></div>
              <Button size="icon" variant="ghost" icon={Pencil} aria-label={`Edit ${p.name}`} onClick={() => open(p)} />
            </div>
            <p className="text-3xl font-bold mt-2">{p.is_custom_pricing ? 'Custom' : inr(p.price_monthly, { whole: true })}<span className="text-sm font-normal text-slate-500">{!p.is_custom_pricing && '/month'}</span></p>
            {p.price_yearly && <p className="text-xs text-slate-500">{inr(p.price_yearly, { whole: true })} / year</p>}
            <p className="text-sm text-slate-600 mt-2">{p.description}</p>
            <div className="flex gap-1 mt-2">{!p.is_active && <Badge tone="red">Inactive</Badge>}{!p.is_public && <Badge>Hidden</Badge>}</div>
            <ul className="mt-4 space-y-1.5 text-sm">
              {FEATURES.map(([k, l, t]) => (
                <li key={k} className="flex items-center justify-between gap-2">
                  <span className="text-slate-600">{l}</span>
                  {t === 'limit' ? <span className="font-medium">{p.features[k] ?? 'Unlimited'}</span>
                    : p.features[k] ? <Check className="h-4 w-4 text-green-600" aria-label="Included" /> : <X className="h-4 w-4 text-slate-300" aria-label="Not included" />}
                </li>
              ))}
            </ul>
          </Card>
        ))}
      </div>
      <Modal open={!!edit} onClose={() => setEdit(null)} title={edit?.id ? `Edit ${edit.name}` : 'New plan'} size="lg"
        footer={<><Button variant="secondary" onClick={() => setEdit(null)}>Cancel</Button><Button loading={busy} onClick={save}>Save plan</Button></>}>
        {edit && (
          <div className="space-y-5">
            <div className="grid sm:grid-cols-3 gap-4">
              <Field label="Name"><Input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></Field>
              <Field label="Code" hint="Internal id, e.g. pro"><Input value={edit.code} disabled={!!edit.id} onChange={(e) => setEdit({ ...edit, code: e.target.value })} /></Field>
              <Field label="Sort order"><Input type="number" value={edit.sort_order} onChange={(e) => setEdit({ ...edit, sort_order: e.target.value })} /></Field>
              <Field label="Monthly price (Rs)"><Input type="number" value={edit.price_monthly} onChange={(e) => setEdit({ ...edit, price_monthly: e.target.value })} /></Field>
              <Field label="Yearly price (Rs)" hint="Optional"><Input type="number" value={edit.price_yearly ?? ''} onChange={(e) => setEdit({ ...edit, price_yearly: e.target.value })} /></Field>
              <Field label="Trial days"><Input type="number" value={edit.trial_days} onChange={(e) => setEdit({ ...edit, trial_days: e.target.value })} /></Field>
            </div>
            <Field label="Description"><Textarea value={edit.description} onChange={(e) => setEdit({ ...edit, description: e.target.value })} /></Field>
            <div className="grid sm:grid-cols-3 gap-4">
              <Toggle checked={edit.is_active} onChange={(v) => setEdit({ ...edit, is_active: v })} label="Active" />
              <Toggle checked={edit.is_public} onChange={(v) => setEdit({ ...edit, is_public: v })} label="Shown to cafes" />
              <Toggle checked={edit.is_custom_pricing} onChange={(v) => setEdit({ ...edit, is_custom_pricing: v })} label="Custom pricing" />
            </div>
            <div>
              <h4 className="font-medium mb-2">Limits <span className="text-xs text-slate-500 font-normal">(empty = unlimited)</span></h4>
              <div className="grid sm:grid-cols-3 gap-3">
                {FEATURES.filter((f) => f[2] === 'limit').map(([k, l]) => (
                  <Field key={k} label={l}><Input type="number" min="0" value={edit.features_input[k] ?? ''} onChange={(e) => setF(k, e.target.value === '' ? null : Number(e.target.value))} placeholder="Unlimited" /></Field>
                ))}
              </div>
            </div>
            <div>
              <h4 className="font-medium mb-2">Features</h4>
              <div className="grid sm:grid-cols-2 gap-3">
                {FEATURES.filter((f) => f[2] !== 'limit').map(([k, l]) => <Toggle key={k} checked={!!edit.features_input[k]} onChange={(v) => setF(k, v)} label={l} />)}
              </div>
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}

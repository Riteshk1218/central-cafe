// Config-driven list + create/edit dialog used for the many simple screens
// (suppliers, expenses, customers, categories, announcements...). Keeps forms consistent.
import { Pencil, Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { api, del } from '../lib/api'
import { useApi, useDebounced } from '../lib/hooks'
import { Button, Card, DataTable, ErrorBox, Field, Input, Modal, PageHeader, Pagination, SearchBox, Select, Spinner,
  Textarea, Toggle, useConfirm, useToast } from './ui'

export function FormFields({ fields, values, setValues, errors }) {
  const set = (k, v) => setValues((x) => ({ ...x, [k]: v }))
  return (
    <div className="grid sm:grid-cols-2 gap-4">
      {fields.map((f) => {
        if (f.hidden?.(values)) return null
        const val = values[f.name] ?? ''
        const err = errors?.[f.name]
        const span = f.full || f.type === 'textarea' ? 'sm:col-span-2' : ''
        if (f.type === 'toggle') return <div key={f.name} className={span}><Toggle checked={!!values[f.name]} onChange={(v) => set(f.name, v)} label={f.label} hint={f.hint} /></div>
        let input
        if (f.type === 'select') input = <Select value={val ?? ''} onChange={(e) => set(f.name, e.target.value)} options={typeof f.options === 'function' ? f.options(values) : f.options} placeholder={f.placeholder ?? 'Select...'} required={f.required} />
        else if (f.type === 'textarea') input = <Textarea value={val} onChange={(e) => set(f.name, e.target.value)} required={f.required} placeholder={f.placeholder} />
        else if (f.type === 'file') input = (
          <div className="flex items-center gap-3">
            <Input type="file" accept={f.accept} onChange={(e) => set(f.name, e.target.files[0])} className="py-1.5" />
            {values[f.name] instanceof File && f.accept?.includes('image') && <img src={URL.createObjectURL(values[f.name])} alt="Preview" className="h-12 w-12 rounded object-cover" />}
          </div>)
        else input = <Input type={f.type || 'text'} step={f.step} min={f.min} value={val} onChange={(e) => set(f.name, e.target.value)} required={f.required} placeholder={f.placeholder} />
        return <Field key={f.name} label={f.label} hint={f.hint} error={err} required={f.required} className={span}>{input}</Field>
      })}
    </div>
  )
}

export function toPayload(fields, values) {
  const hasFile = fields.some((f) => f.type === 'file' && values[f.name] instanceof File)
  const out = {}
  fields.forEach((f) => {
    let v = values[f.name]
    if (f.type === 'file') { if (v instanceof File) out[f.name] = v; return }
    if (f.readOnlyOnEdit && values.id) return
    if ((f.type === 'number' || f.type === 'select') && v === '') v = null
    if (f.type === 'toggle') v = !!v
    if (v === undefined) return
    out[f.name] = v
  })
  if (!hasFile) return out
  const fd = new FormData()
  Object.entries(out).forEach(([k, v]) => { if (v !== null && v !== undefined) fd.append(k, v) })
  return fd
}

export default function CrudPage({ title, subtitle, endpoint, columns, fields, defaults = {}, searchable = true, filters,
  canCreate = true, canEdit = true, canDelete = true, createLabel = 'Add', extraActions, rowActions, deleteMessage, emptyText,
  params: extraParams, headerActions, toEdit = (r) => r, modalSize = 'md', onSaved }) {
  const toast = useToast()
  const confirm = useConfirm()
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const [filterValues, setFilterValues] = useState({})
  const q = useDebounced(search)
  const { data, error, loading, reload } = useApi(endpoint, { search: q || undefined, page, ...filterValues, ...extraParams })
  const [editing, setEditing] = useState(null)
  const [errors, setErrors] = useState(null)
  const [busy, setBusy] = useState(false)
  const rows = Array.isArray(data) ? data : data?.results
  const save = async () => {
    setBusy(true); setErrors(null)
    try {
      const body = toPayload(fields, editing)
      const saved = editing.id ? await api(`${endpoint}${editing.id}/`, { method: 'PATCH', body }) : await api(endpoint, { method: 'POST', body })
      toast.success(editing.id ? 'Saved' : 'Created')
      setEditing(null)
      reload(true)
      onSaved?.(saved)
    } catch (e) {
      setErrors(e.errors)
      toast.error(e)
    } finally { setBusy(false) }
  }
  const remove = async (r) => {
    if (!(await confirm({ title: 'Delete?', message: deleteMessage || 'This cannot be undone.', confirmText: 'Delete' }))) return
    try { await del(`${endpoint}${r.id}/`); toast.success('Deleted'); reload(true) } catch (e) { toast.error(e) }
  }
  const cols = [...columns]
  if (canEdit || canDelete || rowActions) cols.push({ key: '_actions', label: '', sort: false, align: 'right', render: (r) => (
    <div className="flex justify-end gap-1" onClick={(e) => e.stopPropagation()}>
      {rowActions?.(r, reload)}
      {canEdit && <Button size="icon" variant="ghost" icon={Pencil} aria-label="Edit" onClick={() => { setErrors(null); setEditing({ ...toEdit(r) }) }} />}
      {canDelete && <Button size="icon" variant="ghost" icon={Trash2} aria-label="Delete" onClick={() => remove(r)} className="text-red-600" />}
    </div>) })
  return (
    <div>
      <PageHeader title={title} subtitle={subtitle} actions={<>
        {headerActions}
        {canCreate && <Button icon={Plus} onClick={() => { setErrors(null); setEditing({ ...defaults }) }}>{createLabel}</Button>}
      </>} />
      {extraActions}
      <Card padded={false}>
        {(searchable || filters) && (
          <div className="flex flex-wrap gap-3 p-4 border-b border-slate-100">
            {searchable && <SearchBox value={search} onChange={(v) => { setSearch(v); setPage(1) }} className="w-full sm:w-72" />}
            {filters?.map((f) => (
              <Select key={f.name} value={filterValues[f.name] || ''} onChange={(e) => { setFilterValues({ ...filterValues, [f.name]: e.target.value }); setPage(1) }}
                options={f.options} placeholder={f.label} className="w-full sm:w-48" aria-label={f.label} />
            ))}
          </div>
        )}
        <div className="p-2 sm:p-4">
          {error ? <ErrorBox error={error} onRetry={reload} /> : loading && !data ? <Spinner /> :
            <DataTable columns={cols} rows={rows} empty={emptyText || `No ${title.toLowerCase()} yet.`} onRowClick={canEdit ? (r) => { setErrors(null); setEditing({ ...toEdit(r) }) } : undefined} />}
          {data?.count !== undefined && <Pagination page={page} count={data.count} onChange={setPage} />}
        </div>
      </Card>
      <Modal open={!!editing} onClose={() => setEditing(null)} title={editing?.id ? `Edit` : createLabel} size={modalSize}
        footer={<><Button variant="secondary" onClick={() => setEditing(null)}>Cancel</Button><Button loading={busy} onClick={save}>Save</Button></>}>
        {editing && <form onSubmit={(e) => { e.preventDefault(); save() }}><FormFields fields={fields} values={editing} setValues={setEditing} errors={errors} /><button type="submit" hidden /></form>}
      </Modal>
    </div>
  )
}

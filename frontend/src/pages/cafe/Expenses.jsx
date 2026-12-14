import { Paperclip } from 'lucide-react'
import { useState } from 'react'
import CrudPage from '../../components/CrudPage'
import { Button, Card, Field, Input, Modal, Tabs, useToast } from '../../components/ui'
import { post } from '../../lib/api'
import { d, inr, today } from '../../lib/format'
import { useApi } from '../../lib/hooks'

const METHODS = [{ value: 'cash', label: 'Cash' }, { value: 'upi', label: 'UPI' }, { value: 'card', label: 'Card' }, { value: 'bank', label: 'Bank transfer' }]

export default function Expenses() {
  const [tab, setTab] = useState('expenses')
  const cats = useApi('/cafe/expense-categories/')
  const [newCat, setNewCat] = useState(null)
  const toast = useToast()
  const catOptions = (cats.data || []).map((c) => ({ value: c.id, label: c.name }))
  const addCat = async () => {
    try { await post('/cafe/expense-categories/', { name: newCat }); setNewCat(null); cats.reload(true); toast.success('Category added') } catch (e) { toast.error(e) }
  }
  return (
    <div>
      <Tabs value={tab} onChange={setTab} className="mb-4" tabs={[{ value: 'expenses', label: 'Expenses' }, { value: 'categories', label: 'Categories' }]} />
      {tab === 'expenses' ? (
        <CrudPage title="Expenses" subtitle="Rent, salaries, utilities and other running costs. Used in profit estimates."
          endpoint="/cafe/expenses/" createLabel="Add expense" defaults={{ date: today(), payment_method: 'cash' }}
          filters={[{ name: 'category', label: 'All categories', options: catOptions }, { name: 'payment_method', label: 'All methods', options: METHODS }]}
          headerActions={<Button variant="secondary" onClick={() => setNewCat('')}>New category</Button>}
          toEdit={(r) => ({ ...r, receipt: undefined, receipt_url: r.receipt })}
          columns={[
            { key: 'date', label: 'Date', render: (r) => d(r.date) },
            { key: 'category_name', label: 'Category' },
            { key: 'description', label: 'Description' },
            { key: 'payment_method', label: 'Paid by', render: (r) => METHODS.find((m) => m.value === r.payment_method)?.label || r.payment_method },
            { key: 'amount', label: 'Amount', align: 'right', render: (r) => <span className="font-medium">{inr(r.amount)}</span> },
            { key: 'receipt', label: 'Receipt', sort: false, render: (r) => r.receipt ? <a href={r.receipt} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()} className="text-brand-700 inline-flex items-center gap-1"><Paperclip className="h-4 w-4" />View</a> : '-' },
          ]}
          fields={[
            { name: 'category', label: 'Category', type: 'select', required: true, options: catOptions },
            { name: 'amount', label: 'Amount (₹)', type: 'number', step: '0.01', min: '0.01', required: true },
            { name: 'date', label: 'Date', type: 'date', required: true },
            { name: 'payment_method', label: 'Paid by', type: 'select', options: METHODS },
            { name: 'description', label: 'Description', type: 'textarea' },
            { name: 'receipt', label: 'Receipt (image or PDF, optional)', type: 'file', accept: 'image/*,application/pdf', full: true },
          ]} />
      ) : (
        <CrudPage title="Expense categories" endpoint="/cafe/expense-categories/" createLabel="Add category" searchable={false}
          deleteMessage="Categories that already have expenses cannot be deleted."
          columns={[{ key: 'name', label: 'Name' }]} fields={[{ name: 'name', label: 'Name', required: true, full: true }]}
          onSaved={() => cats.reload(true)} />
      )}
      <Modal open={newCat !== null} onClose={() => setNewCat(null)} title="New expense category" size="sm"
        footer={<><Button variant="secondary" onClick={() => setNewCat(null)}>Cancel</Button><Button onClick={addCat} disabled={!newCat?.trim()}>Add</Button></>}>
        <Field label="Name"><Input value={newCat || ''} onChange={(e) => setNewCat(e.target.value)} placeholder="e.g. Maintenance" /></Field>
      </Modal>
      <Card className="mt-4"><p className="text-sm text-slate-500">Tip: expenses are entered manually. Ingredient purchases are tracked separately under Inventory and are counted in reports as ingredient cost.</p></Card>
    </div>
  )
}

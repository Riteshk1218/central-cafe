import { useState } from 'react'
import { Card, DataTable, ErrorBox, PageHeader, SearchBox, Spinner } from '../../components/ui'
import { dt } from '../../lib/format'
import { useApi, useDebounced } from '../../lib/hooks'

export default function Activity() {
  const [q, setQ] = useState('')
  const action = useDebounced(q)
  const { data, error } = useApi('/admin/activity/', { action })
  return (
    <div>
      <PageHeader title="Activity log" subtitle="Audit trail of important actions across the platform (latest 200)." />
      <Card padded={false}>
        <div className="p-4 border-b border-slate-100"><SearchBox value={q} onChange={setQ} placeholder="Filter by action, e.g. payment" className="sm:w-80" /></div>
        <div className="p-2 sm:p-4">{error ? <ErrorBox error={error} /> : !data ? <Spinner /> : <DataTable rows={data} columns={[
          { key: 'at', label: 'When', render: (r) => dt(r.at) }, { key: 'action', label: 'Action', render: (r) => <code className="text-xs">{r.action}</code> },
          { key: 'message', label: 'Details' }, { key: 'cafe', label: 'Cafe' }, { key: 'user', label: 'User' }, { key: 'ip', label: 'IP' }]} />}</div>
      </Card>
    </div>
  )
}

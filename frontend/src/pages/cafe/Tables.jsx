import { Layers, Printer, QrCode, RefreshCw } from 'lucide-react'
import { useState } from 'react'
import CrudPage, { FormFields } from '../../components/CrudPage'
import { Alert, Button, Modal, StatusBadge, useConfirm, useToast } from '../../components/ui'
import { api, post } from '../../lib/api'
import { useApi } from '../../lib/hooks'
import { STATUS } from './FloorMap'

// QR links that point to "localhost" only open on this computer, never on a customer's phone.
function PhoneWarning({ qr }) {
  return (
    <Alert tone="warning">
      <p className="font-semibold">Phones can't open this QR code yet</p>
      <p className="mt-1">It points to <b>localhost</b>, which on a phone means the phone itself. To make it work while testing on your Wi-Fi:</p>
      <ol className="list-decimal pl-5 mt-1 space-y-0.5">
        <li>Open this panel using your computer's network address{qr.suggested_panel_url ? <>: <a className="underline font-medium" href={qr.suggested_panel_url}>{qr.suggested_panel_url}</a></> : ' (for example http://192.168.1.5:5173). Find it with ipconfig.'}</li>
        <li>Open the QR code again (or print again). It will use that address.</li>
        <li>Keep the phone on the same Wi-Fi. If it still won't open, allow Node.js through Windows Firewall (private networks).</li>
      </ol>
      <p className="mt-1">On a live website with your own domain, QR codes work everywhere automatically.</p>
    </Alert>
  )
}

export default function Tables() {
  const areas = useApi('/cafe/areas/').data || []
  const toast = useToast()
  const confirm = useConfirm()
  const [qr, setQr] = useState(null)
  const [bulk, setBulk] = useState(null)
  const [sheet, setSheet] = useState(null)
  const [key, setKey] = useState(0)
  const showQr = async (t) => { try { setQr(await api(`/cafe/tables/${t.id}/qr/`)) } catch (e) { toast.error(e) } }
  const regen = async (t) => {
    if (!(await confirm({ title: 'Generate a new QR code?', message: 'The old printed QR code for this table will stop working.', confirmText: 'Generate new' }))) return
    try { setQr({ ...(await post(`/cafe/tables/${t.id}/regenerate-qr/`)), id: t.id }) } catch (e) { toast.error(e) }
  }
  const printAll = async () => {
    try {
      const rows = (await api('/cafe/tables/')).filter((t) => t.is_active)
      const list = []
      for (const t of rows) list.push(await api(`/cafe/tables/${t.id}/qr/`))
      setSheet(list)
    } catch (e) { toast.error(e) }
  }
  const createBulk = async () => {
    try { const r = await post('/cafe/tables/bulk-create/', bulk); toast.success(`${r.length} tables added`); setBulk(null); setKey((k) => k + 1) } catch (e) { toast.error(e) }
  }
  return (
    <>
      <CrudPage key={key} title="Table Management" subtitle="Table numbers, seats and QR codes. Arrange positions on the Floor Map." endpoint="/cafe/tables/" createLabel="Add table"
        defaults={{ capacity: 4, shape: 'square', is_active: true }}
        filters={[{ name: 'area', label: 'All areas', options: areas.map((a) => ({ value: a.id, label: a.name })) }]}
        headerActions={<>
          <Button variant="secondary" icon={Layers} onClick={() => setBulk({ area: areas[0]?.id || '', count: 5, capacity: 4 })}>Quick add tables</Button>
          <Button variant="secondary" icon={Printer} onClick={printAll}>Print all QR codes</Button>
        </>}
        columns={[
          { key: 'number', label: 'Table', render: (r) => <span className="font-semibold">{r.number}</span> },
          { key: 'area_name', label: 'Dining area' },
          { key: 'capacity', label: 'Seats', align: 'right' },
          { key: 'shape', label: 'Shape' },
          { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} label={STATUS[r.status]?.label} /> },
          { key: 'waiter_name', label: 'Waiter' },
        ]}
        rowActions={(r) => <>
          <Button size="icon" variant="ghost" icon={QrCode} aria-label="Show QR" onClick={() => showQr(r)} />
          <Button size="icon" variant="ghost" icon={RefreshCw} aria-label="New QR code" onClick={() => regen(r)} />
        </>}
        deleteMessage="Tables with past orders are hidden (not deleted) so your reports stay correct."
        fields={[
          { name: 'number', label: 'Table number', required: true, placeholder: 'AC-01' },
          { name: 'area', label: 'Dining area', type: 'select', required: true, options: areas.map((a) => ({ value: a.id, label: a.name })) },
          { name: 'capacity', label: 'Seats', type: 'number', min: 1 },
          { name: 'shape', label: 'Shape', type: 'select', options: [{ value: 'square', label: 'Square' }, { value: 'round', label: 'Round' }, { value: 'rectangle', label: 'Rectangle' }], placeholder: undefined },
          { name: 'is_active', label: 'Active', type: 'toggle' },
        ]} />
      <Modal open={!!qr} onClose={() => setQr(null)} title={`QR code · Table ${qr?.table}`} size="sm" footer={<Button icon={Printer} onClick={() => setSheet([qr])}>Print</Button>}>
        {qr && <div className="text-center"><img src={qr.image} alt={`QR code for table ${qr.table}`} className="mx-auto w-56 h-56" />
          <p className="text-xs text-slate-500 break-all mt-2"><a href={qr.url} target="_blank" rel="noreferrer" className="underline">{qr.url}</a></p>
          {qr.phone_ready === false && <div className="text-left mt-3"><PhoneWarning qr={qr} /></div>}
          <p className="text-sm mt-3">Customers scan this to open your menu with this table already selected. The link contains only a random code, no private data.</p></div>}
      </Modal>
      <Modal open={!!bulk} onClose={() => setBulk(null)} title="Quick add tables" size="sm" footer={<Button onClick={createBulk}>Add tables</Button>}>
        {bulk && <FormFields values={bulk} setValues={setBulk} fields={[
          { name: 'area', label: 'Dining area', type: 'select', options: areas.map((a) => ({ value: a.id, label: `${a.name} (${a.code})` })), full: true },
          { name: 'count', label: 'How many', type: 'number' }, { name: 'capacity', label: 'Seats each', type: 'number' },
          { name: 'prefix', label: 'Number prefix (optional)', hint: 'Defaults to the area code' }]} />}
      </Modal>
      {sheet && (
        <div className="fixed inset-0 z-50 bg-white overflow-auto p-6">
          {sheet.some((q) => q.phone_ready === false) && <div className="no-print mb-4"><PhoneWarning qr={sheet[0]} /></div>}
          <div className="no-print flex justify-between mb-4"><h2 className="text-lg font-semibold">QR codes ({sheet.length})</h2><div className="flex gap-2"><Button icon={Printer} onClick={() => window.print()}>Print</Button><Button variant="secondary" onClick={() => setSheet(null)}>Close</Button></div></div>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-6">
            {sheet.map((q) => <div key={q.url} className="border-2 border-dashed border-slate-300 rounded-xl p-4 text-center break-inside-avoid">
              <p className="font-bold text-xl">Table {q.table}</p><p className="text-sm text-slate-500">{q.area}</p>
              <img src={q.image} alt="" className="mx-auto w-48 h-48" /><p className="text-sm font-medium">Scan to see the menu & order</p></div>)}
          </div>
        </div>
      )}
    </>
  )
}

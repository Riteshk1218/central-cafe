import { Link } from 'react-router-dom'
import CrudPage from '../../components/CrudPage'
import { Badge } from '../../components/ui'

export default function Areas() {
  return (
    <CrudPage title="Dining Areas" subtitle="Sections of your cafe, e.g. AC Dining, Non-AC, Outdoor, Rooftop. Each can have its own prices and QR ordering setting."
      endpoint="/cafe/areas/" createLabel="Add dining area" searchable={false} defaults={{ is_active: true, qr_ordering_enabled: true, color: '#e0f2fe', floor_style: 'white', canvas_width: 1000, canvas_height: 640 }}
      deleteMessage="Only empty areas can be deleted. Tip: switch off 'Available' to hide an area instead."
      extraActions={<p className="text-sm text-slate-500 mb-3">Next: <Link to="/app/tables" className="text-brand-700 underline">add tables</Link> and arrange them on the <Link to="/app/floor" className="text-brand-700 underline">floor map</Link>. Set area-specific prices in Menu → product → Prices.</p>}
      columns={[
        { key: 'name', label: 'Area', render: (r) => <span className="flex items-center gap-2 font-medium"><span className="h-3 w-3 rounded" style={{ background: r.color }} />{r.name}</span> },
        { key: 'code', label: 'Table prefix' },
        { key: 'table_count', label: 'Tables', align: 'right' },
        { key: 'seat_count', label: 'Seats', align: 'right', render: (r) => r.seat_count || 0 },
        { key: 'is_active', label: 'Available', render: (r) => (r.is_active ? <Badge tone="green">Yes</Badge> : <Badge tone="red">No</Badge>) },
        { key: 'qr_ordering_enabled', label: 'QR ordering', render: (r) => (r.qr_ordering_enabled ? 'On' : 'Off') },
      ]}
      fields={[
        { name: 'name', label: 'Name', required: true, placeholder: 'AC Dining' },
        { name: 'code', label: 'Table number prefix', required: true, placeholder: 'AC', hint: 'Tables will be numbered AC-01, AC-02...' },
        { name: 'description', label: 'Description', type: 'textarea' },
        { name: 'color', label: 'Colour', type: 'color' },
        { name: 'sort_order', label: 'Display order', type: 'number' },
        { name: 'canvas_width', label: 'Floor width (map units)', type: 'number', hint: '1000 fits most screens' },
        { name: 'canvas_height', label: 'Floor height (map units)', type: 'number' },
        { name: 'floor_style', label: 'Floor look on the map', type: 'select', placeholder: null, hint: 'To use a photo of your carpet or tiles, open Floor Map → Manage Layout → Floor',
          options: (v) => [['white', 'Plain white'], ['wood', 'Wooden floor'], ['tiles', 'Tiles'], ['marble', 'Marble'], ['carpet', 'Carpet'], ...(v.floor_image ? [['image', 'Uploaded image']] : [])].map(([value, l]) => ({ value, label: l })) },
        { name: 'is_active', label: 'Available for seating and orders', type: 'toggle' },
        { name: 'qr_ordering_enabled', label: 'Allow QR self-ordering', type: 'toggle' },
      ]} />
  )
}

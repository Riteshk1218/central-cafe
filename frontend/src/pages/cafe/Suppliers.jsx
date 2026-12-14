import CrudPage from '../../components/CrudPage'
import { Badge } from '../../components/ui'

export default function Suppliers() {
  return (
    <CrudPage title="Suppliers" subtitle="Vendors you buy ingredients from." endpoint="/cafe/suppliers/" createLabel="Add supplier"
      defaults={{ is_active: true }}
      columns={[
        { key: 'name', label: 'Supplier', render: (r) => <span className="font-medium">{r.name}</span> },
        { key: 'contact_person', label: 'Contact' }, { key: 'phone', label: 'Phone' }, { key: 'gstin', label: 'GSTIN' },
        { key: 'is_active', label: 'Status', render: (r) => (r.is_active ? <Badge tone="green">Active</Badge> : <Badge>Inactive</Badge>) },
      ]}
      fields={[
        { name: 'name', label: 'Name', required: true }, { name: 'contact_person', label: 'Contact person' },
        { name: 'phone', label: 'Phone', type: 'tel' }, { name: 'email', label: 'Email', type: 'email' },
        { name: 'gstin', label: 'GSTIN' }, { name: 'address', label: 'Address', type: 'textarea' },
        { name: 'is_active', label: 'Active', type: 'toggle' },
      ]} />
  )
}

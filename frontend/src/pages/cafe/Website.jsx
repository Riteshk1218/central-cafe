import { ExternalLink, ImagePlus, QrCode } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { FormFields } from '../../components/CrudPage'
import { Alert, Button, Card, ErrorBox, Field, Input, PageHeader, Spinner, useToast } from '../../components/ui'
import { api } from '../../lib/api'
import { useCafe } from '../../lib/cafe'
import { storefrontUrl } from '../../lib/host'
import { useApi } from '../../lib/hooks'

const DAYS = [['mon', 'Monday'], ['tue', 'Tuesday'], ['wed', 'Wednesday'], ['thu', 'Thursday'], ['fri', 'Friday'], ['sat', 'Saturday'], ['sun', 'Sunday']]
const SOCIAL = [['instagram', 'Instagram URL'], ['facebook', 'Facebook URL'], ['whatsapp', 'WhatsApp number'], ['google', 'Google reviews URL']]
const FIELDS = [
  { name: 'website_enabled', label: 'Website is live', type: 'toggle', hint: 'Turn off to hide the website and online ordering.' },
  { name: 'tagline', label: 'Tagline', placeholder: 'Freshly brewed happiness', full: true },
  { name: 'about', label: 'About your cafe', type: 'textarea' },
  { name: 'primary_color', label: 'Main colour', type: 'color' },
  { name: 'secondary_color', label: 'Accent colour', type: 'color' },
  { name: 'map_url', label: 'Google Maps link', type: 'url', full: true },
  { name: 'accepts_takeaway', label: 'Accept online takeaway orders', type: 'toggle' },
  { name: 'accepts_delivery', label: 'Accept online delivery orders', type: 'toggle' },
  { name: 'delivery_fee', label: 'Delivery fee (₹)', type: 'number', step: '0.01', min: '0', hidden: (v) => !v.accepts_delivery },
  { name: 'min_delivery_order', label: 'Minimum order for delivery (₹)', type: 'number', step: '0.01', min: '0', hidden: (v) => !v.accepts_delivery },
]

function ImageUpload({ label, field, url, onDone }) {
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  const upload = async (file) => {
    if (!file) return
    setBusy(true)
    try { const fd = new FormData(); fd.append(field, file); await api('/cafe/settings/', { method: 'PATCH', body: fd }); toast.success(`${label} updated`); onDone() } catch (e) { toast.error(e) } finally { setBusy(false) }
  }
  return (
    <Field label={label} hint="JPG, PNG or WebP, up to 5 MB">
      <div className="flex items-center gap-3">
        {url ? <img src={url} alt={label} className={field === 'logo' ? 'h-16 w-16 rounded-lg object-cover border' : 'h-16 w-40 rounded-lg object-cover border'} />
          : <div className="h-16 w-16 rounded-lg bg-slate-100 grid place-items-center text-slate-400"><ImagePlus className="h-6 w-6" /></div>}
        <label className="cursor-pointer text-sm font-medium text-brand-700 hover:underline">
          {busy ? 'Uploading...' : url ? 'Change' : 'Upload'}
          <input type="file" accept="image/*" className="sr-only" onChange={(e) => upload(e.target.files[0])} disabled={busy} />
        </label>
      </div>
    </Field>
  )
}

export default function Website() {
  const { ctx } = useCafe()
  const toast = useToast()
  const { data, error, reload } = useApi('/cafe/settings/')
  const [form, setForm] = useState(null)
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState(null)
  useEffect(() => { if (data) setForm({ ...data, opening_hours: data.opening_hours || {}, social_links: data.social_links || {} }) }, [data])
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (!form) return <Spinner />
  const slug = ctx.cafe.slug
  const url = storefrontUrl(slug)
  const save = async () => {
    setBusy(true); setErrors(null)
    try {
      const body = {}
      FIELDS.forEach((f) => { body[f.name] = f.type === 'toggle' ? !!form[f.name] : form[f.name] ?? '' })
      body.opening_hours = form.opening_hours
      body.social_links = form.social_links
      await api('/cafe/settings/', { method: 'PATCH', body })
      toast.success('Website updated'); reload(true)
    } catch (e) { setErrors(e.errors); toast.error(e) } finally { setBusy(false) }
  }
  return (
    <div>
      <PageHeader title="Customer website" subtitle="Your own online menu and ordering page. Prices and offers come from your menu automatically."
        actions={<>
          <a href={url} target="_blank" rel="noreferrer"><Button variant="secondary" icon={ExternalLink}>Open website</Button></a>
          <Button loading={busy} onClick={save}>Save changes</Button></>} />
      <Alert tone="info">Your website address: <a className="font-medium underline" href={url} target="_blank" rel="noreferrer">{url}</a>.
        If subdomains don't open on your computer, use <Link className="underline" to={`/site/${slug}`} target="_blank">/site/{slug}</Link>. Custom domains can be connected later by the platform team.</Alert>
      <div className="grid lg:grid-cols-3 gap-4 mt-4">
        <div className="lg:col-span-2 space-y-4">
          <Card title="Branding">
            <div className="grid sm:grid-cols-2 gap-4 mb-4">
              <ImageUpload label="Logo" field="logo" url={data.logo} onDone={() => reload(true)} />
              <ImageUpload label="Banner image" field="banner" url={data.banner} onDone={() => reload(true)} />
            </div>
            <FormFields fields={FIELDS} values={form} setValues={setForm} errors={errors} />
          </Card>
          <Card title="Opening hours" subtitle="e.g. 9:00 AM - 11:00 PM, or 'Closed'">
            <div className="grid sm:grid-cols-2 gap-3">
              {DAYS.map(([k, l]) => (
                <Field key={k} label={l}><Input value={form.opening_hours[k] || ''} placeholder="9:00 AM - 11:00 PM"
                  onChange={(e) => setForm({ ...form, opening_hours: { ...form.opening_hours, [k]: e.target.value } })} /></Field>))}
            </div>
          </Card>
          <Card title="Social links">
            <div className="grid sm:grid-cols-2 gap-3">
              {SOCIAL.map(([k, l]) => (
                <Field key={k} label={l}><Input value={form.social_links[k] || ''}
                  onChange={(e) => setForm({ ...form, social_links: { ...form.social_links, [k]: e.target.value } })} /></Field>))}
            </div>
          </Card>
        </div>
        <div className="space-y-4">
          <Card title="Preview">
            <div className="rounded-lg overflow-hidden border">
              <div className="h-24 bg-cover bg-center" style={{ background: data.banner ? `url(${data.banner}) center/cover` : form.primary_color }} />
              <div className="p-4">
                <p className="font-bold text-lg" style={{ color: form.primary_color }}>{ctx.cafe.name}</p>
                <p className="text-sm text-slate-600">{form.tagline || 'Your tagline here'}</p>
                <span className="inline-block mt-3 rounded-full px-3 py-1 text-xs text-white" style={{ background: form.secondary_color }}>Order now</span>
              </div>
            </div>
          </Card>
          <Card title="QR ordering at tables">
            <p className="text-sm text-slate-600 mb-3">Each table has its own QR code. Customers scan it, order from their phone and the order goes straight to your floor map and kitchen.</p>
            <Link to="/app/tables"><Button variant="soft" icon={QrCode} className="w-full">Print table QR codes</Button></Link>
          </Card>
        </div>
      </div>
    </div>
  )
}

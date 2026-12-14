import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Button, ErrorBox, Field, Input } from '../../components/ui'
import { api } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { AuthCard } from './Login'

const slugify = (s) => s.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40)

export default function Register() {
  const { register } = useAuth()
  const nav = useNavigate()
  const [f, setF] = useState({ full_name: '', email: '', phone: '', password: '', cafe_name: '', cafe_slug: '', city: '' })
  const [slugTouched, setSlugTouched] = useState(false)
  const [slugOk, setSlugOk] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e.target.value, ...(k === 'cafe_name' && !slugTouched ? { cafe_slug: slugify(e.target.value) } : {}) }))
  useEffect(() => {
    if (f.cafe_slug.length < 3) { setSlugOk(null); return }
    const t = setTimeout(() => api('/auth/check-slug/', { params: { slug: f.cafe_slug }, auth: false, cafe: false }).then((r) => setSlugOk(r.available)).catch(() => {}), 350)
    return () => clearTimeout(t)
  }, [f.cafe_slug])
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setError(null)
    try { await register(f); nav('/app') } catch (err) { setError(err) } finally { setBusy(false) }
  }
  const err = (k) => error?.errors?.[k]
  return (
    <AuthCard title="Create your cafe" subtitle="14-day free trial. No card needed.">
      <form onSubmit={submit} className="space-y-4">
        {error && !error.errors && <ErrorBox error={error} />}
        <div className="grid sm:grid-cols-2 gap-4">
          <Field label="Your name" required error={err('full_name')}><Input value={f.full_name} onChange={set('full_name')} required /></Field>
          <Field label="Mobile number" required error={err('phone')}><Input inputMode="tel" value={f.phone} onChange={set('phone')} required /></Field>
        </div>
        <Field label="Email" required error={err('email')}><Input type="email" autoComplete="email" value={f.email} onChange={set('email')} required /></Field>
        <Field label="Password" required hint="At least 8 characters, not too common." error={err('password')}><Input type="password" autoComplete="new-password" value={f.password} onChange={set('password')} required /></Field>
        <Field label="Cafe name" required error={err('cafe_name')}><Input value={f.cafe_name} onChange={set('cafe_name')} required /></Field>
        <Field label="Cafe web address" required error={err('cafe_slug') || (slugOk === false ? 'This address is taken.' : null)}
          hint={slugOk ? `Your website: ${f.cafe_slug}.centralcafe.in` : 'Lowercase letters, numbers and hyphens.'}>
          <Input value={f.cafe_slug} onChange={(e) => { setSlugTouched(true); setF({ ...f, cafe_slug: slugify(e.target.value) }) }} required />
        </Field>
        <Field label="City"><Input value={f.city} onChange={set('city')} /></Field>
        <Button type="submit" loading={busy} className="w-full" size="lg" disabled={slugOk === false}>Create cafe and start trial</Button>
        <p className="text-sm text-center text-slate-600">Already registered? <Link to="/login" className="text-brand-700 font-medium hover:underline">Log in</Link></p>
      </form>
    </AuthCard>
  )
}

import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { Button, ErrorBox, Field, Input } from '../../components/ui'
import { useAuth } from '../../lib/auth'

export function AuthCard({ title, subtitle, children }) {
  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-brand-50 via-white to-amber-50 p-4">
      <div className="w-full max-w-md">
        <Link to="/" className="flex items-center justify-center gap-2 mb-6"><img src="/favicon.svg" className="h-10 w-10" alt="" /><span className="font-bold text-xl">Central Cafe</span></Link>
        <div className="bg-white rounded-2xl shadow-sm border border-slate-200 p-6 sm:p-8">
          <h1 className="text-xl font-semibold">{title}</h1>
          {subtitle && <p className="text-sm text-slate-500 mt-1">{subtitle}</p>}
          <div className="mt-6">{children}</div>
        </div>
      </div>
    </div>
  )
}

export default function Login() {
  const { login, user } = useAuth()
  const nav = useNavigate()
  const [form, setForm] = useState({ login: '', password: '' })
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  if (user) return <Navigate to="/" replace />
  const submit = async (e) => {
    e.preventDefault()
    setBusy(true); setError(null)
    try {
      const u = await login(form.login, form.password)
      nav(u.is_platform_admin && !u.memberships.length ? '/admin' : '/app')
    } catch (err) { setError(err) } finally { setBusy(false) }
  }
  return (
    <AuthCard title="Welcome back" subtitle="Log in to your cafe or the admin panel.">
      <form onSubmit={submit} className="space-y-4">
        <ErrorBox error={error} />
        <Field label="Email or username"><Input autoFocus autoComplete="username" value={form.login} onChange={(e) => setForm({ ...form, login: e.target.value })} required /></Field>
        <Field label="Password"><Input type="password" autoComplete="current-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required /></Field>
        <Button type="submit" loading={busy} className="w-full" size="lg">Log in</Button>
        <p className="text-sm text-center text-slate-600">New cafe? <Link to="/register" className="text-brand-700 font-medium hover:underline">Start a free trial</Link></p>
      </form>
    </AuthCard>
  )
}

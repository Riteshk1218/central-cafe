import { BellRing, ChefHat, Maximize, Volume2, VolumeX } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Badge, Button, EmptyState, ErrorBox, FoodTypeDot, PageHeader, Spinner, cx, useToast } from '../../components/ui'
import { post } from '../../lib/api'
import { label } from '../../lib/format'
import { useApi } from '../../lib/hooks'
import { beep } from '../../components/NotificationBell'

function Elapsed({ from }) {
  const [, tick] = useState(0)
  useEffect(() => { const t = setInterval(() => tick((x) => x + 1), 15000); return () => clearInterval(t) }, [])
  const m = Math.floor((Date.now() - new Date(from).getTime()) / 60000)
  return <span className={cx('font-mono font-semibold', m >= 20 ? 'text-red-600' : m >= 10 ? 'text-amber-600' : 'text-slate-600')}>{m} min</span>
}

export default function Kitchen() {
  const { data, error, reload } = useApi('/cafe/kitchen/', null, { interval: 5000 })
  const toast = useToast()
  // Sound is on by default and remembered on this device. Browsers only allow sound after a tap on the page.
  const [sound, setSound] = useState(() => localStorage.getItem('cc_kds_sound') !== 'off')
  const [alert, setAlert] = useState(null) // { numbers: [...], at }
  const [fresh, setFresh] = useState(() => new Set()) // ticket ids to highlight
  const seen = useRef(null)
  useEffect(() => { localStorage.setItem('cc_kds_sound', sound ? 'on' : 'off') }, [sound])
  useEffect(() => {
    if (!data) return
    const ids = new Set(data.map((t) => t.id))
    const added = seen.current ? data.filter((t) => !seen.current.has(t.id) && t.status === 'new') : []
    seen.current = ids
    if (!added.length) return
    if (sound) { beep(880, 200); setTimeout(() => beep(1175, 250), 260) }
    setAlert({ numbers: added.map((t) => `#${t.order_number}${t.round > 1 ? ` (round ${t.round})` : ''}${t.table_number ? ` · Table ${t.table_number}` : ''}`), at: Date.now() })
    setFresh((f) => new Set([...f, ...added.map((t) => t.id)]))
    const timer = setTimeout(() => setFresh((f) => { const n = new Set(f); added.forEach((t) => n.delete(t.id)); return n }), 20000)
    return () => clearTimeout(timer)
  }, [data, sound])
  useEffect(() => { if (!alert) return; const t = setTimeout(() => setAlert(null), 15000); return () => clearTimeout(t) }, [alert])
  const bump = async (t, status) => { try { await post('/cafe/kitchen/', { ticket: t.id, status }); reload(true) } catch (e) { toast.error(e) } }
  if (error) return <ErrorBox error={error} />
  if (!data) return <Spinner />
  const cols = [['new', 'New'], ['preparing', 'Preparing'], ['ready', 'Ready to serve']]
  return (
    <div>
      <PageHeader title="Kitchen Display" subtitle="Tickets update every 5 seconds. Tap a button to move a ticket forward."
        actions={<>
          <Button variant="secondary" icon={sound ? Volume2 : VolumeX} onClick={() => setSound(!sound)}>{sound ? 'Sound on' : 'Sound off'}</Button>
          <Button variant="secondary" icon={Maximize} onClick={() => document.documentElement.requestFullscreen?.()}>Full screen</Button>
        </>} />
      {alert && (
        <button type="button" onClick={() => setAlert(null)} role="alert"
          className="w-full mb-4 flex items-center gap-3 rounded-xl bg-blue-600 text-white px-5 py-4 text-left shadow-lg animate-pulse">
          <BellRing className="h-7 w-7 shrink-0" aria-hidden />
          <span><span className="block text-lg font-bold">New order{alert.numbers.length > 1 ? 's' : ''} for the kitchen</span>
            <span className="block text-sm opacity-90">{alert.numbers.join(', ')}. Tap to dismiss.</span></span>
        </button>)}
      {data.length === 0 ? <EmptyState icon={ChefHat} title="No orders in the kitchen" text="New orders appear here automatically." /> : (
        <div className="grid md:grid-cols-3 gap-4">
          {cols.map(([st, title]) => (
            <section key={st} aria-label={title}>
              <h2 className="font-semibold mb-2 flex items-center gap-2">{title}<Badge>{data.filter((t) => t.status === st).length}</Badge></h2>
              <div className="space-y-3">
                {data.filter((t) => t.status === st).map((t) => (
                  <article key={t.id} className={cx('bg-white rounded-xl border-2 shadow-sm', fresh.has(t.id) && 'ring-4 ring-blue-300', st === 'new' ? 'border-blue-400' : st === 'preparing' ? 'border-orange-400' : 'border-green-500')}>
                    <header className="flex items-center justify-between px-4 py-2 border-b border-slate-100">
                      <div><span className="text-lg font-bold">#{t.order_number}</span>{t.round > 1 && <Badge tone="yellow" className="ml-2">Round {t.round}</Badge>}
                        <p className="text-xs text-slate-500">{t.table_number ? `Table ${t.table_number}` : label(t.order_type)} · {label(t.source)}</p></div>
                      <Elapsed from={t.created_at} />
                    </header>
                    <ul className="px-4 py-3 space-y-1.5">
                      {t.items.map((i, k) => (
                        <li key={k} className="text-base">
                          <div className="flex items-start gap-2"><FoodTypeDot type={i.food_type} /><span><strong>{i.qty} ×</strong> {i.name}{i.variant && <span className="text-slate-500"> ({i.variant})</span>}</span></div>
                          {i.addons.length > 0 && <p className="text-sm text-slate-600 pl-6">+ {i.addons.join(', ')}</p>}
                          {i.notes && <p className="text-sm font-medium text-red-700 pl-6">⚠ {i.notes}</p>}
                        </li>))}
                    </ul>
                    {t.order_notes && <p className="px-4 pb-2 text-sm text-amber-800">Note: {t.order_notes}</p>}
                    <footer className="px-4 pb-3">
                      {st === 'new' && <Button className="w-full" size="lg" variant="warning" onClick={() => bump(t, 'preparing')}>Start preparing</Button>}
                      {st === 'preparing' && <Button className="w-full" size="lg" onClick={() => bump(t, 'ready')}>Mark ready</Button>}
                      {st === 'ready' && <Button className="w-full" size="lg" variant="secondary" onClick={() => bump(t, 'served')}>Served / picked up</Button>}
                    </footer>
                  </article>))}
              </div>
            </section>))}
        </div>)}
    </div>
  )
}

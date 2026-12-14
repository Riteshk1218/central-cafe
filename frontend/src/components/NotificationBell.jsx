import { Bell } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, post } from '../lib/api'
import { ago } from '../lib/format'
import { cx, useToast } from './ui'

// Live operational events that should pop up as soon as they arrive (others just wait in the bell).
const LIVE_KINDS = new Set(['kitchen_order', 'order_preparing', 'order_ready', 'new_online_order', 'table_request'])

export function beep(freq = 880, ms = 220) {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)()
    const o = ctx.createOscillator(); const g = ctx.createGain()
    g.gain.value = 0.15; o.connect(g); g.connect(ctx.destination); o.frequency.value = freq
    o.start(); setTimeout(() => { o.stop(); ctx.close() }, ms)
  } catch { /* audio not available */ }
}

export default function NotificationBell() {
  const [open, setOpen] = useState(false)
  const [data, setData] = useState({ results: [], unread: 0 })
  const nav = useNavigate()
  const ref = useRef()
  const toast = useToast()
  const seen = useRef(null) // ids already shown; null until the first load so old items don't pop up
  const load = () => api('/me/notifications/', { cafe: false, params: { page_size: 15 } }).then((d) => {
    const onKds = window.location.pathname.startsWith('/app/kitchen') // the Kitchen Display has its own big alert
    const fresh = seen.current ? d.results.filter((n) => !n.is_read && !seen.current.has(n.id) && LIVE_KINDS.has(n.kind) && !(onKds && n.kind === 'kitchen_order')) : []
    seen.current = new Set([...(seen.current || []), ...d.results.map((n) => n.id)])
    fresh.slice(0, 3).reverse().forEach((n) => toast.info(n.title))
    if (fresh.some((n) => n.kind === 'order_ready')) beep(988, 180)
    else if (fresh.length) beep(660, 160)
    setData(d)
  }).catch(() => {})
  useEffect(() => {
    load()
    // live kitchen/order events arrive within ~10 seconds
    const t = setInterval(() => document.visibilityState === 'visible' && load(), 10000)
    const close = (e) => ref.current && !ref.current.contains(e.target) && setOpen(false)
    document.addEventListener('mousedown', close)
    return () => { clearInterval(t); document.removeEventListener('mousedown', close) }
  }, [])
  const openItem = async (n) => {
    await post(`/me/notifications/${n.id}/read/`, undefined, { cafe: false }).catch(() => {})
    setOpen(false)
    load()
    if (n.link) nav(n.link)
  }
  return (
    <div className="relative" ref={ref}>
      <button onClick={() => setOpen((o) => !o)} className="relative rounded-lg p-2 text-slate-600 hover:bg-slate-100" aria-label={`Notifications, ${data.unread} unread`}>
        <Bell className="h-5 w-5" />
        {data.unread > 0 && <span className="absolute -top-0.5 -right-0.5 min-w-[18px] h-[18px] rounded-full bg-red-600 text-white text-[10px] font-semibold flex items-center justify-center px-1">{data.unread > 99 ? '99+' : data.unread}</span>}
      </button>
      {open && (
        <div className="absolute right-0 mt-2 w-[min(92vw,360px)] bg-white rounded-xl shadow-xl border border-slate-200 z-50">
          <div className="flex items-center justify-between px-4 py-3 border-b border-slate-100">
            <span className="font-semibold text-sm">Notifications</span>
            {data.unread > 0 && <button className="text-xs text-brand-700 hover:underline" onClick={() => post('/me/notifications/read-all/', undefined, { cafe: false }).then(load)}>Mark all read</button>}
          </div>
          <ul className="max-h-96 overflow-y-auto scroll-thin">
            {data.results.length === 0 && <li className="p-6 text-center text-sm text-slate-500">You are all caught up.</li>}
            {data.results.map((n) => (
              <li key={n.id}>
                <button onClick={() => openItem(n)} className={cx('w-full text-left px-4 py-3 border-b border-slate-50 hover:bg-slate-50', !n.is_read && 'bg-brand-50/60')}>
                  <p className="text-sm font-medium text-slate-800">{n.title}</p>
                  {n.body && <p className="text-xs text-slate-500 mt-0.5 line-clamp-2">{n.body}</p>}
                  <p className="text-[11px] text-slate-400 mt-1">{ago(n.created_at)} ago{n.cafe_name ? ` · ${n.cafe_name}` : ''}</p>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

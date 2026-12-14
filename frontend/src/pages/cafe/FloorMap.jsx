// Interactive Cafe Floor Map.
// "Live Operations" mode: real-time table status (polls every 5s, pauses when the tab is hidden), click a table for actions.
// "Manage Layout" mode: drag, resize, rotate and reshape tables, add decor, then Save. Staff cannot move tables by accident in live mode.
import { AlertTriangle, ArrowRightLeft, Ban, BellRing, CalendarClock, CheckCircle2, ChefHat, Combine, CreditCard, Eye, ImageUp, LayoutGrid, Palette, Move, Plus,
  ReceiptText, RefreshCw, RotateCw, Save, Sparkles, Split, Trash2, UserPlus, Users } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import OrderPanel, { PaymentDialog } from '../../components/OrderPanel'
import { Alert, Badge, Button, Card, Drawer, EmptyState, ErrorBox, Field, Input, Modal, PageHeader, Select, Spinner, Tabs, cx, useConfirm, useToast } from '../../components/ui'
import { api, patch, post } from '../../lib/api'
import { useCafe } from '../../lib/cafe'
import { ago, dt, inr, label, time } from '../../lib/format'

export const STATUS = {
  available: { label: 'Available', cls: 'bg-green-50 border-green-500 text-green-900', dot: 'bg-green-500', icon: CheckCircle2 },
  occupied: { label: 'Occupied', cls: 'bg-red-50 border-red-500 text-red-900', dot: 'bg-red-500', icon: Users },
  reserved: { label: 'Reserved', cls: 'bg-yellow-50 border-yellow-500 text-yellow-900', dot: 'bg-yellow-400', icon: CalendarClock },
  order_placed: { label: 'Order placed', cls: 'bg-blue-50 border-blue-500 text-blue-900', dot: 'bg-blue-500', icon: ChefHat },
  bill_requested: { label: 'Bill requested', cls: 'bg-orange-50 border-orange-500 text-orange-900', dot: 'bg-orange-500', icon: ReceiptText },
  cleaning: { label: 'Cleaning', cls: 'bg-slate-100 border-slate-400 text-slate-700', dot: 'bg-slate-400', icon: Sparkles },
  out_of_service: { label: 'Out of service', cls: 'bg-slate-600 border-slate-800 text-white', dot: 'bg-slate-700', icon: Ban },
}
const DECOR = { counter: 'Counter', entrance: 'Entrance', wall: 'Wall', plant: 'Plant', label: 'Label', kitchen: 'Kitchen', washroom: 'Washroom' }
const SNAP = 10
const snap = (v) => Math.round(v / SNAP) * SNAP

function useScale(ref, width) {
  const [scale, setScale] = useState(1)
  useEffect(() => {
    if (!ref.current) return
    const ro = new ResizeObserver(([e]) => setScale(Math.min(1.2, e.contentRect.width / width)))
    ro.observe(ref.current)
    return () => ro.disconnect()
  }, [ref, width])
  return scale
}

// Ready-made table sizes. Seats decide how many chairs are drawn around the table.
export const TABLE_PRESETS = [
  { key: '2', label: '2 seats', capacity: 2, shape: 'square', width: 90, height: 90 },
  { key: '4', label: '4 seats', capacity: 4, shape: 'square', width: 110, height: 110 },
  { key: '4r', label: '4 seats round', capacity: 4, shape: 'round', width: 110, height: 110 },
  { key: '6', label: '6 seats', capacity: 6, shape: 'rectangle', width: 170, height: 110 },
  { key: '8', label: '8 seats', capacity: 8, shape: 'rectangle', width: 220, height: 110 },
  { key: '10', label: '10 seats', capacity: 10, shape: 'rectangle', width: 270, height: 110 },
]
const CHAIR = 16 // chair depth in map units; the table top sits inside this margin

// Chair positions (centre x, y and rotation) for a table of the given size, shape and seat count.
export function chairLayout(shape, w, h, seats) {
  const n = Math.max(0, Math.min(Number(seats) || 0, 24))
  const out = []
  if (!n) return out
  if (shape === 'round') {
    const rx = w / 2 - CHAIR / 2, ry = h / 2 - CHAIR / 2
    for (let i = 0; i < n; i++) {
      const a = (i / n) * Math.PI * 2 - Math.PI / 2
      out.push({ x: w / 2 + rx * Math.cos(a), y: h / 2 + ry * Math.sin(a), r: (a * 180) / Math.PI + 90 })
    }
    return out
  }
  // square / rectangle: chairs along the long sides, plus the ends for bigger tables
  let top = 0, bottom = 0, left = 0, right = 0
  if (shape === 'square') {
    const sides = [0, 0, 0, 0] // top, bottom, left, right
    const order = n === 2 ? [0, 1] : [0, 1, 2, 3]
    for (let i = 0; i < n; i++) sides[order[i % order.length]]++
    ;[top, bottom, left, right] = sides
  } else {
    const ends = n >= 5 ? 2 : n === 3 ? 1 : 0
    left = ends >= 1 ? 1 : 0; right = ends === 2 ? 1 : 0
    const rest = n - ends
    top = Math.ceil(rest / 2); bottom = rest - top
  }
  const along = (count, len) => Array.from({ length: count }, (_, i) => CHAIR + ((len - 2 * CHAIR) * (i + 0.5)) / count)
  along(top, w).forEach((x) => out.push({ x, y: CHAIR / 2, r: 0 }))
  along(bottom, w).forEach((x) => out.push({ x, y: h - CHAIR / 2, r: 180 }))
  along(left, h).forEach((y) => out.push({ x: CHAIR / 2, y, r: 270 }))
  along(right, h).forEach((y) => out.push({ x: w - CHAIR / 2, y, r: 90 }))
  return out
}

function TableShape({ t, selected, mode, onPointerDown, onClick }) {
  const st = STATUS[t.status] || STATUS.available
  const Icon = st.icon
  const chairs = chairLayout(t.shape, t.width, t.height, t.capacity)
  const topW = t.width - CHAIR * 2, topH = t.height - CHAIR * 2
  const roomy = topH >= 70
  return (
    <button
      type="button"
      onPointerDown={onPointerDown}
      onClick={onClick}
      aria-label={`Table ${t.number}, ${st.label}, ${t.capacity} seats${t.order ? `, order ${inr(t.order.grand_total)}` : ''}`}
      className={cx('absolute select-none touch-none group', mode === 'layout' ? 'cursor-move' : 'cursor-pointer')}
      style={{ left: t.x, top: t.y, width: t.width, height: t.height, transform: `rotate(${t.rotation}deg)` }}>
      {chairs.map((c, i) => (
        <span key={i} aria-hidden className={cx('absolute rounded-t-lg rounded-b-sm border shadow-sm',
          t.status === 'out_of_service' ? 'bg-slate-500 border-slate-700' : 'bg-amber-700/80 border-amber-900/60')}
          style={{ width: 24, height: CHAIR - 4, left: c.x - 12, top: c.y - (CHAIR - 4) / 2, transform: `rotate(${c.r}deg)` }} />
      ))}
      <span className={cx('absolute flex flex-col items-center justify-center border-2 shadow-md transition-shadow',
        st.cls, t.shape === 'round' ? 'rounded-full' : 'rounded-lg',
        mode === 'live' && 'group-hover:shadow-xl', selected && 'ring-4 ring-brand-500/60')}
        style={{ left: CHAIR, top: CHAIR, width: topW, height: topH }}>
        <span style={{ transform: `rotate(${-t.rotation}deg)` }} className="flex flex-col items-center leading-tight px-1 text-center">
          <span className="font-bold text-sm">{t.number}</span>
          <span className="flex items-center gap-1 text-[10px] font-medium"><Icon className="h-3 w-3" aria-hidden />{st.label}</span>
          {roomy && <span className="text-[10px] opacity-80">{t.capacity} seats</span>}
          {mode === 'live' && t.order && <span className="text-[10px] font-semibold">{inr(t.order.grand_total, { whole: true })}{roomy ? ` · ${ago(t.order.created_at)}` : ''}</span>}
          {mode === 'live' && !t.order && t.reservation && <span className="text-[10px]">{time(t.reservation.time)}</span>}
        </span>
      </span>
      {t.assistance_requested_at && mode === 'live' && <span className="absolute top-0 right-0 rounded-full bg-red-600 text-white p-1 animate-pulse" title="Guest needs assistance"><BellRing className="h-3 w-3" /></span>}
    </button>
  )
}

// Floor backgrounds. "image" uses the photo uploaded for the area (carpet, tiles, wood...).
export const FLOOR_STYLES = {
  white: { label: 'Plain white', css: { backgroundColor: '#ffffff' } },
  wood: { label: 'Wooden floor', css: { backgroundColor: '#e7c9a0', backgroundImage: 'repeating-linear-gradient(90deg, rgba(120,72,30,.16) 0 2px, transparent 2px 60px), repeating-linear-gradient(0deg, rgba(255,255,255,.18) 0 1px, transparent 1px 14px)' } },
  tiles: { label: 'Tiles', css: { backgroundColor: '#f1f5f9', backgroundImage: 'linear-gradient(#cbd5e1 2px, transparent 2px), linear-gradient(90deg, #cbd5e1 2px, transparent 2px)', backgroundSize: '60px 60px' } },
  marble: { label: 'Marble', css: { backgroundColor: '#f8fafc', backgroundImage: 'linear-gradient(135deg, rgba(148,163,184,.18) 25%, transparent 25% 50%, rgba(148,163,184,.12) 50% 75%, transparent 75%)', backgroundSize: '120px 120px' } },
  carpet: { label: 'Carpet', css: { backgroundColor: '#7f1d1d', backgroundImage: 'radial-gradient(rgba(255,255,255,.08) 1px, transparent 1px)', backgroundSize: '6px 6px' } },
  image: { label: 'My own image', css: {} },
}
export function floorCss(area) {
  if (area?.floor_style === 'image' && area.floor_image) return { backgroundImage: `url("${area.floor_image}")`, backgroundSize: 'cover', backgroundPosition: 'center', backgroundColor: '#ffffff' }
  return (FLOOR_STYLES[area?.floor_style] || FLOOR_STYLES.white).css
}

function FloorDialog({ area, onClose, onSaved }) {
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  if (!area) return null
  const setStyle = async (style) => {
    setBusy(true)
    try { onSaved(await patch(`/cafe/areas/${area.id}/`, { floor_style: style })) } catch (e) { toast.error(e) } finally { setBusy(false) }
  }
  const upload = async (file) => {
    if (!file) return
    if (file.size > 5 * 1024 * 1024) return toast.error('Image must be under 5 MB')
    setBusy(true)
    try { const fd = new FormData(); fd.append('floor_image', file); fd.append('floor_style', 'image'); onSaved(await api(`/cafe/areas/${area.id}/`, { method: 'PATCH', body: fd })); toast.success('Floor image uploaded') } catch (e) { toast.error(e) } finally { setBusy(false) }
  }
  const removeImage = async () => {
    setBusy(true)
    try { onSaved(await patch(`/cafe/areas/${area.id}/`, { floor_image: null })); toast.success('Floor image removed') } catch (e) { toast.error(e) } finally { setBusy(false) }
  }
  return (
    <Modal open onClose={onClose} title={`Floor for ${area.name}`} size="md" footer={<Button onClick={onClose}>Done</Button>}>
      <p className="text-sm text-slate-600 mb-3">Choose how the floor looks on the map, or upload a photo of your carpet or tiles.</p>
      <div className="grid grid-cols-3 gap-2 mb-4">
        {Object.entries(FLOOR_STYLES).filter(([k]) => k !== 'image' || area.floor_image).map(([k, f]) => (
          <button key={k} type="button" disabled={busy} onClick={() => setStyle(k)}
            className={cx('rounded-lg border-2 overflow-hidden text-xs font-medium text-left', area.floor_style === k ? 'border-brand-600' : 'border-slate-200 hover:border-slate-400')}>
            <span className="block h-14 border-b border-slate-200" style={k === 'image' ? floorCss({ floor_style: 'image', floor_image: area.floor_image }) : f.css} />
            <span className="block px-2 py-1.5">{f.label}</span>
          </button>))}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <label className={cx('inline-flex items-center gap-2 rounded-lg border border-slate-300 px-3 h-9 text-sm cursor-pointer hover:bg-slate-50', busy && 'opacity-50')}>
          <ImageUp className="h-4 w-4" />{area.floor_image ? 'Upload a different image' : 'Upload floor image'}
          <input type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" disabled={busy} onChange={(e) => upload(e.target.files[0])} />
        </label>
        {area.floor_image && <Button size="sm" variant="ghost" className="text-red-600" disabled={busy} onClick={removeImage}>Remove image</Button>}
      </div>
      <p className="text-xs text-slate-500 mt-2">JPG, PNG or WebP up to 5 MB. A seamless top-down photo looks best. Only your cafe can see it.</p>
    </Modal>
  )
}

function Legend({ counts }) {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-2 text-xs" aria-label="Table status legend">
      {Object.entries(STATUS).map(([k, s]) => (
        <span key={k} className="inline-flex items-center gap-1.5"><span className={cx('h-3 w-3 rounded-full', s.dot)} /><s.icon className="h-3.5 w-3.5 text-slate-500" />{s.label}{counts?.[k] ? <strong>({counts[k]})</strong> : ''}</span>
      ))}
    </div>
  )
}

export default function FloorMap() {
  const { can } = useCafe()
  const toast = useToast()
  const confirm = useConfirm()
  const nav = useNavigate()
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [areaId, setAreaId] = useState(null)
  const [mode, setMode] = useState('live')
  const [draft, setDraft] = useState(null) // {tables: [...], objects: [...]}
  const [dirty, setDirty] = useState(false)
  const [selected, setSelected] = useState(null) // id or 'o:<idx>'
  const [panelTable, setPanelTable] = useState(null)
  const [orderOpen, setOrderOpen] = useState(null)
  const [dialog, setDialog] = useState(null)
  const [lastUpdate, setLastUpdate] = useState(null)
  const [floorOpen, setFloorOpen] = useState(false)
  const versionRef = useRef(null)
  const wrapRef = useRef(null)
  const dragRef = useRef(null)

  const load = useCallback(async () => {
    try {
      const d = await api('/cafe/floor/live/')
      setLastUpdate(new Date())
      if (d.version !== versionRef.current) { versionRef.current = d.version; setData(d) }
      setError(null)
    } catch (e) { setError(e) }
  }, [])
  useEffect(() => {
    load()
    const t = setInterval(() => { if (document.visibilityState === 'visible' && mode === 'live') load() }, 5000)
    return () => clearInterval(t)
  }, [load, mode])
  useEffect(() => { if (data && !areaId && data.areas.length) setAreaId(data.areas[0].id) }, [data, areaId])

  const area = data?.areas.find((a) => a.id === areaId)
  const scale = useScale(wrapRef, area?.canvas_width || 1000)
  const liveTables = useMemo(() => (data?.tables || []).filter((t) => t.area === areaId), [data, areaId])
  const tables = mode === 'layout' && draft ? draft.tables : liveTables
  const objects = mode === 'layout' && draft ? draft.objects : (data?.objects || []).filter((o) => o.area === areaId)
  const panel = panelTable ? data?.tables.find((t) => t.id === panelTable) : null

  const enterLayout = () => {
    setDraft({ tables: liveTables.map((t) => ({ ...t })), objects: (data.objects || []).filter((o) => o.area === areaId).map((o) => ({ ...o })) })
    setDirty(false); setSelected(null); setMode('layout')
  }
  const leaveLayout = async () => {
    if (dirty && !(await confirm({ title: 'Discard unsaved layout changes?', message: 'Your table positions have not been saved.', confirmText: 'Discard' }))) return
    setMode('live'); setDraft(null); setSelected(null); versionRef.current = null; load()
  }
  const switchArea = async (id) => {
    if (mode === 'layout' && dirty && !(await confirm({ title: 'Discard unsaved changes?', message: 'Save the layout before switching areas.', confirmText: 'Discard' }))) return
    setAreaId(Number(id))
    if (mode === 'layout') {
      setDraft({ tables: data.tables.filter((t) => t.area === Number(id)).map((t) => ({ ...t })), objects: data.objects.filter((o) => o.area === Number(id)).map((o) => ({ ...o })) })
      setDirty(false); setSelected(null)
    }
  }

  // ---------- drag & drop (pointer events: mouse + touch + pen)
  const startDrag = (e, kind, idx) => {
    if (mode !== 'layout') return
    e.preventDefault()
    const item = kind === 't' ? draft.tables[idx] : draft.objects[idx]
    setSelected(kind === 't' ? item.id : `o:${idx}`)
    dragRef.current = { kind, idx, sx: e.clientX, sy: e.clientY, ox: item.x, oy: item.y }
    e.currentTarget.setPointerCapture?.(e.pointerId)
  }
  const onMove = (e) => {
    const d = dragRef.current
    if (!d) return
    const dx = (e.clientX - d.sx) / scale, dy = (e.clientY - d.sy) / scale
    setDraft((dr) => {
      const list = d.kind === 't' ? [...dr.tables] : [...dr.objects]
      const it = { ...list[d.idx] }
      it.x = Math.max(0, Math.min(area.canvas_width - it.width, snap(d.ox + dx)))
      it.y = Math.max(0, Math.min(area.canvas_height - it.height, snap(d.oy + dy)))
      list[d.idx] = it
      return d.kind === 't' ? { ...dr, tables: list } : { ...dr, objects: list }
    })
    setDirty(true)
  }
  const endDrag = () => { dragRef.current = null }

  const selTable = mode === 'layout' && typeof selected === 'number' ? draft?.tables.find((t) => t.id === selected) : null
  const selObjIdx = typeof selected === 'string' ? Number(selected.slice(2)) : null
  const selObj = selObjIdx !== null ? draft?.objects[selObjIdx] : null
  const updTable = (changes) => { setDraft((dr) => ({ ...dr, tables: dr.tables.map((t) => (t.id === selected ? { ...t, ...changes } : t)) })); setDirty(true) }
  const updObj = (changes) => { setDraft((dr) => ({ ...dr, objects: dr.objects.map((o, i) => (i === selObjIdx ? { ...o, ...changes } : o)) })); setDirty(true) }

  const saveLayout = async () => {
    try {
      await post(`/cafe/areas/${areaId}/save-layout/`, {
        tables: draft.tables.map(({ id, x, y, width, height, rotation, shape, capacity }) => ({ id, x, y, width, height, rotation, shape, capacity: Number(capacity) })),
        objects: draft.objects.map(({ id, kind, label: l, x, y, width, height, rotation }) => ({ id, kind, label: l || '', x, y, width, height, rotation: rotation || 0 })),
      })
      toast.success('Layout saved')
      setDirty(false); versionRef.current = null
      const d = await api('/cafe/floor/live/'); setData(d)
    } catch (e) { toast.error(e) }
  }
  const addTable = async (preset = TABLE_PRESETS[1]) => {
    const existing = new Set(data.tables.map((t) => t.number))
    let n = 1; let number
    do { number = `${area.code}-${String(n).padStart(2, '0')}`; n++ } while (existing.has(number))
    try {
      const t = await post('/cafe/tables/', { area: areaId, number, capacity: preset.capacity, shape: preset.shape, x: 20, y: 20, width: preset.width, height: preset.height })
      const full = { ...t, area: t.area, order: null, reservation: null }
      setData((d) => ({ ...d, tables: [...d.tables, full] }))
      setDraft((dr) => ({ ...dr, tables: [...dr.tables, full] }))
      setSelected(t.id)
      toast.success(`Table ${number} added. Drag it into place, then Save.`)
    } catch (e) { toast.error(e) }
  }
  const renameTable = async (num) => {
    try { await patch(`/cafe/tables/${selected}/`, { number: num }); updTable({ number: num.toUpperCase() }); toast.success('Table number updated') } catch (e) { toast.error(e) }
  }
  const deleteTable = async () => {
    if (!(await confirm({ title: `Remove table ${selTable.number}?`, message: 'Tables with past orders are hidden instead of deleted, so reports stay correct.', confirmText: 'Remove' }))) return
    try {
      await api(`/cafe/tables/${selected}/`, { method: 'DELETE' })
      setDraft((dr) => ({ ...dr, tables: dr.tables.filter((t) => t.id !== selected) }))
      setData((d) => ({ ...d, tables: d.tables.filter((t) => t.id !== selected) }))
      setSelected(null)
    } catch (e) { toast.error(e) }
  }
  const autoArrange = async () => {
    if (!(await confirm({ title: 'Rearrange all tables?', message: 'Tables in this area will be placed in a neat grid. You can still move them afterwards.', tone: 'primary', confirmText: 'Rearrange' }))) return
    try { await post(`/cafe/areas/${areaId}/auto-arrange/`); const d = await api('/cafe/floor/live/'); setData(d); setDraft({ tables: d.tables.filter((t) => t.area === areaId), objects: d.objects.filter((o) => o.area === areaId) }); setDirty(false) } catch (e) { toast.error(e) }
  }

  // ---------- live actions
  const tableAction = async (path, body, msg) => {
    try { await post(`/cafe/tables/${panel.id}/${path}/`, body); toast.success(msg); versionRef.current = null; load() } catch (e) { toast.error(e) }
  }
  const orderAction = async (path, body, msg) => {
    try { await post(`/cafe/orders/${panel.order.id}/${path}/`, body); toast.success(msg); setDialog(null); versionRef.current = null; load() } catch (e) { toast.error(e) }
  }

  if (error && !data) return <ErrorBox error={error} onRetry={load} />
  if (!data) return <Spinner label="Loading floor map..." />
  if (!data.areas.length) return (
    <div><PageHeader title="Cafe Floor Map" />
      <Card><EmptyState icon={LayoutGrid} title="No dining areas yet" text="Create dining areas like AC Dining, Non-AC or Outdoor first, then add tables to each." action={can('floor.manage_layout') && <Link to="/app/areas"><Button>Create dining areas</Button></Link>} /></Card></div>
  )
  const freeTables = data.tables.filter((t) => !t.order && t.status !== 'out_of_service' && t.id !== panel?.id)
  const busyTables = data.tables.filter((t) => t.order && t.id !== panel?.id)

  return (
    <div>
      <PageHeader title="Cafe Floor Map" subtitle={mode === 'live' ? `Live · updated ${lastUpdate ? time(lastUpdate) : ''}` : 'Drag tables to arrange your floor. Changes are saved when you press Save.'}
        actions={<>
          {mode === 'live' && <Button variant="ghost" icon={RefreshCw} onClick={() => { versionRef.current = null; load() }}>Refresh</Button>}
          {can('floor.manage_layout') && (mode === 'live'
            ? <Button variant="secondary" icon={Move} onClick={enterLayout}>Manage Layout</Button>
            : <><Button variant="secondary" onClick={leaveLayout}>Back to Live</Button><Button icon={Save} onClick={saveLayout} disabled={!dirty}>Save layout</Button></>)}
        </>} />
      <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
        <div className="hidden sm:block flex-1 min-w-0">
          <Tabs value={areaId} onChange={switchArea} tabs={data.areas.map((a) => ({ value: a.id, label: a.name, count: data.tables.filter((t) => t.area === a.id).length }))} className="border-b-0" />
        </div>
        <Select className="sm:hidden" aria-label="Dining area" value={areaId || ''} onChange={(e) => switchArea(e.target.value)} options={data.areas.map((a) => ({ value: a.id, label: a.name }))} />
        <span className={cx('rounded-full px-3 py-1 text-xs font-semibold', mode === 'live' ? 'bg-green-100 text-green-800' : 'bg-amber-100 text-amber-800')}>{mode === 'live' ? '● Live Operations' : '✎ Manage Layout'}</span>
      </div>
      {mode === 'live' && <div className="mb-3"><Legend counts={data.counts} /></div>}
      {mode === 'layout' && (
        <div className="mb-3 flex flex-wrap gap-2 items-center">
          <div className="w-52"><Select className="h-8" aria-label="Add a table" value="" onChange={(e) => { const p = TABLE_PRESETS.find((x) => x.key === e.target.value); if (p) addTable(p) }}
            options={TABLE_PRESETS.map((p) => ({ value: p.key, label: `Add ${p.label} table` }))} placeholder="+ Add table..." /></div>
          <div className="w-56"><Select className="h-8" aria-label="Add decor" value="" onChange={(e) => { if (!e.target.value) return; setDraft((dr) => ({ ...dr, objects: [...dr.objects, { kind: e.target.value, label: DECOR[e.target.value], x: 20, y: 20, width: e.target.value === 'wall' ? 300 : 140, height: e.target.value === 'wall' ? 12 : 44, rotation: 0 }] })); setDirty(true) }}
            options={Object.entries(DECOR).map(([v, l]) => ({ value: v, label: l }))} placeholder="+ Add counter, entrance..." /></div>
          <Button size="sm" variant="secondary" icon={LayoutGrid} onClick={autoArrange}>Auto-arrange</Button>
          <Button size="sm" variant="secondary" icon={Palette} onClick={() => setFloorOpen(true)}>Floor</Button>
          {dirty && <Badge tone="yellow">Unsaved changes</Badge>}
        </div>
      )}
      <div className="flex flex-col xl:flex-row gap-4">
        <div className="flex-1 min-w-0" ref={wrapRef}>
          <div className="relative rounded-xl border border-slate-200 overflow-hidden shadow-inner" style={{ height: (area?.canvas_height || 640) * scale }}>
            <div className="absolute top-0 left-0 origin-top-left" style={{ width: area?.canvas_width, height: area?.canvas_height, transform: `scale(${scale})`, ...floorCss(area) }}
              onPointerMove={onMove} onPointerUp={endDrag} onPointerCancel={endDrag} onClick={(e) => { if (e.target === e.currentTarget) setSelected(null) }}>
              {mode === 'layout' && <div aria-hidden className="floor-grid-overlay absolute inset-0 pointer-events-none" />}
              {objects.map((o, i) => (
                <div key={o.id || `n${i}`} onPointerDown={(e) => startDrag(e, 'o', i)}
                  className={cx('absolute flex items-center justify-center text-xs font-medium rounded-md border touch-none select-none',
                    o.kind === 'wall' ? 'bg-slate-500 border-slate-600 text-transparent' : o.kind === 'plant' ? 'bg-green-100 border-green-300 text-green-800' : o.kind === 'entrance' ? 'bg-sky-50 border-sky-300 border-dashed text-sky-800' : 'bg-amber-50 border-amber-300 text-amber-900',
                    mode === 'layout' && 'cursor-move', selected === `o:${i}` && 'ring-4 ring-brand-500/60')}
                  style={{ left: o.x, top: o.y, width: o.width, height: o.height, transform: `rotate(${o.rotation || 0}deg)` }}>{o.label || DECOR[o.kind]}</div>
              ))}
              {tables.map((t, i) => (
                <TableShape key={t.id} t={t} mode={mode} selected={mode === 'layout' ? selected === t.id : panelTable === t.id}
                  onPointerDown={(e) => startDrag(e, 't', i)} onClick={() => mode === 'live' && setPanelTable(t.id)} />
              ))}
              {tables.length === 0 && <div className="absolute inset-0 flex items-center justify-center text-slate-400 text-sm">{mode === 'layout' ? 'Press "Add table" to place your first table.' : 'No tables in this area yet.'}</div>}
            </div>
          </div>
          <p className="text-xs text-slate-400 mt-2">{mode === 'layout' ? 'Tip: tables snap to a 10px grid. Select a table to change its size, seats and rotation. Use "Floor" to change the floor look.' : 'Tap any table to see details and actions.'}</p>
        </div>
        {mode === 'layout' && (
          <aside className="xl:w-72 shrink-0">
            <Card title={selTable ? `Table ${selTable.number}` : selObj ? DECOR[selObj.kind] : 'Properties'}>
              {selTable ? (
                <div className="space-y-3">
                  <Field label="Table number"><div className="flex gap-2"><Input defaultValue={selTable.number} key={selTable.id} id="tnum" /><Button size="sm" variant="secondary" onClick={() => renameTable(document.getElementById('tnum').value)}>Set</Button></div></Field>
                  <Field label="Quick size"><div className="grid grid-cols-3 gap-1">{TABLE_PRESETS.map((p) => (
                    <button key={p.key} type="button" onClick={() => updTable({ capacity: p.capacity, shape: p.shape, width: p.width, height: p.height })}
                      className={cx('h-8 rounded-lg border text-[11px]', Number(selTable.capacity) === p.capacity && selTable.shape === p.shape ? 'bg-brand-700 text-white border-brand-700' : 'border-slate-300 hover:bg-slate-50')}>{p.label.replace(' seats', '')}{p.shape === 'round' ? '' : ' seats'}</button>))}</div></Field>
                  <Field label="Seats" hint="Chairs are drawn around the table"><Input type="number" min="1" max="24" value={selTable.capacity} onChange={(e) => updTable({ capacity: e.target.value })} /></Field>
                  <Field label="Shape"><div className="grid grid-cols-3 gap-1">{['square', 'round', 'rectangle'].map((s) => (
                    <button key={s} onClick={() => updTable({ shape: s, ...(s === 'rectangle' ? { width: Math.max(selTable.width, 150), height: 90 } : { height: selTable.width }) })}
                      className={cx('h-9 rounded-lg border text-xs', selTable.shape === s ? 'bg-brand-700 text-white border-brand-700' : 'border-slate-300')}>{label(s)}</button>))}</div></Field>
                  <div className="grid grid-cols-2 gap-2">
                    <Field label="Width"><Input type="number" step="10" min="40" max="400" value={selTable.width} onChange={(e) => updTable({ width: Number(e.target.value), ...(selTable.shape !== 'rectangle' ? { height: Number(e.target.value) } : {}) })} /></Field>
                    <Field label="Height"><Input type="number" step="10" min="40" max="400" value={selTable.height} disabled={selTable.shape !== 'rectangle'} onChange={(e) => updTable({ height: Number(e.target.value) })} /></Field>
                  </div>
                  <div className="flex gap-2">
                    <Button size="sm" variant="secondary" icon={RotateCw} onClick={() => updTable({ rotation: (selTable.rotation + 45) % 360 })}>Rotate 45°</Button>
                    <Button size="sm" variant="ghost" className="text-red-600" icon={Trash2} onClick={deleteTable}>Remove</Button>
                  </div>
                </div>
              ) : selObj ? (
                <div className="space-y-3">
                  <Field label="Label"><Input value={selObj.label} onChange={(e) => updObj({ label: e.target.value })} /></Field>
                  <div className="grid grid-cols-2 gap-2">
                    <Field label="Width"><Input type="number" step="10" value={selObj.width} onChange={(e) => updObj({ width: Number(e.target.value) })} /></Field>
                    <Field label="Height"><Input type="number" step="2" value={selObj.height} onChange={(e) => updObj({ height: Number(e.target.value) })} /></Field>
                  </div>
                  <div className="flex gap-2">
                    <Button size="sm" variant="secondary" icon={RotateCw} onClick={() => updObj({ rotation: ((selObj.rotation || 0) + 90) % 360 })}>Rotate</Button>
                    <Button size="sm" variant="ghost" className="text-red-600" icon={Trash2} onClick={() => { setDraft((dr) => ({ ...dr, objects: dr.objects.filter((_, i) => i !== selObjIdx) })); setSelected(null); setDirty(true) }}>Remove</Button>
                  </div>
                </div>
              ) : <p className="text-sm text-slate-500">Select a table or item on the floor to edit it. Drag to move.</p>}
            </Card>
          </aside>
        )}
      </div>

      {/* ---------- table detail panel */}
      <Drawer open={!!panel && mode === 'live'} onClose={() => setPanelTable(null)} title={panel ? `Table ${panel.number}` : ''}>
        {panel && (() => {
          const st = STATUS[panel.status]
          const o = panel.order
          return (
            <div className="space-y-5">
              <div className={cx('rounded-xl border-2 p-4 flex items-center gap-3', st.cls)}>
                <st.icon className="h-6 w-6" /><div><p className="font-semibold">{st.label}</p><p className="text-xs opacity-80">{data.areas.find((a) => a.id === panel.area)?.name} · {panel.capacity} seats{panel.status_changed_at ? ` · since ${time(panel.status_changed_at)}` : ''}</p></div>
              </div>
              {panel.assistance_requested_at && <Alert tone="warning"><div className="flex items-center justify-between gap-2"><span>Guest requested assistance {ago(panel.assistance_requested_at)} ago.</span>
                {can('floor.operate') && <Button size="sm" variant="secondary" onClick={() => tableAction('clear-assistance', {}, 'Marked as attended')}>Attended</Button>}</div></Alert>}
              <dl className="grid grid-cols-2 gap-3 text-sm">
                <div><dt className="text-xs text-slate-500">Waiter</dt><dd>{panel.waiter || 'Not assigned'}</dd></div>
                {panel.reservation && <div><dt className="text-xs text-slate-500">Reservation</dt><dd>{panel.reservation.name}, {panel.reservation.party_size} pax · {dt(panel.reservation.time)}</dd></div>}
              </dl>
              {o ? (
                <div className="rounded-xl border border-slate-200 p-4 space-y-2">
                  <div className="flex justify-between"><p className="font-semibold">Order #{o.number}</p><Badge tone="blue">{label(o.status)}</Badge></div>
                  <p className="text-xs text-slate-500">Started {time(o.created_at)} ({ago(o.created_at)}){o.customer_name && ` · ${o.customer_name} ${o.customer_phone || ''}`}{o.guests ? ` · ${o.guests} guests` : ''}</p>
                  <ul className="text-sm">{o.items.map((i, k) => <li key={k}>{i.qty} × {i.name}{i.variant && ` (${i.variant})`}</li>)}</ul>
                  <p className="flex justify-between font-semibold pt-1 border-t"><span>Amount</span><span>{inr(o.grand_total)}{Number(o.paid_amount) > 0 && <span className="text-xs text-green-700 font-normal"> (paid {inr(o.paid_amount)})</span>}</span></p>
                </div>
              ) : <p className="text-sm text-slate-500">No active order on this table.</p>}
              <div className="grid grid-cols-2 gap-2">
                {!o && can('orders.create') && panel.status !== 'out_of_service' && <Button icon={Plus} className="col-span-2" size="lg" onClick={() => nav(`/app/pos?table=${panel.id}`)}>Start order</Button>}
                {o && can('orders.view') && <Button variant="secondary" icon={Eye} onClick={() => setOrderOpen(o.id)}>View order</Button>}
                {o && can('orders.create') && <Button variant="secondary" icon={Plus} onClick={() => nav(`/app/pos?order=${o.id}`)}>Add items</Button>}
                {o && can('orders.create') && panel.status !== 'bill_requested' && <Button variant="secondary" icon={ReceiptText} onClick={() => orderAction('request-bill', {}, 'Bill requested')}>Request bill</Button>}
                {o && can('billing.payment') && <Button icon={CreditCard} onClick={() => setDialog({ type: 'pay' })}>Complete payment</Button>}
                {o && can('floor.operate') && <Button variant="secondary" icon={ArrowRightLeft} onClick={() => setDialog({ type: 'transfer' })}>Transfer table</Button>}
                {o && can('floor.operate') && <Button variant="secondary" icon={Combine} onClick={() => setDialog({ type: 'merge' })}>Merge tables</Button>}
                {o && can('floor.operate') && <Button variant="secondary" icon={Split} onClick={async () => { const full = await api(`/cafe/orders/${o.id}/`); setDialog({ type: 'split', order: full, items: [] }) }}>Split table</Button>}
                {can('floor.operate') && <Button variant="secondary" icon={UserPlus} onClick={() => setDialog({ type: 'waiter' })}>Assign waiter</Button>}
                {!o && can('floor.operate') && <Button variant="secondary" icon={CalendarClock} onClick={() => setDialog({ type: 'reserve', form: { customer_name: '', phone: '', party_size: 2, reserved_for: '' } })}>Reserve table</Button>}
                {!o && can('floor.operate') && panel.status !== 'cleaning' && <Button variant="secondary" icon={Sparkles} onClick={() => tableAction('set-status', { status: 'cleaning' }, 'Marked cleaning')}>Mark cleaning</Button>}
                {!o && can('floor.operate') && panel.status !== 'available' && <Button variant="secondary" icon={CheckCircle2} onClick={() => tableAction('set-status', { status: 'available' }, 'Marked available')}>Mark available</Button>}
                {!o && can('floor.manage_layout') && panel.status !== 'out_of_service' && <Button variant="ghost" icon={AlertTriangle} onClick={() => tableAction('set-status', { status: 'out_of_service' }, 'Marked out of service')}>Out of service</Button>}
              </div>
            </div>
          )
        })()}
      </Drawer>
      <OrderPanel open={!!orderOpen} orderId={orderOpen} onClose={() => setOrderOpen(null)} onChanged={() => { versionRef.current = null; load() }} />
      {dialog?.type === 'pay' && panel?.order && <PayLoader orderId={panel.order.id} onClose={() => setDialog(null)} onPaid={() => { versionRef.current = null; load() }} />}
      <Modal open={dialog?.type === 'transfer'} onClose={() => setDialog(null)} title={`Move order to another table`} size="sm">
        <p className="text-sm text-slate-500 mb-3">Choose a free table. Items already on the bill keep their prices.</p>
        <div className="grid grid-cols-3 gap-2">{freeTables.map((t) => <Button key={t.id} variant="secondary" onClick={() => orderAction('transfer', { table: t.id }, `Moved to ${t.number}`)}>{t.number}</Button>)}</div>
        {freeTables.length === 0 && <p className="text-sm">No free tables.</p>}
      </Modal>
      <Modal open={dialog?.type === 'merge'} onClose={() => setDialog(null)} title={`Merge another table into ${panel?.number}`} size="sm">
        <p className="text-sm text-slate-500 mb-3">The other table's items move to this order and that table is freed.</p>
        <div className="grid grid-cols-3 gap-2">{busyTables.map((t) => <Button key={t.id} variant="secondary" onClick={() => orderAction('merge', { source_order: t.order.id }, `Merged ${t.number}`)}>{t.number}<span className="text-xs">#{t.order.number}</span></Button>)}</div>
        {busyTables.length === 0 && <p className="text-sm">No other tables with open orders.</p>}
      </Modal>
      <Modal open={dialog?.type === 'split'} onClose={() => setDialog(null)} title="Split table" footer={<Button disabled={!dialog?.items?.length || !dialog?.table} onClick={() => orderAction('split', { items: dialog.items, table: Number(dialog.table) }, 'Order split')}>Move selected items</Button>}>
        {dialog?.type === 'split' && <div className="space-y-3">
          <p className="text-sm text-slate-500">Select the items to move to a new bill on another table.</p>
          {dialog.order.items.filter((i) => !i.is_cancelled).map((i) => (
            <label key={i.id} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={dialog.items.includes(i.id)} onChange={(e) => setDialog({ ...dialog, items: e.target.checked ? [...dialog.items, i.id] : dialog.items.filter((x) => x !== i.id) })} />{i.quantity} × {i.product_name} · {inr(i.line_subtotal)}</label>))}
          <Field label="New table"><Select value={dialog.table || ''} onChange={(e) => setDialog({ ...dialog, table: e.target.value })} options={freeTables.map((t) => ({ value: t.id, label: t.number }))} placeholder="Choose a free table" /></Field>
        </div>}
      </Modal>
      <WaiterDialog open={dialog?.type === 'waiter'} onClose={() => setDialog(null)} onPick={(id) => { tableAction('assign-waiter', { waiter: id }, 'Waiter assigned'); setDialog(null) }} />
      <Modal open={dialog?.type === 'reserve'} onClose={() => setDialog(null)} title={`Reserve ${panel?.number}`} size="sm"
        footer={<Button onClick={async () => { try { await post('/cafe/reservations/', { ...dialog.form, table: panel.id, reserved_for: new Date(dialog.form.reserved_for).toISOString() }); toast.success('Reservation saved'); setDialog(null); versionRef.current = null; load() } catch (e) { toast.error(e) } }}>Save reservation</Button>}>
        {dialog?.type === 'reserve' && <div className="space-y-3">
          {['customer_name', 'phone'].map((k) => <Field key={k} label={label(k)}><Input value={dialog.form[k]} onChange={(e) => setDialog({ ...dialog, form: { ...dialog.form, [k]: e.target.value } })} /></Field>)}
          <Field label="Guests"><Input type="number" min="1" value={dialog.form.party_size} onChange={(e) => setDialog({ ...dialog, form: { ...dialog.form, party_size: e.target.value } })} /></Field>
          <Field label="Date & time"><Input type="datetime-local" value={dialog.form.reserved_for} onChange={(e) => setDialog({ ...dialog, form: { ...dialog.form, reserved_for: e.target.value } })} /></Field>
        </div>}
      </Modal>
      {floorOpen && <FloorDialog area={area} onClose={() => setFloorOpen(false)}
        onSaved={(a) => setData((d) => ({ ...d, areas: d.areas.map((x) => (x.id === a.id ? { ...x, ...a } : x)) }))} />}
    </div>
  )
}

function PayLoader({ orderId, onClose, onPaid }) {
  const [o, setO] = useState(null)
  useEffect(() => { api(`/cafe/orders/${orderId}/`).then(setO) }, [orderId])
  return <PaymentDialog order={o} open={!!o} onClose={onClose} onPaid={onPaid} />
}

export function WaiterDialog({ open, onClose, onPick }) {
  const [list, setList] = useState(null)
  useEffect(() => { if (open) api('/cafe/employees/', { params: { page_size: 200 } }).then((d) => setList(Array.isArray(d) ? d : d.results)).catch(() => setList([])) }, [open])
  return (
    <Modal open={open} onClose={onClose} title="Assign waiter" size="sm">
      {!list ? <Spinner /> : <div className="space-y-1">
        <Button variant="ghost" className="w-full justify-start" onClick={() => onPick(null)}>No waiter</Button>
        {list.filter((m) => m.is_active !== false).map((m) => <Button key={m.id} variant="secondary" className="w-full justify-start" onClick={() => onPick(m.id)}>{m.full_name || m.username} <span className="text-xs text-slate-500">({m.role_name})</span></Button>)}
      </div>}
    </Modal>
  )
}

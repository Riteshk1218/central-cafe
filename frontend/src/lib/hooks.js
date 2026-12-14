import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api'

// Load data from the API with loading/error state and a reload() function.
export function useApi(path, params, { enabled = true, interval } = {}) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(enabled)
  const key = JSON.stringify([path, params])
  const mounted = useRef(true)
  // A different endpoint returns differently shaped data: drop the old answer so pages never draw it with the new view.
  const [lastPath, setLastPath] = useState(path)
  if (path !== lastPath) { setLastPath(path); setData(null); setError(null) }
  const load = useCallback(async (silent = false) => {
    if (!enabled || !path) return
    if (!silent) setLoading(true)
    try {
      const d = await api(path, { params })
      if (mounted.current) { setData(d); setError(null) }
    } catch (e) {
      if (mounted.current) setError(e)
    } finally {
      if (mounted.current) setLoading(false)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, enabled])
  useEffect(() => {
    mounted.current = true
    load()
    let t
    if (interval) t = setInterval(() => { if (document.visibilityState === 'visible') load(true) }, interval)
    return () => { mounted.current = false; if (t) clearInterval(t) }
  }, [load, interval])
  return { data, error, loading, reload: load, setData }
}

export function useDebounced(value, ms = 300) {
  const [v, setV] = useState(value)
  useEffect(() => { const t = setTimeout(() => setV(value), ms); return () => clearTimeout(t) }, [value, ms])
  return v
}

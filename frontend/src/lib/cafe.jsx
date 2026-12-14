import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api } from './api'

// Backend-driven context: permissions + plan entitlements + visible modules.
// The UI uses it only to show/hide things; the backend enforces everything again.
const CafeCtx = createContext(null)

export function CafeProvider({ children }) {
  const [ctx, setCtx] = useState(null)
  const [error, setError] = useState(null)
  const load = useCallback(async () => {
    try { setCtx(await api('/cafe/context/')); setError(null) } catch (e) { setError(e) }
  }, [])
  useEffect(() => { load() }, [load])
  const can = (perm) => !!ctx?.permissions?.includes(perm)
  const feature = (key) => !!ctx?.entitlements?.[key]
  return <CafeCtx.Provider value={{ ctx, error, reload: load, can, feature }}>{children}</CafeCtx.Provider>
}

export const useCafe = () => useContext(CafeCtx)

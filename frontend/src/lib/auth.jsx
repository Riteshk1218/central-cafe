import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api, currentCafe, tokens } from './api'

const AuthCtx = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [ready, setReady] = useState(false)

  const loadMe = useCallback(async () => {
    if (!tokens.access && !tokens.refresh) { setUser(null); setReady(true); return null }
    try {
      const me = await api('/auth/me/', { cafe: false })
      setUser(me)
      const slugs = me.memberships.map((m) => m.cafe_slug)
      if (!slugs.includes(currentCafe.get())) currentCafe.set(slugs[0] || null)
      return me
    } catch {
      setUser(null)
      return null
    } finally {
      setReady(true)
    }
  }, [])

  useEffect(() => {
    loadMe()
    const onLogout = () => setUser(null)
    window.addEventListener('cc:logout', onLogout)
    return () => window.removeEventListener('cc:logout', onLogout)
  }, [loadMe])

  const login = async (login, password) => {
    const d = await api('/auth/login/', { method: 'POST', body: { login, password }, auth: false, cafe: false })
    tokens.set(d.access, d.refresh)
    setUser(d.user)
    currentCafe.set(d.user.memberships[0]?.cafe_slug || null)
    return d.user
  }
  const register = async (body) => {
    const d = await api('/auth/register/', { method: 'POST', body, auth: false, cafe: false })
    tokens.set(d.access, d.refresh)
    setUser(d.user)
    currentCafe.set(d.cafe.slug)
    return d
  }
  const logout = async () => {
    try { await api('/auth/logout/', { method: 'POST', body: { refresh: tokens.refresh }, cafe: false }) } catch { /* ignore */ }
    tokens.clear()
    currentCafe.set(null)
    setUser(null)
  }
  const switchCafe = (slug) => { currentCafe.set(slug); window.location.assign('/app') }

  return <AuthCtx.Provider value={{ user, ready, login, logout, register, reload: loadMe, switchCafe }}>{children}</AuthCtx.Provider>
}

export const useAuth = () => useContext(AuthCtx)

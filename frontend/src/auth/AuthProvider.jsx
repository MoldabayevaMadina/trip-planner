import { useCallback, useEffect, useMemo, useState } from 'react'
import { authService } from '../services'
import { AuthContext } from './AuthContext'
import { clearTokens, getAccessToken, getRefreshToken, setTokens } from './tokens'

/** Keeps the current user for the whole app and gives login / register / logout. */
export default function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  // a token is saved from the last visit: check whose it is before showing protected pages
  const [checking, setChecking] = useState(() => Boolean(getAccessToken()))

  useEffect(() => {
    if (!getAccessToken()) return
    authService.me()
      .then(setUser)
      .catch(() => {
        clearTokens()
        setUser(null)
      })
      .finally(() => setChecking(false))
  }, [])

  // api() fires this event when even the refresh token is no longer valid
  useEffect(() => {
    const onLogout = () => setUser(null)
    window.addEventListener('auth:logout', onLogout)
    return () => window.removeEventListener('auth:logout', onLogout)
  }, [])

  const login = useCallback(async (username, password) => {
    const tokens = await authService.login(username, password)
    setTokens(tokens)                    // { access, refresh }
    const me = await authService.me()
    setUser(me)
    return me
  }, [])

  const register = useCallback(async ({ username, email, password }) => {
    const data = await authService.register({ username, email, password })
    setTokens({ access: data.access, refresh: data.refresh })
    setUser(data.user)
    return data.user
  }, [])

  const logout = useCallback(async () => {
    const refresh = getRefreshToken()
    try {
      if (refresh) await authService.logout(refresh)   // the server revokes the refresh token
    } catch {
      // the token was already expired or the server is down: log out locally anyway
    } finally {
      clearTokens()
      setUser(null)
    }
  }, [])

  const value = useMemo(
    () => ({ user, setUser, checking, login, register, logout }),
    [user, checking, login, register, logout],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
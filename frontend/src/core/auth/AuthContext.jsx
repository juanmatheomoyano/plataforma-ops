import { createContext, useCallback, useEffect, useState } from "react"
import client, { clearTokens, getAccessToken, getRefreshToken, setTokens } from "@/core/api/client"
import { setSentryUser } from "@/core/observability"

export const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [isLoading, setIsLoading] = useState(true)

  useEffect(() => {
    // Attempt to restore session only if a token exists in memory
    if (!getAccessToken()) {
      setIsLoading(false)
      return
    }
    client
      .get("/auth/me")
      .then(({ data }) => { setUser(data); setSentryUser(data) })
      .catch(() => clearTokens())
      .finally(() => setIsLoading(false))
  }, [])

  const login = useCallback(async (username, password) => {
    const { data } = await client.post("/auth/login", { username, password })
    setTokens(data.access_token, data.refresh_token)
    setUser(data.user)
    setSentryUser(data.user)
  }, [])

  const logout = useCallback(async () => {
    try {
      const refreshToken = getRefreshToken()
      if (refreshToken) {
        await client.post("/auth/logout", { refresh_token: refreshToken })
      }
    } finally {
      clearTokens()
      setUser(null)
      setSentryUser(null)
    }
  }, [])

  // Mismo criterio que `require_role` del backend: autoriza el rol único (`user.role`).
  // Los roles v2 todavía no dan permisos; usarlos acá muestra pantallas que responden 403.
  const hasRole = useCallback(
    (requested) => !!user && requested.includes(user.role),
    [user]
  )

  return (
    <AuthContext.Provider
      value={{ user, isAuthenticated: !!user, isLoading, login, logout, hasRole }}
    >
      {children}
    </AuthContext.Provider>
  )
}

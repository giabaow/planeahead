import { useState } from 'react'
import type { ReactNode } from 'react'
import { AuthContext } from './AuthContext'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setTokenState] = useState<string | null>(
    localStorage.getItem('access_token')
  )

  function setToken(t: string | null) {
    if (t) {
      localStorage.setItem('access_token', t)
    } else {
      localStorage.removeItem('access_token')
    }
    setTokenState(t)
  }

  return (
    <AuthContext.Provider value={{ token, setToken, isAuthenticated: !!token }}>
      {children}
    </AuthContext.Provider>
  )
}
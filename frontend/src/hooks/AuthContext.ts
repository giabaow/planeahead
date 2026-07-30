// frontend/src/hooks/AuthContext.ts
import { createContext } from 'react'

export interface AuthContextType {
  token: string | null
  setToken: (t: string | null) => void
  isAuthenticated: boolean
}

export const AuthContext = createContext<AuthContextType | undefined>(undefined)
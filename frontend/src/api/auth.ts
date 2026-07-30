// frontend/src/api/auth.ts
import { api } from './client'

export async function login(email: string, password: string): Promise<string> {
  // Why URLSearchParams instead of JSON: our backend's /api/auth/login
  // endpoint uses FastAPI's OAuth2PasswordRequestForm, which expects
  // form-encoded data, not JSON. This has to match exactly or the
  // backend will reply 422 Unprocessable Entity.
  const body = new URLSearchParams()
  body.append('username', email)
  body.append('password', password)

  const res = await api.post('/api/auth/login', body, {
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
  })
  return res.data.access_token
}
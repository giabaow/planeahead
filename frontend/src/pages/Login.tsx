// frontend/src/pages/Login.tsx
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { login } from '../api/auth'
import { useAuth } from '../hooks/useAuth'

export default function Login() {
  const [email, setEmail] = useState('controller@aeroops.ai')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const { setToken } = useAuth()
  const navigate = useNavigate()

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setError('')
    try {
      const token = await login(email, password)
      setToken(token)
      navigate('/dashboard')
    } catch {
      setError('Login failed — check your email and password.')
    }
  }

  return (
    <div className="min-h-screen bg-slate-950 flex items-center justify-center">
      <form onSubmit={handleSubmit} className="bg-slate-900 p-8 rounded-lg w-96 space-y-4">
        <h1 className="text-slate-100 text-xl font-semibold">AeroOps AI — Sign In</h1>
        {error && <p className="text-red-400 text-sm">{error}</p>}
        <input
          className="w-full bg-slate-800 text-slate-100 p-2 rounded"
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="Email"
        />
        <input
          className="w-full bg-slate-800 text-slate-100 p-2 rounded"
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder="Password"
        />
        <button className="w-full bg-teal-600 hover:bg-teal-500 text-white p-2 rounded" type="submit">
          Sign In
        </button>
      </form>
    </div>
  )
}
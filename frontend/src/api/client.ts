// frontend/src/api/client.ts
import axios from 'axios'

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL,
})

// Automatically attach the JWT to every request, if we have one.
// Why: without this, you'd have to manually add the Authorization
// header in every single API call — one bug here breaks everything,
// so it's worth centralizing.
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})
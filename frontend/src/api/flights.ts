// frontend/src/api/flights.ts
import { api } from './client'

export interface LiveAircraft {
  icao24: string
  callsign: string
  latitude: number
  longitude: number
  altitude_m: number | null
  velocity_ms: number | null
  heading_deg: number | null
  on_ground: boolean
  has_open_hazard: boolean
}

export async function getLiveFlights(): Promise<LiveAircraft[]> {
  const res = await api.get('/api/flights/live')
  return res.data.aircraft
}
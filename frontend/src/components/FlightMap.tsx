// frontend/src/components/FlightMap.tsx
import { useEffect, useState } from 'react'
import { MapContainer, TileLayer, Marker, Popup } from 'react-leaflet'
import { getLiveFlights } from '../api/flights'
import type { LiveAircraft } from '../api/flights'
import { planeIcon } from './PlaneIcon'


const POLL_INTERVAL_MS = 15000 // 15s — respects OpenSky's rate limits, still feels "live"

export default function FlightMap() {
  const [aircraft, setAircraft] = useState<LiveAircraft[]>([])
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null)

  useEffect(() => {
    let cancelled = false

    async function poll() {
      try {
        const data = await getLiveFlights()
        if (!cancelled) {
          setAircraft(data)
          setLastUpdated(new Date())
        }
      } catch {
        // Why swallow the error here instead of showing a big red screen:
        // a single failed poll (e.g. OpenSky briefly rate-limited) shouldn't
        // wipe out the last-known-good map — we just try again next interval.
      }
    }

    poll()
    const id = setInterval(poll, POLL_INTERVAL_MS)
    return () => {
      cancelled = true
      clearInterval(id)
    }
  }, [])

  return (
    <div className="relative w-full h-[600px] rounded-lg overflow-hidden border border-slate-800">
      <MapContainer center={[50.0, 17.0]} zoom={5} style={{ height: '100%', width: '100%', background: '#0f172a' }}>
        <TileLayer
          url="https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png"
          attribution='&copy; OpenStreetMap contributors &copy; CARTO'
        />
        {aircraft.map((a) => (
          <Marker
            key={a.icao24}
            position={[a.latitude, a.longitude]}
            icon={planeIcon(a.heading_deg ?? 0, a.has_open_hazard)}
          >
            <Popup>
              <div className="text-sm">
                <strong>{a.callsign || a.icao24}</strong><br />
                Altitude: {a.altitude_m ? Math.round(a.altitude_m) : '—'} m<br />
                Speed: {a.velocity_ms ? Math.round(a.velocity_ms * 3.6) : '—'} km/h<br />
                {a.has_open_hazard && <span className="text-red-500 font-semibold">⚠ Open Safety Hazard</span>}
              </div>
            </Popup>
          </Marker>
        ))}
      </MapContainer>
      <div className="absolute bottom-2 right-2 bg-slate-900/80 text-slate-300 text-xs px-2 py-1 rounded">
        {aircraft.length} aircraft · updated {lastUpdated ? lastUpdated.toLocaleTimeString() : '—'}
      </div>
    </div>
  )
}
// frontend/src/components/PlaneIcon.ts
import L from 'leaflet'

export function planeIcon(headingDeg: number, isHazard: boolean): L.DivIcon {
  const color = isHazard ? '#ef4444' : '#2dd4bf' // red for hazard, teal otherwise — ADR-7 rule, again
  return L.divIcon({
    className: '',
    html: `
      <div style="transform: rotate(${headingDeg}deg); width: 20px; height: 20px;">
        <svg viewBox="0 0 24 24" fill="${color}" xmlns="http://www.w3.org/2000/svg">
          <path d="M12 2L4.5 20.29l.71.71L12 18l6.79 3 .71-.71z"/>
        </svg>
      </div>
    `,
    iconSize: [20, 20],
    iconAnchor: [10, 10],
  })
}
import type { Activity, CafeDetail } from '../api'
import { INTEREST_LABELS, label, PRICE_LABELS, STYLE_COLORS, STYLE_LABELS, VIBE_LABELS } from '../labels'

type Props = {
  cafe: CafeDetail
  activities: Activity[] | null
  interests: string[]
  radiusM: number
  onRadius: (m: number) => void
  onClose: () => void
}

export default function CafeCard({ cafe, activities, interests, radiusM, onRadius, onClose }: Props) {
  const directions = `https://www.openstreetmap.org/directions?engine=fossgis_osrm_foot&route=;${cafe.lat},${cafe.lon}`
  return (
    <aside className="card" aria-label={`Details for ${cafe.name}`}>
      <button className="close" type="button" onClick={onClose} aria-label="Close">×</button>
      <p className="eyebrow">
        <span className="swatch" style={{ background: STYLE_COLORS[cafe.style] }} />
        {label(STYLE_LABELS, cafe.style)} · {PRICE_LABELS[cafe.price_tier - 1]}
      </p>
      <h2>{cafe.name}</h2>
      {cafe.address && <p className="muted">{cafe.address}{cafe.locality ? `, ${cafe.locality}` : ''}</p>}
      <div className="chips small">
        {cafe.vibes.map((v) => <span key={v} className="chip static">{label(VIBE_LABELS, v)}</span>)}
      </div>
      {cafe.attr_source === 'rules' && (
        <p className="hint">Price and vibe are our best guess for now. Vibe voting is coming soon.</p>
      )}
      <div className="links">
        <a href={directions} target="_blank" rel="noreferrer">Walking directions</a>
        {cafe.website && <a href={cafe.website} target="_blank" rel="noreferrer">Website</a>}
      </div>

      <h3>
        Things to do nearby
        <select value={radiusM} onChange={(e) => onRadius(Number(e.target.value))} aria-label="Walking distance">
          <option value={500}>within 6 min</option>
          <option value={1000}>within 12 min</option>
          <option value={2000}>within 25 min</option>
        </select>
      </h3>
      {!interests.length && <p className="hint">Pick some hobbies on the left to tailor these.</p>}
      {activities === null ? (
        <p className="muted">Looking around…</p>
      ) : activities.length === 0 ? (
        <p className="muted">Nothing matching nearby. Try a longer walk or more hobbies.</p>
      ) : (
        <ol className="activities">
          {activities.map((a) => (
            <li key={a.id}>
              <strong>{a.name}</strong>
              <span className="muted">
                {a.interests.map((i) => label(INTEREST_LABELS, i)).join(' · ')} · {a.walk_min} min walk
              </span>
            </li>
          ))}
        </ol>
      )}
    </aside>
  )
}

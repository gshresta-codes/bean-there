import type { CafeQuery, Facets } from '../api'
import { INTEREST_LABELS, label, PRICE_LABELS, STYLE_COLORS, STYLE_LABELS, VIBE_LABELS } from '../labels'

type Props = {
  facets: Facets | null
  query: CafeQuery
  onQuery: (q: CafeQuery) => void
  interests: string[]
  onInterests: (i: string[]) => void
  shown: number
}

const toggle = (list: string[], key: string) => (list.includes(key) ? list.filter((k) => k !== key) : [...list, key])

function Chips({ options, selected, onToggle, labels, swatch }: {
  options: string[]
  selected: string[]
  onToggle: (key: string) => void
  labels: Record<string, string>
  swatch?: Record<string, string>
}) {
  return (
    <div className="chips">
      {options.map((key) => (
        <button
          key={key}
          type="button"
          className={`chip ${selected.includes(key) ? 'on' : ''}`}
          aria-pressed={selected.includes(key)}
          onClick={() => onToggle(key)}
        >
          {swatch && <span className="swatch" style={{ background: swatch[key] }} />}
          {label(labels, key)}
        </button>
      ))}
    </div>
  )
}

export default function Filters({ facets, query, onQuery, interests, onInterests, shown }: Props) {
  const keys = (rec?: Record<string, number>, order?: Record<string, string>) =>
    Object.keys(order ?? rec ?? {}).filter((k) => !rec || k in rec)

  return (
    <section className="filters" aria-label="Filters">
      <input
        className="search"
        type="search"
        placeholder="Search cafés by name…"
        value={query.q}
        onChange={(e) => onQuery({ ...query, q: e.target.value })}
      />

      <h3>Vibe</h3>
      <Chips
        options={keys(facets?.vibes, VIBE_LABELS)}
        selected={query.vibes}
        labels={VIBE_LABELS}
        onToggle={(k) => onQuery({ ...query, vibes: toggle(query.vibes, k) })}
      />

      <h3>Budget</h3>
      <div className="chips">
        {PRICE_LABELS.map((p, i) => (
          <button
            key={p}
            type="button"
            className={`chip ${query.priceMax === i + 1 ? 'on' : ''}`}
            aria-pressed={query.priceMax === i + 1}
            onClick={() => onQuery({ ...query, priceMax: query.priceMax === i + 1 ? null : i + 1 })}
          >
            up to {p}
          </button>
        ))}
      </div>

      <h3>Coffee style</h3>
      <Chips
        options={keys(facets?.styles, STYLE_LABELS)}
        selected={query.styles}
        labels={STYLE_LABELS}
        swatch={STYLE_COLORS}
        onToggle={(k) => onQuery({ ...query, styles: toggle(query.styles, k) })}
      />
      <label className="check">
        <input type="checkbox" checked={query.hideChains} onChange={(e) => onQuery({ ...query, hideChains: e.target.checked })} />
        Hide big chains
      </label>

      <h3>Your hobbies</h3>
      <p className="hint">We'll suggest things to do near the café you pick.</p>
      <Chips
        options={keys(facets?.interests, INTEREST_LABELS)}
        selected={interests}
        labels={INTEREST_LABELS}
        onToggle={(k) => onInterests(toggle(interests, k))}
      />

      <p className="count" aria-live="polite">
        {shown} café{shown === 1 ? '' : 's'} in view
      </p>
    </section>
  )
}

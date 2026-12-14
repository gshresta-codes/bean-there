import { useEffect, useMemo, useState } from 'react'
import { api, type Activity, type Cafe, type CafeDetail, type CafeQuery, type Facets } from './api'
import CafeCard from './components/CafeCard'
import Filters from './components/Filters'
import MapView from './components/MapView'

const INITIAL: CafeQuery = { styles: [], vibes: [], priceMax: null, hideChains: false, q: '' }

export default function App() {
  const [facets, setFacets] = useState<Facets | null>(null)
  const [query, setQuery] = useState<CafeQuery>(INITIAL)
  const [bbox, setBbox] = useState<CafeQuery['bbox']>()
  const [cafes, setCafes] = useState<Cafe[]>([])
  const [error, setError] = useState<string | null>(null)
  const [interests, setInterests] = useState<string[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [detail, setDetail] = useState<CafeDetail | null>(null)
  const [activities, setActivities] = useState<Activity[] | null>(null)
  const [radiusM, setRadiusM] = useState(1000)

  useEffect(() => {
    api.facets().then(setFacets, (e) => setError(String(e)))
  }, [])

  // Re-query cafés when the map moves or a filter changes; debounced, newest request wins.
  useEffect(() => {
    if (!bbox) return
    const ctrl = new AbortController()
    const t = setTimeout(() => {
      api.cafes({ ...query, bbox }, ctrl.signal).then(
        (rows) => {
          setCafes(rows)
          setError(null)
        },
        (e) => e.name !== 'AbortError' && setError(String(e)),
      )
    }, 200)
    return () => {
      clearTimeout(t)
      ctrl.abort()
    }
  }, [query, bbox])

  useEffect(() => {
    setDetail(null)
    if (selectedId) api.cafe(selectedId).then(setDetail, (e) => setError(String(e)))
  }, [selectedId])

  useEffect(() => {
    setActivities(null)
    if (!selectedId) return
    let live = true
    api.nearby(selectedId, interests, radiusM).then(
      (rows) => live && setActivities(rows),
      (e) => setError(String(e)),
    )
    return () => {
      live = false
    }
  }, [selectedId, interests, radiusM])

  const selectedCafe = useMemo(() => detail ?? cafes.find((c) => c.id === selectedId) ?? null, [detail, cafes, selectedId])

  return (
    <div className="app">
      <header className="sidebar">
        <h1>
          <span aria-hidden>☕</span> Coffee Crawl
        </h1>
        <p className="tagline">Find a café that fits your vibe, then something fun to do around the corner.</p>
        <Filters
          facets={facets}
          query={query}
          onQuery={setQuery}
          interests={interests}
          onInterests={setInterests}
          shown={cafes.length}
        />
        {error && <p className="error" role="alert">Couldn't reach the API: {error}</p>}
        <footer className="muted small">
          Toronto · places from <a href="https://overturemaps.org" target="_blank" rel="noreferrer">Overture Maps</a>
        </footer>
      </header>
      <main className="stage">
        <MapView
          cafes={cafes}
          activities={activities ?? []}
          selected={selectedCafe}
          onSelect={setSelectedId}
          onBoundsChange={setBbox}
        />
        {detail && (
          <CafeCard
            cafe={detail}
            activities={activities}
            interests={interests}
            radiusM={radiusM}
            onRadius={setRadiusM}
            onClose={() => setSelectedId(null)}
          />
        )}
      </main>
    </div>
  )
}

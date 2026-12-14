import * as maplibregl from 'maplibre-gl'
import type { GeoJSONSource, LngLatBoundsLike } from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import { useEffect, useRef, useState } from 'react'
import type { Activity, Cafe } from '../api'
import { STYLE_COLORS } from '../labels'

// maplibre-gl 6 looks for its worker next to its own module file, which a bundler moves.
// Let Vite bundle the worker and tell maplibre where it ended up.
maplibregl.setWorkerUrl(workerUrl)

const MAP_STYLE = 'https://tiles.openfreemap.org/styles/positron'
const TORONTO: [number, number] = [-79.392, 43.655]

type Props = {
  cafes: Cafe[]
  activities: Activity[]
  selected: Cafe | null
  onSelect: (id: string | null) => void
  onBoundsChange: (bbox: [number, number, number, number]) => void
}

const styleColor: maplibregl.ExpressionSpecification = [
  'match',
  ['get', 'style'],
  ...Object.entries(STYLE_COLORS).flat(),
  '#78716c',
] as unknown as maplibregl.ExpressionSpecification

function points<T extends { lon: number; lat: number }>(items: T[], props: (t: T) => Record<string, unknown>) {
  return {
    type: 'FeatureCollection' as const,
    features: items.map((t) => ({
      type: 'Feature' as const,
      geometry: { type: 'Point' as const, coordinates: [t.lon, t.lat] },
      properties: props(t),
    })),
  }
}

export default function MapView({ cafes, activities, selected, onSelect, onBoundsChange }: Props) {
  const container = useRef<HTMLDivElement>(null)
  const map = useRef<maplibregl.Map | null>(null)
  const [ready, setReady] = useState(false)
  const callbacks = useRef({ onSelect, onBoundsChange })
  callbacks.current = { onSelect, onBoundsChange }

  useEffect(() => {
    const m = new maplibregl.Map({
      container: container.current!,
      style: MAP_STYLE,
      center: TORONTO,
      zoom: 13.5,
      minZoom: 10,
      attributionControl: { compact: true, customAttribution: 'Places © <a href="https://overturemaps.org">Overture Maps</a>' },
    })
    map.current = m
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    m.addControl(new maplibregl.GeolocateControl({ positionOptions: { enableHighAccuracy: true } }), 'top-right')

    const emitBounds = () => {
      const b = m.getBounds()
      callbacks.current.onBoundsChange([b.getWest(), b.getSouth(), b.getEast(), b.getNorth()])
    }

    m.on('load', () => {
      const empty = { type: 'FeatureCollection' as const, features: [] }
      m.addSource('cafes', { type: 'geojson', data: empty })
      m.addSource('activities', { type: 'geojson', data: empty })
      m.addSource('links', { type: 'geojson', data: empty })

      m.addLayer({
        id: 'links',
        type: 'line',
        source: 'links',
        paint: { 'line-color': '#0f766e', 'line-width': 1.5, 'line-dasharray': [2, 2], 'line-opacity': 0.7 },
      })
      m.addLayer({
        id: 'cafes',
        type: 'circle',
        source: 'cafes',
        paint: {
          'circle-color': styleColor,
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 11, 3, 14, 6, 17, 10],
          'circle-stroke-color': '#fff',
          'circle-stroke-width': 1.5,
          'circle-opacity': ['case', ['==', ['get', 'style'], 'chain'], 0.6, 0.95],
        },
      })
      m.addLayer({
        id: 'cafe-selected',
        type: 'circle',
        source: 'cafes',
        filter: ['==', ['get', 'id'], ''],
        paint: { 'circle-radius': 14, 'circle-color': 'rgba(0,0,0,0)', 'circle-stroke-color': '#1c1917', 'circle-stroke-width': 3 },
      })
      m.addLayer({
        id: 'activities',
        type: 'circle',
        source: 'activities',
        paint: { 'circle-radius': 7, 'circle-color': '#14b8a6', 'circle-stroke-color': '#fff', 'circle-stroke-width': 2 },
      })
      m.addLayer({
        id: 'activity-labels',
        type: 'symbol',
        source: 'activities',
        layout: {
          'text-field': ['get', 'name'],
          'text-size': 12,
          'text-offset': [0, 1.2],
          'text-anchor': 'top',
          'text-font': ['Noto Sans Regular'],
          'text-max-width': 10,
        },
        paint: { 'text-color': '#115e59', 'text-halo-color': '#fff', 'text-halo-width': 1.5 },
      })

      m.on('click', 'cafes', (e) => {
        const id = e.features?.[0]?.properties?.id as string | undefined
        if (id) callbacks.current.onSelect(id)
      })
      m.on('click', (e) => {
        if (!m.queryRenderedFeatures(e.point, { layers: ['cafes', 'activities'] }).length) callbacks.current.onSelect(null)
      })

      const hover = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 10 })
      for (const layer of ['cafes', 'activities']) {
        m.on('mouseenter', layer, (e) => {
          m.getCanvas().style.cursor = 'pointer'
          const f = e.features?.[0]
          if (f) hover.setLngLat(e.lngLat).setText(String(f.properties?.name ?? '')).addTo(m)
        })
        m.on('mouseleave', layer, () => {
          m.getCanvas().style.cursor = ''
          hover.remove()
        })
      }

      setReady(true)
      emitBounds()
    })
    m.on('moveend', emitBounds)
    return () => m.remove()
  }, [])

  useEffect(() => {
    if (!ready) return
    const src = map.current!.getSource('cafes') as GeoJSONSource
    src.setData(points(cafes, (c) => ({ id: c.id, name: c.name, style: c.style })))
  }, [cafes, ready])

  useEffect(() => {
    if (!ready) return
    const m = map.current!
    m.setFilter('cafe-selected', ['==', ['get', 'id'], selected?.id ?? ''])
    ;(m.getSource('activities') as GeoJSONSource).setData(points(activities, (a) => ({ id: a.id, name: a.name })))
    ;(m.getSource('links') as GeoJSONSource).setData({
      type: 'FeatureCollection',
      features: selected
        ? activities.map((a) => ({
            type: 'Feature',
            geometry: { type: 'LineString', coordinates: [[selected.lon, selected.lat], [a.lon, a.lat]] },
            properties: {},
          }))
        : [],
    })
  }, [activities, selected, ready])

  useEffect(() => {
    if (!ready || !selected) return
    const m = map.current!
    if (activities.length) {
      const lons = [selected.lon, ...activities.map((a) => a.lon)]
      const lats = [selected.lat, ...activities.map((a) => a.lat)]
      const bounds: LngLatBoundsLike = [
        [Math.min(...lons), Math.min(...lats)],
        [Math.max(...lons), Math.max(...lats)],
      ]
      m.fitBounds(bounds, { padding: { top: 80, bottom: 80, left: 80, right: 80 }, maxZoom: 16, duration: 800 })
    } else {
      m.easeTo({ center: [selected.lon, selected.lat], zoom: Math.max(m.getZoom(), 15), duration: 800 })
    }
  }, [selected, activities, ready])

  return <div ref={container} className="map" aria-label="Map of cafés" />
}

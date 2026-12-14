export type Cafe = {
  id: string
  name: string
  address: string | null
  locality: string | null
  style: string
  price_tier: number
  vibes: string[]
  attr_source: string
  lon: number
  lat: number
}

export type CafeDetail = Cafe & { website: string | null; category: string; confidence: number }

export type Activity = {
  id: string
  name: string
  category: string
  address: string | null
  interests: string[]
  lon: number
  lat: number
  distance_m: number
  walk_min: number
}

export type Facets = {
  styles: Record<string, number>
  vibes: Record<string, number>
  prices: Record<string, number>
  interests: Record<string, number>
}

export type CafeQuery = {
  bbox?: [number, number, number, number]
  styles: string[]
  vibes: string[]
  priceMax: number | null
  hideChains: boolean
  q: string
}

async function get<T>(path: string, params: Record<string, string | number | boolean | undefined> = {}, signal?: AbortSignal): Promise<T> {
  const qs = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== '' && v !== false) qs.set(k, String(v))
  }
  const res = await fetch(`/api${path}${qs.size ? `?${qs}` : ''}`, { signal })
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`)
  return res.json() as Promise<T>
}

export const api = {
  facets: () => get<Facets>('/filters'),
  cafes: (q: CafeQuery, signal?: AbortSignal) =>
    get<Cafe[]>(
      '/cafes',
      {
        bbox: q.bbox?.map((n) => n.toFixed(5)).join(','),
        style: q.styles.join(','),
        vibe: q.vibes.join(','),
        price_max: q.priceMax ?? undefined,
        hide_chains: q.hideChains,
        q: q.q.trim(),
      },
      signal,
    ),
  cafe: (id: string) => get<CafeDetail>(`/cafes/${encodeURIComponent(id)}`),
  nearby: (id: string, interests: string[], radiusM: number) =>
    get<Activity[]>(`/cafes/${encodeURIComponent(id)}/nearby`, {
      interests: interests.join(','),
      radius_m: radiusM,
    }),
}

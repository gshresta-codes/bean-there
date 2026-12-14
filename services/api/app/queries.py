"""SQL used by the API. Kept in one place so it is easy to read and test."""

HEALTH = "SELECT count(*) AS places FROM places"

FILTER_COUNTS = """
SELECT 'style' AS facet, style AS value, count(*) AS n FROM places WHERE kind = 'cafe' GROUP BY style
UNION ALL
SELECT 'price', price_tier::text, count(*) FROM places WHERE kind = 'cafe' GROUP BY price_tier
UNION ALL
SELECT 'vibe', v, count(*) FROM places, unnest(vibes) v WHERE kind = 'cafe' GROUP BY v
UNION ALL
SELECT 'interest', i, count(*) FROM places, unnest(interests) i WHERE kind = 'activity' GROUP BY i
"""

_CAFE_COLUMNS = """
id, name, address, locality, style, price_tier, vibes, attr_source,
ST_X(geom::geometry) AS lon, ST_Y(geom::geometry) AS lat
"""

SEARCH_CAFES = f"""
SELECT {_CAFE_COLUMNS}
FROM places
WHERE kind = 'cafe'
  AND (NOT %(has_bbox)s OR geom && ST_MakeEnvelope(%(west)s, %(south)s, %(east)s, %(north)s, 4326)::geography)
  AND (cardinality(%(styles)s::text[]) = 0 OR style = ANY(%(styles)s::text[]))
  AND vibes @> %(vibes)s::text[]
  AND (%(price_max)s::int IS NULL OR price_tier <= %(price_max)s::int)
  AND (NOT %(hide_chains)s OR style <> 'chain')
  AND (%(q)s::text IS NULL OR name ILIKE %(q)s::text)
ORDER BY confidence DESC, id
LIMIT %(limit)s
"""

GET_CAFE = f"""
SELECT {_CAFE_COLUMNS}, website, category, confidence
FROM places WHERE kind = 'cafe' AND id = %(id)s
"""

NEARBY_ACTIVITIES = """
WITH c AS (SELECT geom FROM places WHERE id = %(id)s)
SELECT p.id, p.name, p.category, p.address, p.interests,
       ST_X(p.geom::geometry) AS lon, ST_Y(p.geom::geometry) AS lat,
       round(ST_Distance(p.geom, c.geom))::int AS distance_m
FROM places p, c
WHERE p.kind = 'activity'
  AND ST_DWithin(p.geom, c.geom, %(radius)s)
  AND (cardinality(%(interests)s::text[]) = 0 OR p.interests && %(interests)s::text[])
ORDER BY distance_m, p.id
LIMIT %(limit)s * 4
"""

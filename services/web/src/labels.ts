export const STYLE_LABELS: Record<string, string> = {
  independent: 'Independent café',
  espresso_bar: 'Espresso bar',
  roastery: 'Roastery',
  bakery_cafe: 'Bakery café',
  bubble_tea: 'Bubble tea',
  tea_house: 'Tea house',
  hk_style: 'HK-style café',
  chain: 'Big chain',
}

// Marker colours per style. Chains are muted so local spots stand out.
export const STYLE_COLORS: Record<string, string> = {
  independent: '#b45309',
  espresso_bar: '#7c2d12',
  roastery: '#9f1239',
  bakery_cafe: '#d97706',
  bubble_tea: '#7c3aed',
  tea_house: '#15803d',
  hk_style: '#0e7490',
  chain: '#a8a29e',
}

export const VIBE_LABELS: Record<string, string> = {
  cozy: '🛋️ Cozy',
  study_friendly: '💻 Study-friendly',
  social: '🗣️ Social',
  aesthetic: '📸 Aesthetic',
  specialty: '☕ Coffee nerd',
  quick_grab: '⚡ Quick grab',
}

export const INTEREST_LABELS: Record<string, string> = {
  art: '🎨 Art',
  books: '📚 Books',
  music: '🎶 Music',
  nature: '🌳 Nature',
  games: '🕹️ Games',
  crafts: '🧶 Crafts',
  thrifting: '🛍️ Thrifting',
  film_and_theatre: '🎭 Film & theatre',
  history: '🏛️ History',
  active: '🛹 Active',
}

export const PRICE_LABELS = ['$', '$$', '$$$']

export const label = (map: Record<string, string>, key: string) => map[key] ?? key.replaceAll('_', ' ')

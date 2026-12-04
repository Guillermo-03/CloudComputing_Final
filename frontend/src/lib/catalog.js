// Enum values and labels shared by forms, filters and the mock API (see docs/api.md).

export const CATEGORIES = [
  { value: 'top', label: 'Tops', single: 'Top' },
  { value: 'bottom', label: 'Bottoms', single: 'Bottom' },
  { value: 'dress', label: 'Dresses', single: 'Dress' },
  { value: 'outerwear', label: 'Outerwear', single: 'Outerwear' },
  { value: 'shoes', label: 'Shoes', single: 'Shoes' },
  { value: 'accessory', label: 'Accessories', single: 'Accessory' },
]
export const CATEGORY_VALUES = CATEGORIES.map((c) => c.value)
export const categoryLabel = (v) => CATEGORIES.find((c) => c.value === v)?.single ?? v

export const AVAILABILITY = [
  { value: 'available', label: 'Available', short: 'Ready' },
  { value: 'laundry', label: 'In laundry', short: 'Laundry' },
  { value: 'unavailable', label: 'Unavailable', short: 'Away' },
]
export const AVAILABILITY_VALUES = AVAILABILITY.map((a) => a.value)
export const availabilityLabel = (v) => AVAILABILITY.find((a) => a.value === v)?.label ?? v

export const WARMTH_LABELS = ['Very light', 'Light', 'Medium', 'Warm', 'Very warm']
export const FORMALITY_LABELS = ['Very casual', 'Casual', 'Smart casual', 'Business', 'Formal']

export const TAG_SOURCES = ['manual', 'link', 'photo']

export const OCCASIONS = ['casual', 'work', 'dinner', 'date', 'workout', 'outdoors']

export const PRESET_COLORS = [
  { hex: '#111111', name: 'Black' },
  { hex: '#ffffff', name: 'White' },
  { hex: '#f3ead8', name: 'Cream' },
  { hex: '#8a8d91', name: 'Grey' },
  { hex: '#1f2a44', name: 'Navy' },
  { hex: '#2b3a55', name: 'Denim' },
  { hex: '#6b8cae', name: 'Light blue' },
  { hex: '#c8b28e', name: 'Beige' },
  { hex: '#8b5a2b', name: 'Brown' },
  { hex: '#a2412a', name: 'Rust' },
  { hex: '#b22234', name: 'Red' },
  { hex: '#e8a0a8', name: 'Pink' },
  { hex: '#e3b23c', name: 'Mustard' },
  { hex: '#4b5d3a', name: 'Olive' },
  { hex: '#2f6b4f', name: 'Green' },
  { hex: '#6b4c8a', name: 'Purple' },
]

export const colorName = (hex) =>
  PRESET_COLORS.find((c) => c.hex === hex?.toLowerCase())?.name ?? hex

/** Perceived brightness check: pale colors get a border and a dark check mark. */
export function isLight(hex) {
  const n = parseInt(hex.slice(1), 16)
  const [r, g, b] = [(n >> 16) & 255, (n >> 8) & 255, n & 255]
  return 0.299 * r + 0.587 * g + 0.114 * b > 186
}

export const AVAILABILITY_TONE = { available: 'success', laundry: 'info', unavailable: 'neutral' }

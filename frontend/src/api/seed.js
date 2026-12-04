// Seeded closet for mock mode. Fixed IDs so links survive reloads.
const RAW = [
  ['Grey crewneck sweater', 'top', ['#8a8d91'], 4, 2, 'Uniqlo', 'available'],
  ['White oxford shirt', 'top', ['#ffffff'], 2, 4, 'J.Crew', 'available'],
  ['Black linen tee', 'top', ['#111111'], 1, 1, 'COS', 'available'],
  ['Breton striped top', 'top', ['#f3ead8', '#1f2a44'], 2, 2, 'Saint James', 'laundry'],
  ['Rust merino turtleneck', 'top', ['#a2412a'], 4, 3, 'Everlane', 'available'],
  ['Slim fit jeans', 'bottom', ['#2b3a55'], 3, 2, "Levi's", 'available'],
  ['Pleated wool trousers', 'bottom', ['#3a3a3c'], 3, 4, 'Arket', 'available'],
  ['Beige chinos', 'bottom', ['#c8b28e'], 2, 3, 'Banana Republic', 'available'],
  ['Olive cargo shorts', 'bottom', ['#4b5d3a'], 1, 1, 'Patagonia', 'unavailable'],
  ['Floral midi dress', 'dress', ['#e8a0a8', '#2f6b4f'], 2, 3, 'Reformation', 'available'],
  ['Little black dress', 'dress', ['#111111'], 2, 5, 'Theory', 'available'],
  ['Camel wool coat', 'outerwear', ['#b98a5a'], 5, 4, 'Mango', 'available'],
  ['Denim trucker jacket', 'outerwear', ['#6b8cae'], 3, 2, "Levi's", 'available'],
  ['Navy rain shell', 'outerwear', ['#1f2a44'], 3, 1, "Arc'teryx", 'available'],
  ['White leather sneakers', 'shoes', ['#ffffff', '#d9d9d9'], 2, 2, 'Common Projects', 'available'],
  ['Brown chelsea boots', 'shoes', ['#8b5a2b'], 4, 3, 'Blundstone', 'available'],
  ['Black loafers', 'shoes', ['#111111'], 2, 4, 'G.H. Bass', 'available'],
  ['Trail running shoes', 'shoes', ['#e3b23c', '#3a3a3c'], 2, 1, 'Salomon', 'laundry'],
  ['Mustard knit beanie', 'accessory', ['#e3b23c'], 4, 1, 'Carhartt', 'available'],
  ['Silk patterned scarf', 'accessory', ['#6b4c8a', '#f3ead8'], 3, 4, 'Hermès', 'available'],
  ['Tan leather tote', 'accessory', ['#b98a5a'], 1, 3, 'Madewell', 'available'],
]

export function seedItems(now = Date.now()) {
  return RAW.map(([name, category, colors, warmth, formality, brand, availability], i) => {
    const t = new Date(now - i * 36e5 * 7).toISOString()
    return {
      id: `00000000-0000-4000-8000-${String(i + 1).padStart(12, '0')}`,
      name,
      category,
      colors,
      warmth,
      formality,
      brand,
      source_url: null,
      image_key: null,
      image_url: null,
      availability,
      tag_source: 'manual',
      created_at: t,
      updated_at: t,
    }
  })
}

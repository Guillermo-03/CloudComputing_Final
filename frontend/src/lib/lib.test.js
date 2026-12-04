import { describe, expect, it } from 'vitest'
import { fitWithin } from './image.js'
import { normalizeItem, validateItem } from './validation.js'

const valid = { name: 'Grey sweater', category: 'top', colors: ['#8a8d91'], warmth: 4, formality: 2 }

describe('validateItem', () => {
  it('accepts a valid item', () => {
    expect(validateItem(valid)).toEqual({})
  })

  it('flags each API rule', () => {
    const errors = validateItem({
      name: ' ',
      category: 'hat',
      colors: [],
      warmth: 6,
      formality: 2.5,
      brand: 'x'.repeat(61),
      source_url: 'http://insecure.example',
    })
    expect(Object.keys(errors).sort()).toEqual(['brand', 'category', 'colors', 'formality', 'name', 'source_url', 'warmth'])
  })

  it('limits colors to 1-5 lowercase hex values', () => {
    expect(validateItem({ ...valid, colors: Array(6).fill('#000000') }).colors).toBeTruthy()
    expect(validateItem({ ...valid, colors: ['#ABCDEF'] }).colors).toBeTruthy()
    expect(validateItem({ ...valid, colors: ['red'] }).colors).toBeTruthy()
  })

  it('checks only present fields when partial', () => {
    expect(validateItem({ availability: 'laundry' }, { partial: true })).toEqual({})
    expect(validateItem({ availability: 'lost' }, { partial: true }).availability).toBeTruthy()
  })

  it('normalizes form values into an API body', () => {
    expect(normalizeItem({ name: '  Tee ', colors: ['#ABCDEF'], warmth: '3', brand: ' ', source_url: '' })).toEqual({
      name: 'Tee',
      colors: ['#abcdef'],
      warmth: 3,
      brand: null,
      source_url: null,
    })
  })
})

describe('fitWithin', () => {
  it('scales the longest edge down to 1024 px and keeps the aspect ratio', () => {
    expect(fitWithin(4032, 3024)).toEqual({ width: 1024, height: 768 })
    expect(fitWithin(3000, 4000)).toEqual({ width: 768, height: 1024 })
  })
  it('never upscales', () => {
    expect(fitWithin(800, 600)).toEqual({ width: 800, height: 600 })
  })
})

import '@testing-library/jest-dom/vitest'
import { afterEach } from 'vitest'
import { cleanup } from '@testing-library/react'

window.scrollTo = () => {} // jsdom doesn't implement it

afterEach(() => {
  cleanup()
  sessionStorage.clear()
  localStorage.clear()
})

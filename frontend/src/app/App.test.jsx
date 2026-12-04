import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { createMockAuth } from '../auth/mock.js'
import { App } from './App.jsx'

describe('App routing with mock auth', () => {
  it('redirects a signed-out user from a protected route to landing', async () => {
    window.location.hash = '#/saved'
    render(<App auth={createMockAuth()} />)
    expect(await screen.findByRole('heading', { level: 1, name: /get dressed/i })).toBeInTheDocument()
    expect(window.location.hash).toBe('#/')
  })

  it('signs in to the closet and signs out back to landing', async () => {
    window.location.hash = '#/'
    render(<App auth={createMockAuth()} />)
    await userEvent.click(screen.getAllByRole('button', { name: /^sign in$/i })[0])
    expect(await screen.findByRole('heading', { name: /your pieces/i })).toBeInTheDocument()
    expect(await screen.findByText('Grey crewneck sweater', {}, { timeout: 3000 })).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: /account menu/i }))
    await userEvent.click(screen.getByRole('menuitem', { name: /sign out/i }))
    expect(await screen.findByRole('heading', { level: 1, name: /get dressed/i })).toBeInTheDocument()
  })
})

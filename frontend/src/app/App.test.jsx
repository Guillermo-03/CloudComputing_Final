import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import { AUTH_EXPIRED_EVENT } from '../auth/events.js'
import { createMockAuth } from '../auth/mock.js'
import { App } from './App.jsx'

const landingHeading = () => screen.findByRole('heading', { level: 1, name: /get dressed/i })

async function signIn() {
  render(<App auth={createMockAuth()} />)
  await userEvent.click(screen.getAllByRole('button', { name: /^sign in$/i })[0])
}

describe('App with mock auth and mock API', () => {
  beforeEach(() => {
    window.history.replaceState(null, '', '/')
  })

  it('shows the landing page when signed out', async () => {
    render(<App auth={createMockAuth()} />)
    expect(await landingHeading()).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /my closet/i })).not.toBeInTheDocument()
  })

  it('renders the closet and the Today panel together when signed in', async () => {
    await signIn()
    expect(await screen.findByRole('heading', { name: /my closet/i })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /what to wear today/i })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /today/i })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tab', { name: /saved/i })).toHaveAttribute('aria-selected', 'false')
    expect(await screen.findByText('Grey crewneck sweater', {}, { timeout: 3000 })).toBeInTheDocument()
    expect(window.location.pathname).toBe('/')
    expect(window.location.hash).toBe('')
  })

  it('selecting a piece switches the panel without changing the URL', async () => {
    await signIn()
    const name = await screen.findByText('Grey crewneck sweater', {}, { timeout: 3000 })
    const card = name.closest('article')
    await userEvent.click(within(card).getAllByRole('button')[0])

    const panel = screen.getByRole('complementary')
    expect(await within(panel).findByRole('heading', { level: 2, name: 'Grey crewneck sweater' })).toHaveFocus()
    expect(within(panel).getByRole('button', { name: /edit tags/i })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /what to wear today/i })).not.toBeInTheDocument()
    expect(card).toHaveClass('is-selected')
    expect(window.location.pathname).toBe('/')
    expect(window.location.hash).toBe('')

    // Escape closes the item and returns to the previous tab.
    await userEvent.keyboard('{Escape}')
    expect(await screen.findByRole('heading', { name: /what to wear today/i })).toBeInTheDocument()
    expect(card).not.toHaveClass('is-selected')
  })

  it('opens Add from the + button and goes back to Today', async () => {
    await signIn()
    await userEvent.click(await screen.findByRole('button', { name: /add a piece/i }))
    expect(await screen.findByRole('heading', { level: 2, name: /add a piece/i })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /paste a link/i })).toHaveAttribute('aria-selected', 'true')
    await userEvent.click(screen.getByRole('button', { name: /back to today/i }))
    expect(await screen.findByRole('heading', { name: /what to wear today/i })).toBeInTheDocument()
  })

  it('signs out, and an expired session also returns to landing', async () => {
    await signIn()
    await screen.findByRole('heading', { name: /my closet/i })
    await userEvent.click(screen.getByRole('button', { name: /account menu/i }))
    await userEvent.click(screen.getByRole('menuitem', { name: /sign out/i }))
    expect(await landingHeading()).toBeInTheDocument()

    await userEvent.click(screen.getAllByRole('button', { name: /^sign in$/i })[0])
    await screen.findByRole('heading', { name: /my closet/i })
    window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT))
    expect(await landingHeading()).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent(/session ended/i)
  })
})

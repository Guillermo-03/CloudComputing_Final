import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../ui/Toast.jsx'
import { OutfitCard } from './OutfitCard.jsx'

const outfit = {
  id: 'o-1',
  request_id: 'r-1',
  position: 1,
  item_ids: ['a'],
  items: [{ id: 'a', name: 'White tee', category: 'top', colors: ['#ffffff'], image_url: null }],
  reason: 'Light and easy for a warm day.',
  saved: false,
  created_at: '2026-12-04T18:00:00Z',
}

function renderCard(client, props = {}) {
  return render(
    <ToastProvider>
      <OutfitCard outfit={outfit} client={client} {...props} />
    </ToastProvider>,
  )
}

describe('OutfitCard', () => {
  it('sends one save event on a double click', async () => {
    let resolve
    const client = { postEvent: vi.fn(() => new Promise((r) => (resolve = r))) }
    renderCard(client)
    const save = screen.getByRole('button', { name: /save/i })
    await userEvent.dblClick(save)
    expect(client.postEvent).toHaveBeenCalledTimes(1)
    expect(client.postEvent.mock.calls[0][0]).toMatchObject({ type: 'save', outfit_id: 'o-1' })
    expect(client.postEvent.mock.calls[0][0].client_event_id).toMatch(/^[0-9a-f-]{36}$/)
    resolve({ id: 'e', duplicate: false })
    await waitFor(() => expect(screen.getByRole('button', { name: /saved/i })).toHaveAttribute('aria-pressed', 'true'))
  })

  it('shows the reason and the backup label when the fallback was used', () => {
    renderCard({ postEvent: vi.fn() }, { fallback: true })
    expect(screen.getByText(outfit.reason)).toBeInTheDocument()
    expect(screen.getByText(/backup pick/i)).toBeInTheDocument()
  })

  it('opens a piece and highlights its pieces while hovered', async () => {
    const onOpenItem = vi.fn()
    const onHighlight = vi.fn()
    renderCard({ postEvent: vi.fn() }, { onOpenItem, onHighlight })
    await userEvent.hover(screen.getByRole('article'))
    expect(onHighlight).toHaveBeenLastCalledWith(['a'])
    await userEvent.click(screen.getByRole('button', { name: /open white tee/i }))
    expect(onOpenItem).toHaveBeenCalledWith(outfit.items[0])
    await userEvent.unhover(screen.getByRole('article'))
    expect(onHighlight).toHaveBeenLastCalledWith(null)
  })
})

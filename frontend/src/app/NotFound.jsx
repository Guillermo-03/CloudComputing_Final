import { Button } from '../ui/Button.jsx'
import { EmptyState } from '../ui/EmptyState.jsx'

export function NotFound() {
  return (
    <main className="page page--center" id="main">
      <EmptyState icon="search" title="This page wandered off" action={<Button to="/">Back to start</Button>}>
        <p>The link may be old, or the piece was removed.</p>
      </EmptyState>
    </main>
  )
}

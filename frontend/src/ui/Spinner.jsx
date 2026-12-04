export function Spinner({ size = 20, label = 'Loading', inline = false }) {
  return (
    <span className={`spinner ${inline ? 'spinner--inline' : ''}`} role={inline ? undefined : 'status'}>
      <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">
        <circle cx="12" cy="12" r="9.5" fill="none" stroke="currentColor" strokeWidth="2.5" opacity="0.2" />
        <path d="M21.5 12A9.5 9.5 0 0 0 12 2.5" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />
      </svg>
      {!inline && <span className="sr-only">{label}</span>}
    </span>
  )
}

export function PageLoader({ label = 'Loading' }) {
  return (
    <div className="page-loader">
      <Spinner size={28} label={label} />
    </div>
  )
}

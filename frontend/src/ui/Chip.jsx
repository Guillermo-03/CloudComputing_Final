/** Toggle chip. Pass `selected` for a pressed state; omit onClick for a static tag. */
export function Chip({ selected, onClick, children, count, className = '', ...rest }) {
  if (!onClick) {
    return <span className={`chip chip--static ${className}`}>{children}</span>
  }
  return (
    <button
      type="button"
      className={`chip ${selected ? 'chip--selected' : ''} ${className}`}
      aria-pressed={selected}
      onClick={onClick}
      {...rest}
    >
      {children}
      {count !== undefined && <span className="chip__count">{count}</span>}
    </button>
  )
}

export function Badge({ tone = 'neutral', children, className = '' }) {
  return <span className={`badge badge--${tone} ${className}`}>{children}</span>
}

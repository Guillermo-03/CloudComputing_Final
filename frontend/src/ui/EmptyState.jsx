import { Icon } from './Icon.jsx'

export function EmptyState({ icon = 'hanger', title, children, action, tone = 'neutral' }) {
  return (
    <div className={`empty empty--${tone}`}>
      <div className="empty__art" aria-hidden="true">
        <Icon name={icon} size={30} strokeWidth={1.5} />
      </div>
      <h2 className="empty__title">{title}</h2>
      {children && <div className="empty__body">{children}</div>}
      {action && <div className="empty__action">{action}</div>}
    </div>
  )
}

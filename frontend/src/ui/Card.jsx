export function Card({ as: Tag = 'div', padded = true, interactive = false, className = '', children, ...rest }) {
  const cls = ['card', padded && 'card--padded', interactive && 'card--interactive', className].filter(Boolean).join(' ')
  return (
    <Tag className={cls} {...rest}>
      {children}
    </Tag>
  )
}

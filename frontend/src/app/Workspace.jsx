import { useCallback, useEffect, useRef, useState } from 'react'
import { AddPiecePanel } from '../closet/AddPiecePanel.jsx'
import { ClosetPane } from '../closet/ClosetPane.jsx'
import { useCloset } from '../closet/ClosetStore.jsx'
import { ItemPanel } from '../closet/ItemPanel.jsx'
import { SavedPanel } from '../outfits/SavedPanel.jsx'
import { TodayPanel, initialTodayState } from '../outfits/TodayPanel.jsx'
import { Icon } from '../ui/Icon.jsx'
import { AppHeader } from './Header.jsx'

const TABS = [
  { id: 'today', label: 'Today', icon: 'sparkle' },
  { id: 'saved', label: 'Saved', icon: 'bookmark' },
]
const TITLES = { add: 'Add a piece', item: 'Piece details' }

function PanelTabs({ view, onSelect }) {
  const refs = useRef({})
  const onKeyDown = (e) => {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return
    const next = view === 'today' ? 'saved' : 'today'
    onSelect(next)
    refs.current[next]?.focus()
  }
  return (
    <div className="panel-tabs" role="tablist" aria-label="Outfits">
      {TABS.map((t) => {
        const selected = view === t.id
        return (
          <button
            key={t.id}
            ref={(el) => (refs.current[t.id] = el)}
            type="button"
            role="tab"
            id={`ptab-${t.id}`}
            aria-selected={selected}
            aria-controls="panel-body"
            tabIndex={selected || (view !== 'today' && view !== 'saved' && t.id === 'today') ? 0 : -1}
            className={`panel-tabs__tab ${selected ? 'is-active' : ''}`}
            onClick={() => onSelect(t.id)}
            onKeyDown={onKeyDown}
          >
            <Icon name={t.icon} size={16} />
            {t.label}
          </button>
        )
      })}
    </div>
  )
}

/**
 * The signed-in app: the closet on the left, one panel on the right
 * (Today | Saved | Add piece | Item details). On phones the two become tabs.
 */
export function Workspace() {
  const closet = useCloset()
  const [panel, setPanel] = useState({ view: 'today', itemId: null, from: 'today' })
  const [mobileTab, setMobileTab] = useState('closet') // closet | panel
  const [highlight, setHighlight] = useState(null) // Set of item ids, from a hovered outfit
  const [today, setToday] = useState(initialTodayState)
  const lastTab = useRef('today')
  const headingRef = useRef(null)
  const scrollRef = useRef(null)

  const { view, itemId, from } = panel
  const isTab = view === 'today' || view === 'saved'

  const show = useCallback((next) => {
    if (next.view === 'today' || next.view === 'saved') lastTab.current = next.view
    setPanel({ itemId: null, ...next, from: lastTab.current })
    setHighlight(null)
  }, [])
  const back = useCallback(() => show({ view: lastTab.current }), [show])
  const openItem = useCallback(
    (item) => {
      show({ view: 'item', itemId: item.id })
      setMobileTab('panel')
    },
    [show],
  )
  const openAdd = useCallback(() => {
    show({ view: 'add' })
    setMobileTab('panel')
  }, [show])
  const onSaved = useCallback(
    (item) => {
      closet.add(item) // straight into the grid, no refetch
      show({ view: 'item', itemId: item.id })
    },
    [closet, show],
  )
  const onHighlight = useCallback((ids) => setHighlight(ids && ids.length ? new Set(ids) : null), [])

  const scrollTop = useCallback(() => {
    scrollRef.current?.scrollTo?.({ top: 0 })
    window.scrollTo?.({ top: 0 })
  }, [])

  // New panel content: scroll it to the top and move focus to its heading.
  const panelKey = `${view}:${itemId || ''}`
  const shownKey = useRef(panelKey)
  useEffect(() => {
    if (shownKey.current === panelKey) return
    shownKey.current = panelKey
    scrollTop()
    headingRef.current?.focus({ preventScroll: true })
  }, [panelKey, scrollTop])

  // Switching phone tabs starts at the top of the page.
  useEffect(() => {
    window.scrollTo?.({ top: 0 })
  }, [mobileTab])

  // Escape closes Add and Item, unless a dialog or menu is handling it.
  useEffect(() => {
    if (isTab) return undefined
    const onKey = (e) => {
      if (e.key !== 'Escape' || e.defaultPrevented) return
      if (document.querySelector('dialog[open], .user-menu__panel')) return
      back()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [isTab, back])

  const headingProps = { ref: headingRef, tabIndex: -1, className: 'panel__title', id: 'panel-title' }
  const dateLabel = new Date().toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })
  const selectedItem = view === 'item' ? closet.items?.find((i) => i.id === itemId) : null

  return (
    <div className={`ws ws--show-${mobileTab}`}>
      <a
        className="skip-link"
        href="#panel-body"
        onClick={(e) => {
          e.preventDefault()
          setMobileTab('panel')
          headingRef.current?.focus()
        }}
      >
        Skip to outfits
      </a>
      <AppHeader onHome={() => show({ view: 'today' })} />

      <div className="ws__body">
        <div className="ws__col ws__col--closet" id="closet-col">
          <ClosetPane
            selectedId={view === 'item' ? itemId : null}
            highlightIds={highlight}
            onSelect={openItem}
            onAdd={openAdd}
          />
        </div>

        <aside className="ws__col ws__col--panel panel" id="panel-col" aria-labelledby="panel-title" ref={scrollRef}>
          <div className="panel__bar">
            <PanelTabs view={view} onSelect={(id) => show({ view: id })} />
            {!isTab && (
              <div className="panel__titlebar">
                <button type="button" className="panel__back" onClick={back} aria-label={`Back to ${from === 'saved' ? 'Saved' : 'Today'}`}>
                  <Icon name="chevronLeft" size={20} />
                </button>
                <h2 {...headingProps}>
                  {view === 'item' && selectedItem ? selectedItem.name : TITLES[view]}
                </h2>
                <button type="button" className="panel__close" onClick={back} aria-label="Close" title="Close (Esc)">
                  <Icon name="x" size={18} />
                </button>
              </div>
            )}
          </div>

          <div
            className="panel__body"
            id="panel-body"
            key={panelKey}
            role={isTab ? 'tabpanel' : 'region'}
            aria-labelledby={isTab ? `ptab-${view}` : 'panel-title'}
          >
            {view === 'today' && (
              <>
                <div className="panel__intro">
                  <p className="eyebrow">{dateLabel}</p>
                  <h2 {...headingProps}>What to wear today</h2>
                  <p className="pane-sub">Outfits from your available pieces, matched to the weather.</p>
                </div>
                <TodayPanel state={today} setState={setToday} onOpenItem={openItem} onHighlight={onHighlight} onAdd={openAdd} />
              </>
            )}
            {view === 'saved' && (
              <>
                <div className="panel__intro">
                  <p className="eyebrow">Saved</p>
                  <h2 {...headingProps}>Looks you loved</h2>
                </div>
                <SavedPanel onOpenItem={openItem} onHighlight={onHighlight} onToday={() => show({ view: 'today' })} />
              </>
            )}
            {view === 'add' && <AddPiecePanel onSaved={onSaved} onStepChange={scrollTop} />}
            {view === 'item' && <ItemPanel itemId={itemId} onDeleted={() => show({ view: 'today' })} onModeChange={scrollTop} />}
          </div>
        </aside>
      </div>

      <nav className="ws-tabbar" aria-label="Workspace">
        <div role="tablist" aria-label="Workspace sections" className="ws-tabbar__list">
          {[
            { id: 'closet', label: 'Closet', icon: 'hanger', controls: 'closet-col' },
            { id: 'panel', label: 'Outfits', icon: 'sparkle', controls: 'panel-col' },
          ].map((t) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={mobileTab === t.id}
              aria-controls={t.controls}
              className={`ws-tabbar__tab ${mobileTab === t.id ? 'is-active' : ''}`}
              onClick={() => setMobileTab(t.id)}
            >
              <Icon name={t.icon} size={22} />
              <span>{t.label}</span>
            </button>
          ))}
        </div>
      </nav>
    </div>
  )
}

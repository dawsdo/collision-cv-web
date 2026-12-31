import type { KeyboardEvent } from 'react'

interface Tab<T extends string> {
  id: T
  label: string
}

interface TabsProps<T extends string> {
  label: string
  tabs: Tab<T>[]
  active: T
  /** Id of the element that shows the active tab's content. */
  panelId: string
  onChange: (id: T) => void
}

export default function Tabs<T extends string>({ label, tabs, active, panelId, onChange }: TabsProps<T>) {
  // Standard tab keys: Tab reaches the active tab, the arrows move between tabs.
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.altKey || e.ctrlKey || e.metaKey) return // browser shortcuts, such as Alt+Left
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key]
    if (step === undefined) return
    e.preventDefault()
    const index = tabs.findIndex(tab => tab.id === active)
    const next = (index + step + tabs.length) % tabs.length
    onChange(tabs[next].id)
    e.currentTarget.querySelectorAll('button')[next].focus()
  }

  return (
    <div className="tabs" role="tablist" aria-label={label} onKeyDown={onKeyDown}>
      {tabs.map(tab => (
        <button
          key={tab.id}
          id={`tab-${tab.id}`}
          role="tab"
          aria-selected={active === tab.id}
          aria-controls={panelId}
          tabIndex={active === tab.id ? 0 : -1}
          className={`tabs__tab${active === tab.id ? ' tabs__tab--active' : ''}`}
          onClick={() => onChange(tab.id)}
        >
          {tab.label}
        </button>
      ))}
    </div>
  )
}

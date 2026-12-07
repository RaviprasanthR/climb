import { NavLink } from 'react-router'

export interface PageTab {
  to: string
  label: string
  dot?: boolean // something new since the tab was last open
}

/** Tabs that are addresses: each tab is a link, the open one is underlined (Home, Settings). */
export function PageTabs({ label, tabs }: { label: string; tabs: readonly PageTab[] }) {
  return (
    <nav aria-label={label} className="flex flex-wrap gap-2 border-b border-divider">
      {tabs.map((tab) => (
        <NavLink
          key={tab.to}
          to={tab.to}
          end
          className={({ isActive }) =>
            `-mb-px border-b-2 px-3 py-2 text-sm font-medium ${
              isActive
                ? 'border-link text-foreground'
                : 'border-transparent text-muted-small hover:text-link'
            }`
          }
        >
          {tab.label}
          {tab.dot && (
            <>
              <span
                aria-hidden="true"
                className="ml-1.5 inline-block size-2 rounded-full bg-danger align-middle"
              />
              <span className="sr-only"> (new)</span>
            </>
          )}
        </NavLink>
      ))}
    </nav>
  )
}

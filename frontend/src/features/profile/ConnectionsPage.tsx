import { Users } from 'lucide-react'
import { Section } from '@/features/jobs/Section'
import { LinkedinImport } from './LinkedinImport'

/** Profile tab: bring in your LinkedIn connections as contacts at the companies on your list. */
export function ConnectionsPage() {
  return (
    <section className="max-w-2xl space-y-6">
      <h1 className="text-2xl font-semibold">Connections</h1>
      <Section
        title="Import from LinkedIn"
        hint="People who work at a company on your Companies list become its contacts; everyone else is left out. Importing the same file again adds nobody twice. The file is read on this computer and never sent to AI."
        icon={Users}
        as="h2"
      >
        <div className="text-sm">
          <p>Use the file exactly as LinkedIn gives it:</p>
          <ol className="mt-1 list-decimal space-y-0.5 pl-5">
            <li>
              On LinkedIn, open{' '}
              <strong>Me → Settings &amp; Privacy → Data privacy → Get a copy of your data</strong>.
            </li>
            <li>
              Choose <strong>Connections</strong> only and request the archive. LinkedIn emails you
              a download link, usually within minutes.
            </li>
            <li>
              Download and unzip it, then choose <strong>Connections.csv</strong> below. Don’t open
              and re-save it in a spreadsheet first.
            </li>
          </ol>
          <p className="mt-1 text-muted-small">
            Climb keeps each person’s name, profile link, company and position. Email addresses and
            connection dates in the file are not kept.
          </p>
        </div>
        <LinkedinImport />
      </Section>
    </section>
  )
}

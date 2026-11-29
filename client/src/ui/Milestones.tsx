import { useEffect, useState } from 'react'
import { Modal } from './Modal'

type Milestone = { day: number; time: number; [k: string]: unknown }

const SPECIES: Record<string, string> = { frog: 'the frog', bird: 'a songbird', rabbit: 'the rabbit' }

function describe(what: string, m: Milestone): string {
  const label = what.charAt(0).toUpperCase() + what.slice(1)
  if (typeof m.species === 'string') return `${label}: ${SPECIES[m.species] ?? m.species}`
  if (typeof m.title === 'string') return `${label}: “${m.title}”`
  if (typeof m.thing === 'string') return `${label}: ${m.thing}`
  if (typeof m.item === 'string') return `${label}: ${m.item.replace('_', ' ')}`
  return label
}

/** The firsts in his life, plus downloads of everything for research. */
export function Milestones({ onClose }: { onClose: () => void }) {
  const [list, setList] = useState<[string, Milestone][] | null>(null)
  useEffect(() => {
    fetch('/api/milestones')
      .then((r) => r.json())
      .then((m: Record<string, Milestone>) =>
        setList(Object.entries(m).sort((a, b) => a[1].day - b[1].day || a[1].time - b[1].time)),
      )
      .catch(() => setList([]))
  }, [])

  return (
    <Modal title="His life" onClose={onClose}>
      {list === null && <div className="muted">Loading…</div>}
      {list?.length === 0 && <div className="muted">No milestones yet. He's just getting started.</div>}
      <ol className="milestones">
        {list?.map(([what, m]) => (
          <li key={what}>
            <span className="day">Day {m.day}</span>
            {describe(what, m)}
          </li>
        ))}
      </ol>
      <div className="downloads">
        <span className="muted">For research:</span>
        <a href="/api/export" download="turtle-life.json">
          Everything (JSON)
        </a>
        <a href="/api/export/mood.csv" download="turtle-mood.csv">
          Feelings by hour (CSV)
        </a>
      </div>
    </Modal>
  )
}

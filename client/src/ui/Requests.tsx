import { useEffect, useState } from 'react'
import type { RequestView } from '../net/connection'
import { useWorld } from '../state/world'
import { Modal } from './Modal'

const STATUS: Record<RequestView['status'], string> = {
  open: 'waiting for you',
  approved: 'you said yes',
  declined: 'you said no',
}

/**
 * His requests and your answers. A yes brings the thing into his world; a no is a small
 * disappointment. Your note is something he keeps and remembers. It never changes his mood.
 */
export function Requests({ onClose }: { onClose: () => void }) {
  const [list, setList] = useState<RequestView[] | null>(null)
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const openId = useWorld((s) => s.openRequest?.id ?? null)

  const load = () =>
    fetch('/api/requests')
      .then((r) => r.json())
      .then(setList)
      .catch(() => setList([]))

  useEffect(() => {
    load()
  }, [openId])

  const answer = async (id: string, approve: boolean) => {
    setBusy(true)
    setError(null)
    try {
      const r = await fetch(`/api/requests/${id}/decision`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ approve, message: note.trim() || null }),
      })
      if (!r.ok) throw new Error((await r.json()).detail ?? r.statusText)
      setNote('')
      await load()
    } catch (e) {
      setError(String(e instanceof Error ? e.message : e))
    } finally {
      setBusy(false)
    }
  }

  const open = list?.find((r) => r.status === 'open')
  const past = list?.filter((r) => r.status !== 'open') ?? []

  return (
    <Modal title="His requests" onClose={onClose}>
      {list === null && <div className="muted">Loading…</div>}
      {list?.length === 0 && (
        <div className="muted">
          He hasn't asked for anything yet. He only asks for things he can't make himself, and
          only when something in his life makes him want them.
        </div>
      )}

      {open && (
        <div className="request open">
          <div className="request-thing">He's asking for {open.thing}</div>
          <blockquote>“{open.text}”</blockquote>
          <div className="muted">Asked on day {open.askedDay}</div>
          <textarea
            value={note}
            maxLength={500}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Write him a note (optional). He'll remember it."
            rows={3}
          />
          <div className="row">
            <button className="on" disabled={busy} onClick={() => answer(open.id, true)}>
              Yes, add it to his world
            </button>
            <button disabled={busy} onClick={() => answer(open.id, false)}>
              Not now
            </button>
          </div>
          {error && <div className="error">{error}</div>}
        </div>
      )}

      {past.length > 0 && (
        <div className="request-history">
          {past.map((r) => (
            <div className="request" key={r.id}>
              <div className="request-thing">
                {r.thing} <span className={`status ${r.status}`}>{STATUS[r.status]}</span>
              </div>
              <blockquote>“{r.text}”</blockquote>
              {r.reply && <div className="reply">Your note: {r.reply}</div>}
              <div className="muted">
                Asked day {r.askedDay}
                {r.decidedDay != null && ` · answered day ${r.decidedDay}`}
              </div>
            </div>
          ))}
        </div>
      )}
    </Modal>
  )
}

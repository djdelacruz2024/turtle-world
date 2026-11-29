import { useEffect, useRef, useState } from 'react'
import { drawPainting, type PaintingView } from '../art/paint'
import { useWorld } from '../state/world'

function Canvas({ p }: { p: PaintingView }) {
  const ref = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const ctx = ref.current?.getContext('2d')
    if (ctx) drawPainting(ctx, p.spec)
  }, [p])
  return <canvas ref={ref} width={240} height={180} />
}

function moodWord(mood: number): string {
  if (mood > 0.45) return 'cheerful'
  if (mood > 0.15) return 'content'
  if (mood > -0.15) return 'so-so'
  return 'down'
}

/** Every painting he's made, newest first, with how he felt making it. */
export function Gallery({ onClose }: { onClose: () => void }) {
  const [paintings, setPaintings] = useState<PaintingView[] | null>(null)
  const latest = useWorld((s) => s.latestPainting)

  useEffect(() => {
    let alive = true
    fetch('/api/paintings?limit=120')
      .then((r) => r.json())
      .then((list: PaintingView[]) => alive && setPaintings(list))
      .catch(() => alive && setPaintings([]))
    return () => {
      alive = false
    }
  }, [latest])

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal panel" onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <span className="feel-label">His gallery</span>
          <button onClick={onClose}>Close</button>
        </div>
        {paintings === null && <div className="muted">Loading…</div>}
        {paintings?.length === 0 && (
          <div className="muted">No paintings yet. He'll paint when he feels like it.</div>
        )}
        <div className="gallery">
          {paintings?.map((p) => (
            <figure key={p.id}>
              <Canvas p={p} />
              <figcaption>
                <strong>{p.title}</strong>
                <span>
                  Day {p.day} · felt {moodWord(p.feelings.mood)} · painting {p.skill}
                </span>
              </figcaption>
            </figure>
          ))}
        </div>
      </div>
    </div>
  )
}

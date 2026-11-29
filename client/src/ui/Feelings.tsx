import type { EmotionName, NeedName } from '../net/connection'
import { useWorld } from '../state/world'

const EMOTION_LABEL: Record<EmotionName, string> = {
  joy: 'Joy',
  sadness: 'Sadness',
  curiosity: 'Curiosity',
  boredom: 'Boredom',
  loneliness: 'Loneliness',
  pride: 'Pride',
  frustration: 'Frustration',
  calm: 'Calm',
  nervousness: 'Nervous',
}

const POSITIVE = new Set<EmotionName>(['joy', 'curiosity', 'pride', 'calm'])

const NEED_LABEL: Record<NeedName, string> = {
  energy: 'Energy',
  social: 'Company',
  novelty: 'Novelty',
  comfort: 'Comfort',
}

function Bar({ value, tone }: { value: number; tone: 'good' | 'bad' | 'need' }) {
  return (
    <span className="bar">
      <span className={`fill ${tone}`} style={{ width: `${Math.round(value * 100)}%` }} />
    </span>
  )
}

/** How he feels and why, straight from his inner life on the server. */
export function Feelings() {
  const inner = useWorld((s) => s.inner)
  const activity = useWorld((s) => s.activity)
  if (!inner) return null

  const emotions = (Object.entries(inner.emotions) as [EmotionName, number][])
    .filter(([, v]) => v >= 0.08)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 5)
  const mood = inner.mood
  const going = inner.doing?.phase === 'going'

  return (
    <div className="panel feelings">
      <div className="feel-head">
        <span className="feel-label">Feeling {inner.moodLabel}</span>
        <span className="mood" title={`mood ${mood.toFixed(2)}`}>
          <span
            className={`mood-dot ${mood >= 0 ? 'good' : 'bad'}`}
            style={{ left: `${50 + mood * 50}%` }}
          />
        </span>
      </div>

      <div className="doing">
        {going ? '→ ' : ''}
        {activity}
        {inner.doing && <div className="why">because: {inner.doing.reason}</div>}
      </div>

      <div className="rows">
        {emotions.map(([k, v]) => (
          <div className="row-item" key={k}>
            <span>{EMOTION_LABEL[k]}</span>
            <Bar value={v} tone={POSITIVE.has(k) ? 'good' : 'bad'} />
          </div>
        ))}
      </div>

      <div className="rows needs">
        {(Object.entries(inner.needs) as [NeedName, number][]).map(([k, v]) => (
          <div className="row-item" key={k}>
            <span>{NEED_LABEL[k]}</span>
            <Bar value={v} tone="need" />
          </div>
        ))}
      </div>

      {Object.keys(inner.skills).length > 0 && (
        <div className="skills">
          {Object.entries(inner.skills).map(([h, lvl]) => (
            <span className="chip" key={h}>
              {h} {lvl}
            </span>
          ))}
        </div>
      )}
    </div>
  )
}

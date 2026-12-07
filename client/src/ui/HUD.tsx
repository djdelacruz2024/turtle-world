import { formatClock, sunElevation } from '../sim/clock'
import { EXPRESSIONS } from '../sim/expressions'
import { WEATHERS } from '../sim/weather'
import { useState } from 'react'
import { REAL_TIME_SCALE, useWorld } from '../state/world'
import { Gallery } from './Gallery'
import { Milestones } from './Milestones'
import { Requests } from './Requests'

const SPEEDS: [string, number][] = [
  ['⏸', 0],
  ['1×', REAL_TIME_SCALE],
  ['10×', REAL_TIME_SCALE * 10],
  ['60×', REAL_TIME_SCALE * 60],
]

const WEATHER_ICON = { clear: '☀️', cloudy: '☁️', rain: '🌧️' } as const

/** "claude-haiku-5-5" -> "Haiku 5.5" */
function modelName(id?: string): string {
  const m = id?.match(/^claude-([a-z]+)-(\d+)-(\d+)$/)
  return m ? `${m[1][0].toUpperCase()}${m[1].slice(1)} ${m[2]}.${m[3]}` : (id ?? 'AI')
}

function usd(n: number, digits: number): string {
  return `$${n.toFixed(digits)}`
}

export function HUD() {
  // Select coarse values so the HUD re-renders a few times per game minute, not every frame.
  const clock = useWorld((s) => formatClock(s.day, s.timeOfDay))
  const hour = useWorld((s) => Math.floor(s.timeOfDay * 4) / 4)
  const weather = useWorld((s) => s.weather)
  const night = useWorld((s) => sunElevation(s.timeOfDay) < -0.05)
  const autoWeather = useWorld((s) => s.autoWeather)
  const timeScale = useWorld((s) => s.timeScale)
  const activity = useWorld((s) => s.activity)
  const status = useWorld((s) => s.status)
  const name = useWorld((s) => s.name)
  const mind = useWorld((s) => s.mind)
  const [open, setOpen] = useState<'gallery' | 'requests' | 'life' | null>(null)
  const asking = useWorld((s) => s.openRequest)
  const autonomous = useWorld((s) => s.inner?.autonomous ?? true)
  const { setTimeScale, setTimeOfDay, setWeather, setAutoWeather, setAutonomy, showExpression, playEmote } =
    useWorld.getState()

  return (
    <>
      <div className="panel status">
        <div className="title">🐢 {name ?? 'Turtle World'}</div>
        <div className="clock">
          {clock} <span title={weather}>{night && weather === 'clear' ? '🌙' : WEATHER_ICON[weather]}</span>
        </div>
        <div className="activity">{activity}</div>
        <div className={`conn ${status}`}>
          {status === 'online' ? '● World server connected' : status === 'connecting' ? '○ Connecting to world server…' : '○ World server offline · retrying'}
        </div>
        <div className="brain">
          {mind?.status === 'ai'
            ? `Mind: AI (${modelName(mind.model)}) · ${usd(mind.spentToday, 3)} today · ${usd(mind.spentMonth, 2)} of ${usd(mind.monthlyCap ?? 5, 0)} this month`
            : `Mind: ${mind?.status ?? 'instincts only'}`}
        </div>
      </div>

      <div className="panel places">
        <button onClick={() => setOpen('gallery')}>🖼 Gallery</button>
        <button className={asking ? 'asking' : ''} onClick={() => setOpen('requests')}>
          📬 Requests{asking ? ' · 1 new' : ''}
        </button>
        <button onClick={() => setOpen('life')}>⭐ His life</button>
      </div>
      {open === 'gallery' && <Gallery onClose={() => setOpen(null)} />}
      {open === 'requests' && <Requests onClose={() => setOpen(null)} />}
      {open === 'life' && <Milestones onClose={() => setOpen(null)} />}

      <div className="panel controls">
        <section>
          <label>Lives on his own</label>
          <div className="row">
            <button className={autonomous ? 'on' : ''} onClick={() => setAutonomy(true)}>
              On
            </button>
            <button className={!autonomous ? 'on' : ''} onClick={() => setAutonomy(false)}>
              Off
            </button>
          </div>
        </section>
        <section>
          <label>Time</label>
          <div className="row">
            {SPEEDS.map(([label, scale]) => (
              <button
                key={label}
                className={Math.abs(timeScale - scale) < 1e-9 ? 'on' : ''}
                onClick={() => setTimeScale(scale)}
              >
                {label}
              </button>
            ))}
          </div>
          <input
            type="range"
            min={0}
            max={23.75}
            step={0.25}
            value={hour}
            onChange={(e) => setTimeOfDay(Number(e.target.value))}
            aria-label="Time of day"
          />
        </section>
        <section>
          <label>Weather</label>
          <div className="row">
            <button className={autoWeather ? 'on' : ''} onClick={() => setAutoWeather(!autoWeather)}>
              Auto
            </button>
            {WEATHERS.map((w) => (
              <button
                key={w}
                className={!autoWeather && weather === w ? 'on' : ''}
                onClick={() => setWeather(w)}
                title={w}
              >
                {WEATHER_ICON[w]}
              </button>
            ))}
          </div>
        </section>
        <section>
          <label>Face</label>
          <div className="row wrap">
            {EXPRESSIONS.map((e) => (
              <button key={e} onClick={() => showExpression(e)}>
                {e}
              </button>
            ))}
            <button onClick={() => playEmote('hop')}>hop!</button>
          </div>
        </section>
      </div>

      <div className="panel hint">
        Click ground to walk · click things to interact · drag to orbit · scroll to zoom
        <br />
        WASD / arrows to drive · Shift to run · Space to hop
      </div>
    </>
  )
}

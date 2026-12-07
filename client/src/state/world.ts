import { create } from 'zustand'
import {
  Connection,
  type Command,
  type CompanionView,
  type ConnectionStatus,
  defaultServerUrl,
  type InnerView,
  type MindView,
  type Outfit,
  type RequestView,
  type ServerMessage,
  type StateMessage,
  type SurpriseView,
} from '../net/connection'
import type { EmoteKind, Expression, Pose } from '../sim/expressions'
import { wrapAngle } from '../sim/math'
import type { TurtleBody, Vec2 } from '../sim/motion'
import type { WorldObject } from '../sim/objects'
import type { Weather } from '../sim/weather'

/**
 * The browser's view of the world.
 *
 * The server is the authority: it simulates the world and streams snapshots ~10x/second.
 * This store mirrors those snapshots and smooths the turtle's motion between them so he
 * moves at the display's frame rate. Commands go to the server; nothing here changes the
 * world directly.
 */

export const REAL_TIME_SCALE = 1 / 60

export interface Emote {
  kind: EmoteKind
  elapsed: number
  duration: number
}

interface WorldState {
  status: ConnectionStatus
  lastError: string | null

  day: number
  timeOfDay: number
  timeScale: number
  weather: Weather
  autoWeather: boolean
  overcast: number

  /** Smoothed body used for rendering. */
  body: TurtleBody
  /** Latest authoritative body and when it arrived (performance.now ms). */
  server: { body: TurtleBody; at: number } | null
  target: Vec2 | null
  emote: Emote | null
  expression: Expression
  pose: Pose | null
  activity: string
  inner: InnerView | null
  surprises: SurpriseView[]
  companions: CompanionView[]
  outfit: Outfit
  latestPainting: string | null
  openRequest: RequestView | null
  name: string | null
  thought: { text: string; seq: number } | null
  mind: MindView | null

  objects: WorldObject[]

  connect: () => () => void
  send: (cmd: Command) => void
  receive: (msg: ServerMessage) => void
  /** Per-frame smoothing between server snapshots. */
  interpolate: (dt: number) => void

  walkTo: (p: Vec2) => void
  visit: (obj: WorldObject) => void
  playEmote: (kind: EmoteKind) => void
  showExpression: (e: Expression, seconds?: number) => void
  setTimeScale: (scale: number) => void
  setTimeOfDay: (hours: number) => void
  setWeather: (w: Weather, instant?: boolean) => void
  setAutoWeather: (on: boolean) => void
  setAutonomy: (on: boolean) => void
}

let connection: Connection | null = null

function applyState(msg: StateMessage, prev: WorldState): Partial<WorldState> {
  const now = performance.now()
  return {
    day: msg.day,
    timeOfDay: msg.timeOfDay,
    timeScale: msg.timeScale,
    weather: msg.weather,
    autoWeather: msg.autoWeather,
    overcast: msg.overcast,
    server: { body: msg.body, at: now },
    // First snapshot: start exactly where the server says.
    body: prev.server ? prev.body : { ...msg.body },
    target: msg.target,
    emote: msg.emote,
    expression: msg.expression,
    pose: msg.pose,
    activity: msg.activity,
    inner: msg.inner,
    surprises: msg.surprises,
    companions: msg.companions ?? [],
    // Keep the same object when nothing changed, so the turtle's hat doesn't re-render 10x/s.
    outfit:
      msg.outfit && JSON.stringify(msg.outfit) !== JSON.stringify(prev.outfit) ? msg.outfit : prev.outfit,
    latestPainting: msg.latestPainting ?? null,
    name: msg.name ?? null,
    thought: (msg.thought?.seq ?? 0) === (prev.thought?.seq ?? 0) ? prev.thought : msg.thought,
    mind: msg.mind ?? null,
    openRequest:
      (msg.openRequest?.id ?? null) === (prev.openRequest?.id ?? null) ? prev.openRequest : msg.openRequest,
  }
}

export const useWorld = create<WorldState>((set, get) => ({
  status: 'connecting',
  lastError: null,

  day: 1,
  timeOfDay: 10,
  timeScale: REAL_TIME_SCALE,
  weather: 'clear',
  autoWeather: true,
  overcast: 0,

  body: { x: 0, z: 0, heading: 0.6, speed: 0, action: 'idle' },
  server: null,
  target: null,
  emote: null,
  expression: 'content',
  pose: null,
  activity: 'Connecting…',
  inner: null,
  surprises: [],
  companions: [],
  outfit: { hat: null, face: null, neck: null },
  latestPainting: null,
  openRequest: null,
  name: null,
  thought: null,
  mind: null,

  objects: [],

  connect: () => {
    connection?.close()
    const conn = new Connection(
      defaultServerUrl(),
      (msg) => get().receive(msg),
      (status) => set({ status }),
    )
    connection = conn
    conn.connect()
    return () => {
      conn.close()
      if (connection === conn) connection = null
    }
  },

  send: (cmd) => connection?.send(cmd),

  receive: (msg) => {
    switch (msg.type) {
      case 'state':
        set((s) => applyState(msg, s))
        break
      case 'objects':
        set({ objects: msg.objects })
        break
      case 'error':
        console.warn('server rejected command:', msg.message)
        set({ lastError: msg.message })
        break
    }
  },

  interpolate: (dt) => {
    const s = get()
    if (!s.server) return
    const sb = s.server.body
    // Extrapolate the last snapshot forward by its age, then glide toward it.
    const age = Math.min((performance.now() - s.server.at) / 1000, 0.25)
    const px = sb.x + Math.sin(sb.heading) * sb.speed * age
    const pz = sb.z + Math.cos(sb.heading) * sb.speed * age
    const k = 1 - Math.exp(-dt * 12)
    let { x, z, heading } = s.body
    if (Math.hypot(px - x, pz - z) > 3) {
      x = px
      z = pz
      heading = sb.heading
    } else {
      x += (px - x) * k
      z += (pz - z) * k
      heading = wrapAngle(heading + wrapAngle(sb.heading - heading) * k)
    }

    let timeOfDay = s.timeOfDay + dt * s.timeScale
    if (timeOfDay >= 24) timeOfDay -= 24
    const emote = s.emote
      ? { ...s.emote, elapsed: Math.min(s.emote.elapsed + dt, s.emote.duration) }
      : null

    set({ body: { x, z, heading, speed: sb.speed, action: sb.action }, timeOfDay, emote })
  },

  walkTo: (p) => get().send({ type: 'walk_to', x: p.x, z: p.z }),
  visit: (obj) => get().send({ type: 'visit', id: obj.id }),
  playEmote: (kind) => get().send({ type: 'emote', kind }),
  showExpression: (expression, seconds = 4) =>
    get().send({ type: 'expression', expression, seconds }),
  setTimeScale: (scale) => {
    set({ timeScale: scale })
    get().send({ type: 'set_time_scale', scale })
  },
  setTimeOfDay: (hours) => {
    set({ timeOfDay: hours })
    get().send({ type: 'set_time_of_day', hours })
  },
  setWeather: (weather, instant = false) => get().send({ type: 'set_weather', weather, instant }),
  setAutoWeather: (enabled) => get().send({ type: 'set_auto_weather', enabled }),
  setAutonomy: (enabled) => get().send({ type: 'set_autonomy', enabled }),
}))

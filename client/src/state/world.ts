import { create } from 'zustand'
import { sunElevation } from '../sim/clock'
import {
  EMOTE_DURATION,
  type EmoteKind,
  type Expression,
} from '../sim/expressions'
import { approach } from '../sim/math'
import { stepBody, type TurtleBody, type Vec2 } from '../sim/motion'
import { generateStarterWorld, INTERACT_RADIUS, type WorldObject } from '../sim/objects'
import { nextWeather, OVERCAST, type Weather } from '../sim/weather'

/**
 * Client-side world state.
 *
 * In M1 the browser runs the simulation itself. In M2 the server becomes the
 * authority and this store just mirrors what it streams over the WebSocket;
 * `tick` will shrink to interpolation.
 */

export interface Emote {
  kind: EmoteKind
  elapsed: number
  duration: number
}

export interface DriveInput {
  forward: number
  turn: number
  run: boolean
}

/** One game hour per real minute. */
export const REAL_TIME_SCALE = 1 / 60

interface WorldState {
  day: number
  timeOfDay: number
  /** Game hours per real second. */
  timeScale: number

  weather: Weather
  autoWeather: boolean
  /** Current sky greyness, blending toward OVERCAST[weather]. */
  overcast: number
  hoursUntilWeatherChange: number

  body: TurtleBody
  target: Vec2 | null
  /** The object the turtle is walking toward to interact with. */
  interactWith: WorldObject | null

  /** Temporary expression override (e.g. delighted by a flower), or null for the mood default. */
  expressionOverride: Expression | null
  expressionTimer: number
  emote: Emote | null

  objects: WorldObject[]
  /** A short line describing what the turtle is doing, for the HUD. */
  activity: string

  setTimeScale: (scale: number) => void
  setTimeOfDay: (t: number) => void
  setWeather: (w: Weather) => void
  setAutoWeather: (on: boolean) => void
  walkTo: (p: Vec2) => void
  visit: (obj: WorldObject) => void
  playEmote: (kind: EmoteKind) => void
  showExpression: (e: Expression, seconds?: number) => void
  tick: (dt: number, input: DriveInput) => void
}

const REACTIONS: Record<
  WorldObject['kind'],
  { emote: EmoteKind; expression: Expression; line: string }
> = {
  flower: { emote: 'sniff', expression: 'happy', line: 'Smelling a flower' },
  tree: { emote: 'lookUp', expression: 'curious', line: 'Looking up at a tree' },
  pine: { emote: 'lookUp', expression: 'curious', line: 'Admiring a pine' },
  rock: { emote: 'nod', expression: 'curious', line: 'Inspecting a rock' },
  bush: { emote: 'hop', expression: 'happy', line: 'Bouncing by a bush' },
}

export function moodExpression(s: Pick<WorldState, 'timeOfDay' | 'body'>): Expression {
  const night = sunElevation(s.timeOfDay) < -0.1
  return night && s.body.action === 'idle' ? 'sleepy' : 'content'
}

export const useWorld = create<WorldState>((set, get) => ({
  day: 1,
  timeOfDay: 8,
  timeScale: REAL_TIME_SCALE,

  weather: 'clear',
  autoWeather: true,
  overcast: 0,
  hoursUntilWeatherChange: 3,

  body: { x: 0, z: 0, heading: 0.6, speed: 0, action: 'idle' },
  target: null,
  interactWith: null,

  expressionOverride: null,
  expressionTimer: 0,
  emote: null,

  objects: generateStarterWorld(),
  activity: 'Waking up in the meadow',

  setTimeScale: (timeScale) => set({ timeScale }),
  setTimeOfDay: (timeOfDay) => set({ timeOfDay }),
  setWeather: (weather) => set({ weather, autoWeather: false }),
  setAutoWeather: (autoWeather) => set({ autoWeather }),

  walkTo: (p) => set({ target: p, interactWith: null, activity: 'Wandering' }),

  visit: (obj) => {
    const { body } = get()
    // Stop just short of the object, on the side the turtle is coming from.
    const dx = body.x - obj.x
    const dz = body.z - obj.z
    const d = Math.hypot(dx, dz) || 1
    const r = INTERACT_RADIUS[obj.kind] * obj.scale
    set({
      target: { x: obj.x + (dx / d) * r, z: obj.z + (dz / d) * r },
      interactWith: obj,
      activity: `Heading to a ${obj.kind}`,
    })
  },

  playEmote: (kind) => {
    if (get().emote) return
    set({ emote: { kind, elapsed: 0, duration: EMOTE_DURATION[kind] } })
  },

  showExpression: (e, seconds = 4) => set({ expressionOverride: e, expressionTimer: seconds }),

  tick: (dt, input) => {
    const s = get()

    // Clock
    let timeOfDay = s.timeOfDay + dt * s.timeScale
    let day = s.day
    if (timeOfDay >= 24) {
      timeOfDay -= 24
      day += 1
    }

    // Weather
    let { weather, hoursUntilWeatherChange } = s
    if (s.autoWeather) {
      hoursUntilWeatherChange -= dt * s.timeScale
      if (hoursUntilWeatherChange <= 0) {
        weather = nextWeather(weather, Math.random())
        hoursUntilWeatherChange = 2 + Math.random() * 3
      }
    }
    const overcast = approach(s.overcast, OVERCAST[weather], dt * 0.12)

    // Movement: manual drive cancels any walk-to.
    const manual = input.forward !== 0 || input.turn !== 0
    const target = manual ? null : s.target
    let interactWith = manual ? null : s.interactWith
    const { body, arrived } = stepBody(s.body, { ...input, target }, dt)

    let emote = s.emote
    if (emote) {
      const elapsed = emote.elapsed + dt
      emote = elapsed >= emote.duration ? null : { ...emote, elapsed }
    }

    let { expressionOverride, expressionTimer, activity } = s
    if (expressionOverride) {
      expressionTimer -= dt
      if (expressionTimer <= 0) expressionOverride = null
    }

    if (arrived && interactWith) {
      const reaction = REACTIONS[interactWith.kind]
      emote = { kind: reaction.emote, elapsed: 0, duration: EMOTE_DURATION[reaction.emote] }
      expressionOverride = reaction.expression
      expressionTimer = 4
      activity = reaction.line
      interactWith = null
    } else if (manual) {
      activity = 'Being driven by you'
    } else if (arrived || (!target && body.action === 'idle' && activity === 'Being driven by you')) {
      activity = 'Resting'
    }

    set({
      timeOfDay,
      day,
      weather,
      hoursUntilWeatherChange,
      overcast,
      body,
      target: arrived ? null : target,
      interactWith,
      emote,
      expressionOverride,
      expressionTimer,
      activity,
    })
  },
}))

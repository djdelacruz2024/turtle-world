import type { EmoteKind, Expression, Pose } from '../sim/expressions'
import type { TurtleBody, Vec2 } from '../sim/motion'
import type { WorldObject } from '../sim/objects'
import type { Weather } from '../sim/weather'

/** Commands the browser may send. Mirrors server/app/commands.py. */
export type Command =
  | { type: 'walk_to'; x: number; z: number }
  | { type: 'visit'; id: string }
  | { type: 'drive'; forward: number; turn: number; run: boolean }
  | { type: 'emote'; kind: EmoteKind }
  | { type: 'expression'; expression: Expression; seconds?: number }
  | { type: 'set_time_scale'; scale: number }
  | { type: 'set_time_of_day'; hours: number }
  | { type: 'set_weather'; weather: Weather; instant?: boolean }
  | { type: 'set_auto_weather'; enabled: boolean }
  | { type: 'set_autonomy'; enabled: boolean }

export type EmotionName =
  | 'joy'
  | 'sadness'
  | 'curiosity'
  | 'boredom'
  | 'loneliness'
  | 'pride'
  | 'frustration'
  | 'calm'
  | 'nervousness'

export type NeedName = 'energy' | 'social' | 'novelty' | 'comfort'

/** His inner life as the server reports it (server/app/sim/world.py inner_view). */
export interface InnerView {
  emotions: Record<EmotionName, number>
  needs: Record<NeedName, number>
  mood: number
  moodLabel: string
  doing: { kind: string; phase: 'going' | 'doing'; reason: string } | null
  skills: Record<string, number>
  favorites: { x: number; z: number; attachment: number }[]
  autonomous: boolean
  beliefs: string[]
  thinking: boolean
}

export interface SurpriseView {
  id: string
  kind: 'butterfly' | 'fireflies' | 'shooting_star' | 'seed'
  x: number
  z: number
  seen: boolean
}

export interface CompanionView {
  id: string
  species: 'frog' | 'bird' | 'rabbit'
  x: number
  z: number
  perch: number
  state: 'idle' | 'moving' | 'fleeing' | 'hidden'
  trust: number
  level: 'acquaintance' | 'friend' | 'best friend'
}

export interface Outfit {
  hat: string | null
  face: string | null
  neck: string | null
}

export interface RequestView {
  id: string
  wish: string
  thing: string
  text: string
  status: 'open' | 'approved' | 'declined'
  askedDay: number
  decidedDay: number | null
  reply: string | null
}

/** How his mind is running, and what it has cost (server/app/brain/brain.py view). */
export interface MindView {
  status: string
  model?: string
  spentToday: number
  spentMonth: number
  dailyAllowance?: number
  monthlyCap?: number
  callsToday?: number
}

export interface StateMessage {
  type: 'state'
  day: number
  timeOfDay: number
  timeScale: number
  weather: Weather
  autoWeather: boolean
  overcast: number
  body: TurtleBody
  target: Vec2 | null
  emote: { kind: EmoteKind; elapsed: number; duration: number } | null
  expression: Expression
  pose: Pose | null
  activity: string
  inner: InnerView
  surprises: SurpriseView[]
  companions: CompanionView[]
  outfit: Outfit
  latestPainting: string | null
  openRequest: RequestView | null
  name: string | null
  thought: { text: string; seq: number } | null
  mind: MindView
}

export type ServerMessage =
  | StateMessage
  | { type: 'objects'; version: number; objects: WorldObject[] }
  | { type: 'error'; message: string }

export type ConnectionStatus = 'connecting' | 'online' | 'offline'

/** A WebSocket to the server that reconnects with backoff when the server restarts. */
export class Connection {
  private ws: WebSocket | null = null
  private retries = 0
  private timer: ReturnType<typeof setTimeout> | null = null
  private closed = false

  constructor(
    private readonly url: string,
    private readonly onMessage: (msg: ServerMessage) => void,
    private readonly onStatus: (status: ConnectionStatus) => void,
  ) {}

  connect(): void {
    this.closed = false
    this.onStatus('connecting')
    const ws = new WebSocket(this.url)
    this.ws = ws
    ws.onopen = () => {
      this.retries = 0
      this.onStatus('online')
    }
    ws.onmessage = (e) => {
      try {
        this.onMessage(JSON.parse(e.data as string) as ServerMessage)
      } catch (err) {
        console.warn('bad message from server', err)
      }
    }
    ws.onclose = () => {
      if (this.ws !== ws) return
      this.ws = null
      this.onStatus('offline')
      if (!this.closed) {
        const delay = Math.min(5000, 500 * 2 ** this.retries++)
        this.timer = setTimeout(() => this.connect(), delay)
      }
    }
  }

  send(cmd: Command): void {
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify(cmd))
  }

  close(): void {
    this.closed = true
    if (this.timer) clearTimeout(this.timer)
    const ws = this.ws
    this.ws = null
    ws?.close()
  }
}

export function defaultServerUrl(): string {
  const proto = location.protocol === 'https:' ? 'wss' : 'ws'
  return `${proto}://${location.host}/ws`
}

import { approach, clamp, wrapAngle } from './math'
import { WORLD_RADIUS } from './terrain'

export type Action = 'idle' | 'walk' | 'run'

export interface Vec2 {
  x: number
  z: number
}

/** The turtle's physical state. heading 0 faces +z; forward = (sin h, cos h). */
export interface TurtleBody {
  x: number
  z: number
  heading: number
  speed: number
  action: Action
}

export interface MoveIntent {
  /** Manual drive, -1..1. Overrides `target` when non-zero. */
  forward: number
  turn: number
  run: boolean
  target: Vec2 | null
}

export const WALK_SPEED = 1.2
export const RUN_SPEED = 3.0
export const TURN_RATE = 2.6 // rad/s
export const ACCEL = 4.0 // units/s^2
export const ARRIVE_RADIUS = 0.15
/** Targets farther than this make the turtle hurry. */
export const RUN_DISTANCE = 8

export function actionFor(speed: number): Action {
  const s = Math.abs(speed)
  if (s < 0.05) return 'idle'
  return s > (WALK_SPEED + RUN_SPEED) / 2 ? 'run' : 'walk'
}

export function stepBody(
  body: TurtleBody,
  intent: MoveIntent,
  dt: number,
): { body: TurtleBody; arrived: boolean } {
  let { x, z, heading, speed } = body
  let desired = 0
  let arrived = false

  if (intent.forward !== 0 || intent.turn !== 0) {
    heading += intent.turn * TURN_RATE * dt
    desired = intent.forward * (intent.run ? RUN_SPEED : WALK_SPEED)
  } else if (intent.target) {
    const dx = intent.target.x - x
    const dz = intent.target.z - z
    const dist = Math.hypot(dx, dz)
    if (dist < ARRIVE_RADIUS) {
      arrived = true
    } else {
      const diff = wrapAngle(Math.atan2(dx, dz) - heading)
      heading += clamp(diff, -TURN_RATE * dt, TURN_RATE * dt)
      const cruise = intent.run || dist > RUN_DISTANCE ? RUN_SPEED : WALK_SPEED
      const align = Math.max(0, Math.cos(diff)) // turn in place before walking off
      desired = cruise * align * Math.min(1, dist / 0.8) // ease into the stop
    }
  }

  speed = approach(speed, desired, ACCEL * dt)
  x += Math.sin(heading) * speed * dt
  z += Math.cos(heading) * speed * dt

  const r = Math.hypot(x, z)
  if (r > WORLD_RADIUS) {
    x *= WORLD_RADIUS / r
    z *= WORLD_RADIUS / r
  }

  heading = wrapAngle(heading)
  return { body: { x, z, heading, speed, action: actionFor(speed) }, arrived }
}

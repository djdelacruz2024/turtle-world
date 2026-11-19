/*
 * Shapes of the turtle's physical state. The movement rules themselves live on the server
 * (server/app/sim/motion.py); the client only renders what the server says.
 */

export type Action = 'idle' | 'walk' | 'run'

export interface Vec2 {
  x: number
  z: number
}

/** heading 0 faces +z; forward = (sin h, cos h). */
export interface TurtleBody {
  x: number
  z: number
  heading: number
  speed: number
  action: Action
}

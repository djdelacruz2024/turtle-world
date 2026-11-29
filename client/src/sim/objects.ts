export type ObjectKind =
  | 'tree'
  | 'pine'
  | 'rock'
  | 'flower'
  | 'bush'
  | 'seed'
  | 'dresser'
  | 'easel'
  | 'bench'
  | 'shelter'

/**
 * A thing that exists in the world, as the server sends it (server/app/sim/objects.py).
 * The starter meadow is "nature"; things the turtle builds (M5) are "turtle".
 */
export interface WorldObject {
  id: string
  kind: ObjectKind
  x: number
  z: number
  rotation: number
  scale: number
  /** Kind-specific style choice, e.g. flower color index. */
  variant: number
  createdBy: string
}

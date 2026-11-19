import { mulberry32 } from './math'
import { isNearPond, WORLD_RADIUS } from './terrain'

export type ObjectKind = 'tree' | 'pine' | 'rock' | 'flower' | 'bush'

/**
 * A thing that exists in the world. This is the same shape the turtle's
 * build tools will create in M5, and that the server will persist in M2.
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
}

/** How close the turtle stands to an object when interacting with it. */
export const INTERACT_RADIUS: Record<ObjectKind, number> = {
  tree: 1.1,
  pine: 1.0,
  rock: 0.9,
  flower: 0.55,
  bush: 1.0,
}

const SPACING: Record<ObjectKind, number> = {
  tree: 3.2,
  pine: 2.8,
  rock: 1.6,
  flower: 0.5,
  bush: 1.6,
}

/** The starting meadow, before the turtle changes anything. Deterministic for a given seed. */
export function generateStarterWorld(seed = 42): WorldObject[] {
  const rand = mulberry32(seed)
  const objects: WorldObject[] = []
  const plan: [ObjectKind, number][] = [
    ['tree', 18],
    ['pine', 12],
    ['rock', 14],
    ['bush', 12],
    ['flower', 70],
  ]

  for (const [kind, count] of plan) {
    let placed = 0
    let attempts = 0
    while (placed < count && attempts < count * 50) {
      attempts++
      const angle = rand() * Math.PI * 2
      // Flowers cluster closer to home; trees spread out.
      const maxR = kind === 'flower' ? 14 : WORLD_RADIUS - 2
      const r = 3.5 + Math.sqrt(rand()) * (maxR - 3.5)
      const x = Math.cos(angle) * r
      const z = Math.sin(angle) * r
      if (isNearPond(x, z, kind === 'flower' ? 0.6 : 1.5)) continue
      const tooClose = objects.some(
        (o) => Math.hypot(o.x - x, o.z - z) < Math.max(SPACING[o.kind], SPACING[kind]),
      )
      if (tooClose) continue
      objects.push({
        id: `${kind}-${placed}`,
        kind,
        x,
        z,
        rotation: rand() * Math.PI * 2,
        scale: 0.8 + rand() * 0.5,
        variant: Math.floor(rand() * 4),
      })
      placed++
    }
  }
  return objects
}

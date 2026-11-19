import { smoothstep } from './math'

export const WORLD_RADIUS = 28
export const WATER_LEVEL = -0.3
export const POND = { x: 7, z: -3, radius: 4.5, depth: 1.1 }

/** Height of the ground at (x, z). Pure and deterministic: the server will share this formula. */
export function heightAt(x: number, z: number): number {
  const r = Math.hypot(x, z)
  const dPond = Math.hypot(x - POND.x, z - POND.z)

  const hills =
    0.45 * Math.sin(x * 0.17) * Math.cos(z * 0.13) +
    0.25 * Math.sin(x * 0.31 + 1.3) * Math.sin(z * 0.27 + 0.4) +
    0.1 * Math.sin((x + z) * 0.6)

  // Flat meadow at the center (home), calm ground around the pond, rolling hills at the edge.
  const meadow = smoothstep(3, 10, r)
  const nearPond = smoothstep(POND.radius, POND.radius + 4, dPond)
  const edge = smoothstep(WORLD_RADIUS - 4, WORLD_RADIUS + 8, r) * 3

  const u = dPond / POND.radius
  const bowl = u < 1 ? POND.depth * (1 - u * u) ** 2 : 0

  return hills * meadow * nearPond + edge - bowl
}

/** Where the turtle's feet rest: on the ground, or floating at the surface when in the pond. */
export function groundY(x: number, z: number): number {
  return Math.max(heightAt(x, z), WATER_LEVEL - 0.22)
}

export function isNearPond(x: number, z: number, margin = 0.8): boolean {
  return Math.hypot(x - POND.x, z - POND.z) < POND.radius + margin
}
